"""HTTP и WebSocket."""

from __future__ import annotations

import json
import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import VERSION
from .config import Settings, normalize_origin
from .db import Database

log = logging.getLogger("shelter")
MAX_WS_MESSAGE = 4096


def origin_allowed(settings: Settings, origin: str | None) -> bool:
    return bool(origin) and normalize_origin(origin) in settings.allowed_origins


def create_app(settings: Settings, database: Database | None = None) -> FastAPI:
    db = database or Database(settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        db.start()
        yield
        await db.stop()

    # Документация API наружу не нужна
    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.db = db
    app.add_middleware(
        CORSMiddleware,
        allow_origins=sorted(settings.allowed_origins),
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "Authorization"],
        max_age=600,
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

    @app.websocket("/ws/diag")
    async def ws_diag(ws: WebSocket) -> None:
        """Проверка связи: отвечает на ping. Игровых данных здесь нет."""
        if not origin_allowed(settings, ws.headers.get("origin")):
            log.warning("WebSocket отклонён, Origin: %r", ws.headers.get("origin"))
            await ws.close(code=1008)
            return
        await ws.accept()
        await ws.send_json({"type": "hello", "version": VERSION})
        try:
            while True:
                raw = await ws.receive_text()
                try:
                    message = json.loads(raw) if len(raw) <= MAX_WS_MESSAGE else None
                except ValueError:
                    message = None
                if isinstance(message, dict) and message.get("type") == "ping":
                    await ws.send_json(
                        {"type": "pong", "id": message.get("id"), "time": time.time()}
                    )
                else:
                    await ws.send_json({"type": "error", "code": "bad_message"})
        except WebSocketDisconnect:
            pass

    return app
