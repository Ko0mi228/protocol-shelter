"""HTTP и WebSocket."""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import VERSION
from .config import Settings, normalize_origin
from .content import load_content
from .db import Database
from .ratelimit import SlidingWindow, client_key
from .rooms import (
    CLOSE_BAD_TOKEN, CLOSE_REMOVED, CLOSE_ROOM_GONE, CLOSE_TOO_MANY, CLOSE_TRY_LATER, HOST_GRACE, RoomManager,
)
from .rules.errors import GameError
from .rules.lobby import find_by_token
from .store import RoomStore, StoreUnavailable

log = logging.getLogger("shelter")
MAX_MESSAGE = 4096
AUTH_TIMEOUT = 10
CODE = re.compile(r"[0-9]{6}")
STATUS = {"room_not_found": 404, "too_many_attempts": 429, "try_later": 503}


def origin_allowed(settings: Settings, origin: str | None) -> bool:
    return bool(origin) and normalize_origin(origin) in settings.allowed_origins


def parse_message(raw: str) -> dict[str, Any] | None:
    try:
        message = json.loads(raw) if len(raw) <= MAX_MESSAGE else None
    except (ValueError, RecursionError):
        return None
    return message if isinstance(message, dict) else None


def create_app(
    settings: Settings, database: Database | None = None, host_grace: float = HOST_GRACE
) -> FastAPI:
    db = database or Database(settings)
    rooms = RoomManager(RoomStore(db), load_content(), settings.server_secret, host_grace)
    # Считаются только неудачи: код из 6 цифр иначе можно перебрать
    failed_codes = SlidingWindow(limit=15, seconds=300)
    created_rooms = SlidingWindow(limit=20, seconds=3600)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        db.start()
        rooms.start()
        yield
        await rooms.stop()
        await db.stop()

    # Документация API наружу не нужна
    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.db, app.state.rooms = db, rooms

    @app.middleware("http")
    async def limit_body(request: Request, call_next):
        if request.method == "POST":
            length = request.headers.get("content-length", "")
            if not length.isdigit() or int(length) > MAX_MESSAGE:
                return JSONResponse({"error": "bad_message"}, status_code=413)
        return await call_next(request)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=sorted(settings.allowed_origins),
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
        max_age=600,
    )

    def key_of(connection: Request | WebSocket) -> str:
        peer = connection.client.host if connection.client else None
        return client_key(peer, connection.headers, settings.client_ip_header)

    async def read_body(request: Request) -> dict[str, Any]:
        message = parse_message((await request.body()).decode("utf-8", "replace"))
        if message is None:
            raise GameError("bad_message")
        return message

    @app.exception_handler(GameError)
    async def on_game_error(_: Request, exc: GameError) -> JSONResponse:
        return JSONResponse({"error": exc.code}, status_code=STATUS.get(exc.code, 400))

    @app.exception_handler(StoreUnavailable)
    async def on_store_error(_: Request, exc: StoreUnavailable) -> JSONResponse:
        log.warning("запрос отклонён: база недоступна")
        return JSONResponse({"error": "try_later"}, status_code=503)

    def too_many(seconds: int) -> JSONResponse:
        return JSONResponse(
            {"error": "too_many_attempts", "retryAfter": seconds},
            status_code=429,
            headers={"Retry-After": str(seconds)},
        )

    @app.get("/health")
    async def health() -> JSONResponse:
        db_status = await db.check()
        ok = db_status == "ok"
        return JSONResponse(
            {"ok": ok, "version": VERSION, "database": db_status},
            status_code=200 if ok else 503,
            headers={"Cache-Control": "no-store"},
        )

    @app.post("/api/rooms")
    async def create_room(request: Request) -> JSONResponse:
        key = key_of(request)
        if wait := created_rooms.retry_after(key):
            return too_many(wait)
        body = await read_body(request)
        live, player, token = await rooms.create(body.get("name"))
        created_rooms.hit(key)
        return JSONResponse({"code": live.room.code, "playerId": player.id, "token": token})

    @app.post("/api/join")
    async def join_room(request: Request) -> JSONResponse:
        key = key_of(request)
        if wait := failed_codes.retry_after(key):
            return too_many(wait)
        body = await read_body(request)
        code = body.get("code")
        live = await rooms.get(code) if isinstance(code, str) and CODE.fullmatch(code) else None
        if live is None:
            failed_codes.hit(key)
            raise GameError("room_not_found")
        player, token = rooms.join(live, body.get("name"))
        return JSONResponse({"code": live.room.code, "playerId": player.id, "token": token})

    async def accept(ws: WebSocket) -> bool:
        if not origin_allowed(settings, ws.headers.get("origin")):
            log.warning("WebSocket отклонён, Origin: %r", ws.headers.get("origin"))
            await ws.close(code=1008)
            return False
        await ws.accept()
        return True

    @app.websocket("/ws/diag")
    async def ws_diag(ws: WebSocket) -> None:
        """Проверка связи: отвечает на ping. Игровых данных здесь нет."""
        if not await accept(ws):
            return
        try:
            await ws.send_json({"type": "hello", "version": VERSION})
            while True:
                message = parse_message(await ws.receive_text())
                if message and message.get("type") == "ping":
                    await ws.send_json(
                        {"type": "pong", "id": message.get("id"), "time": time.time()}
                    )
                else:
                    await ws.send_json({"type": "error", "code": "bad_message"})
        except (WebSocketDisconnect, RuntimeError):
            pass

    @app.websocket("/ws/room")
    async def ws_room(ws: WebSocket) -> None:
        """Первое сообщение: {"type":"auth","code","token"}. В URL токена нет: URL попадают в логи."""
        if not await accept(ws):
            return
        key = key_of(ws)
        try:
            if failed_codes.retry_after(key):
                await ws.close(CLOSE_TOO_MANY)
                return
            async with asyncio.timeout(AUTH_TIMEOUT):
                hello = parse_message(await ws.receive_text()) or {}
            code = hello.get("code")
            try:
                live = await rooms.get(code) if isinstance(code, str) and CODE.fullmatch(code) else None
            except StoreUnavailable:
                await ws.close(CLOSE_TRY_LATER)
                return
            player = find_by_token(live.room, hello.get("token")) if live and not live.deleted else None
            if live is None or player is None:
                failed_codes.hit(key)
                await ws.close(CLOSE_BAD_TOKEN if live else CLOSE_ROOM_GONE)
                return
            if live.room.game and player.id in live.room.game.removed:
                await ws.close(CLOSE_REMOVED)
                return
        except TimeoutError:
            await ws.close(CLOSE_TRY_LATER)
            return
        except (WebSocketDisconnect, RuntimeError):
            return

        connection = rooms.connect(live, player.id, ws)
        pump = asyncio.create_task(connection.pump())
        listen = asyncio.create_task(_listen(ws, connection))
        try:
            done, _ = await asyncio.wait({pump, listen}, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                exc = task.exception()
                if exc and not isinstance(exc, (WebSocketDisconnect, RuntimeError, TimeoutError)):
                    log.error("ошибка соединения", exc_info=exc)
        finally:
            rooms.disconnect(connection)
            for task in (pump, listen):
                task.cancel()
            await asyncio.gather(pump, listen, return_exceptions=True)

    async def _listen(ws: WebSocket, connection) -> None:
        flood = SlidingWindow(limit=40, seconds=10)
        while True:
            message = parse_message(await ws.receive_text())
            if message is None:
                connection.reply({"type": "error", "id": None, "code": "bad_message"})
                continue
            if message.get("type") == "ping":
                connection.reply({"type": "pong"})
                continue
            request_id = message.get("id")
            if not isinstance(request_id, (int, str)):
                request_id = None
            try:
                if flood.retry_after(""):
                    raise GameError("too_fast")
                flood.hit("")
                rooms.act(connection, message)
                connection.reply({"type": "ack", "id": request_id})
            except GameError as exc:
                connection.reply({"type": "error", "id": request_id, "code": exc.code})

    return app
