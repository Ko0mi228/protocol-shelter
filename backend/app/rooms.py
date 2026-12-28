"""Живые комнаты: соединения, рассылка состояния, сохранение.

Всё работает в одном цикле событий, а действия игроков синхронны, поэтому
блокировки нужны только там, где есть await (загрузка из базы).
"""

from __future__ import annotations

import asyncio
import logging
import secrets
import time
from collections import deque

from fastapi import WebSocket

from .content import Content
from .rules import lobby, setup
from .rules.errors import GameError
from .rules.play import Play
from .rules.powers import Powers
from .rules.state import Player, Room
from .store import RoomStore, StoreUnavailable
from .view import card_text, view_for, visible_ids

log = logging.getLogger("shelter.rooms")

ROOM_TTL = 24 * 3600
UNLOAD_AFTER = 1800
HOST_GRACE = 60.0
MAX_TABS = 3
SEND_TIMEOUT = 15

# Коды закрытия. На 4001, 4003 и 4004 клиент не переподключается.
CLOSE_BAD_TOKEN = 4001
CLOSE_REMOVED = 4003
CLOSE_ROOM_GONE = 4004
CLOSE_OTHER_TAB = 4009
CLOSE_TOO_MANY = 4029
CLOSE_TRY_LATER = 4503


class Connection:
    """Одна вкладка игрока. Медленный клиент получает только последнее состояние."""

    def __init__(self, ws: WebSocket, live: "LiveRoom", player_id: str):
        self.ws, self.live, self.player_id = ws, live, player_id
        self._replies: deque[dict] = deque()
        self._known: set[str] = set()
        self._stale = True
        self._close_code: int | None = None
        self._wake = asyncio.Event()
        self._wake.set()

    def refresh(self) -> None:
        self._stale = True
        self._wake.set()

    def reply(self, message: dict) -> None:
        self._replies.append(message)
        self._wake.set()

    def close(self, code: int) -> None:
        self._close_code = code
        self._wake.set()

    async def pump(self) -> None:
        while True:
            await self._wake.wait()
            self._wake.clear()
            async with asyncio.timeout(SEND_TIMEOUT):
                # Удалённому игроку состояние уже не показываем, но ответ
                # на его последнее действие (выход) должен дойти до закрытия.
                if self._stale and self._close_code is None:
                    self._stale = False
                    await self._send_state()
                while self._replies:
                    await self.ws.send_json(self._replies.popleft())
                if self._close_code is not None:
                    await self.ws.close(self._close_code)
                    return


    async def _send_state(self) -> None:
        view = self.live.view(self.player_id)
        # Тексты карт большие, поэтому каждый уходит в эту вкладку один раз
        if fresh := visible_ids(view) - self._known:
            texts = {card_id: card_text(self.live.content, card_id) for card_id in sorted(fresh)}
            await self.ws.send_json({"type": "cards", "cards": texts})
            self._known |= fresh
        await self.ws.send_json({"type": "state", "state": view})


class LiveRoom:
    def __init__(self, room: Room, content: Content, host_grace: float):
        self.room, self.content = room, content
        self.connections: list[Connection] = []
        self.last_activity = time.time()
        self.dirty = False
        self.deleted = False
        self.host_grace = host_grace
        self.host_seen = time.monotonic()
        self._host_timer: asyncio.TimerHandle | None = None

    def online(self) -> set[str]:
        return {c.player_id for c in self.connections}

    def host_gone(self) -> bool:
        return (
            self.room.host_id not in self.online()
            and time.monotonic() - self.host_seen >= self.host_grace
        )

    def view(self, player_id: str) -> dict:
        return view_for(self.room, player_id, self.online(), self.host_gone(), time.time(), self.content)

    def broadcast(self) -> None:
        for connection in self.connections:
            connection.refresh()

    def watch_host(self) -> None:
        """Перезапускает отсчёт отсутствия ведущего."""
        if self._host_timer:
            self._host_timer.cancel()
        self.host_seen = time.monotonic()
        self._host_timer = asyncio.get_running_loop().call_later(self.host_grace + 0.05, self.broadcast)

    def stop(self) -> None:
        if self._host_timer:
            self._host_timer.cancel()


class RoomManager:
    def __init__(self, store: RoomStore, content: Content, secret: str, host_grace: float = HOST_GRACE):
        self._store, self._content, self._secret = store, content, secret
        self._host_grace = host_grace
        self._rooms: dict[str, LiveRoom] = {}
        self._load_lock = asyncio.Lock()
        self._save_wake = asyncio.Event()
        self._tasks: list[asyncio.Task] = []

    # --- жизненный цикл ---

    def start(self) -> None:
        self._tasks = [asyncio.create_task(self._save_loop()), asyncio.create_task(self._sweep_loop())]

    async def stop(self) -> None:
        for task in self._tasks:
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        for live in self._rooms.values():
            live.stop()
        await self._save_dirty()

    async def _save_dirty(self) -> bool:
        ok = True
        for live in list(self._rooms.values()):
            if not live.dirty:
                continue
            live.dirty = False
            try:
                await self._store.save(
                    live.room.code, live.room.model_dump_json(), int(time.time() - live.last_activity)
                )
            except StoreUnavailable:
                live.dirty = True
                ok = False
            except Exception:
                live.dirty = True
                ok = False
                log.exception("не удалось сохранить комнату")
            if live.deleted and not live.dirty:
                # Комнату удалили, пока шла запись
                await self._store.delete(live.room.code)
        return ok

    async def _save_loop(self) -> None:
        while True:
            await self._save_wake.wait()
            self._save_wake.clear()
            try:
                saved = await self._save_dirty()
            except StoreUnavailable:
                saved = False
            if not saved:
                log.warning("база недоступна, партии пока только в памяти")
                await asyncio.sleep(2)
                self._save_wake.set()

    async def _sweep_loop(self) -> None:
        while True:
            await asyncio.sleep(600)
            try:
                await self.sweep()
            except StoreUnavailable:
                log.warning("уборка отложена: база недоступна")

    async def sweep(self) -> None:
        now = time.time()
        for code, live in list(self._rooms.items()):
            idle = now - live.last_activity
            if idle >= ROOM_TTL:
                self._drop(live, CLOSE_ROOM_GONE)
            elif idle >= UNLOAD_AFTER and not live.connections and not live.dirty:
                live.stop()
                del self._rooms[code]
        count = await self._store.delete_idle(ROOM_TTL)
        if count:
            log.info("удалено старых комнат: %d", count)

    def _drop(self, live: LiveRoom, close_code: int) -> None:
        live.deleted, live.dirty = True, False
        live.stop()
        self._rooms.pop(live.room.code, None)
        for connection in live.connections:
            connection.close(close_code)

    def _changed(self, live: LiveRoom) -> None:
        live.last_activity = time.time()
        live.dirty = True
        self._save_wake.set()
        live.broadcast()

    # --- вход ---

    async def create(self, name: object) -> tuple[LiveRoom, Player, str]:
        lobby.clean_name(name)
        for _ in range(20):
            code = f"{secrets.randbelow(1_000_000):06d}"
            room, player, token = lobby.create_room(code, name)
            if code not in self._rooms and await self._store.insert(code, room.model_dump_json()):
                live = self._rooms[code] = LiveRoom(room, self._content, self._host_grace)
                live.watch_host()
                return live, player, token
        raise StoreUnavailable

    async def get(self, code: str) -> LiveRoom | None:
        if live := self._rooms.get(code):
            return live
        async with self._load_lock:
            if live := self._rooms.get(code):
                return live
            state = await self._store.load(code)
            if state is None:
                return None
            live = self._rooms[code] = LiveRoom(
                Room.model_validate_json(state), self._content, self._host_grace
            )
            live.watch_host()
            return live

    def join(self, live: LiveRoom, name: object) -> tuple[Player, str]:
        if live.deleted:
            raise GameError("room_not_found")
        result = lobby.join(live.room, name)
        self._changed(live)
        return result

    # --- соединения ---

    def connect(self, live: LiveRoom, player_id: str, ws: WebSocket) -> Connection:
        tabs = [c for c in live.connections if c.player_id == player_id]
        for old in tabs[: len(tabs) - MAX_TABS + 1]:
            old.close(CLOSE_OTHER_TAB)
            live.connections.remove(old)
        connection = Connection(ws, live, player_id)
        live.connections.append(connection)
        self._changed(live)
        return connection

    def disconnect(self, connection: Connection) -> None:
        live = connection.live
        if connection in live.connections:
            live.connections.remove(connection)
            if live.deleted:
                return
            if connection.player_id == live.room.host_id:
                live.watch_host()
            live.broadcast()

    def act(self, connection: Connection, message: dict) -> None:
        live, actor = connection.live, connection.player_id
        room = live.room
        if live.deleted or room.player(actor) is None:
            raise GameError("room_not_found")
        match message.get("action"):
            case "set_settings":
                lobby.set_settings(room, actor, message.get("settings"))
            case "kick" if room.game:
                Play(room, time.time(), self._content).kick(actor, message.get("player"))
            case "kick":
                lobby.kick(room, actor, message.get("player"))
            case "next":
                Play(room, time.time(), self._content).next(actor, message.get("step"))
            case "reveal":
                Play(room, time.time(), self._content).reveal(actor, message.get("category"))
            case "end_turn":
                Play(room, time.time(), self._content).end_turn(actor)
            case "ballot":
                Play(room, time.time(), self._content).ballot(actor, message.get("choice"), message.get("step"))
            case "use":
                Powers(Play(room, time.time(), self._content)).use(
                    actor, message.get("card"), message.get("target"),
                    message.get("category"), message.get("room"), message.get("second"),
                )
            case "answer_offer":
                Powers(Play(room, time.time(), self._content)).answer_offer(actor, message.get("accept"))
            case "outside":
                Powers(Play(room, time.time(), self._content)).outside(actor, message.get("mood"))
            case "timer":
                Play(room, time.time(), self._content).timer(actor, message.get("command"))
            case "undo":
                Play(room, time.time(), self._content).undo(actor)
            case "transfer_host":
                lobby.transfer_host(room, actor, message.get("player"))
                live.watch_host()
            case "claim_host":
                lobby.claim_host(room, actor, host_gone=live.host_gone())
            case "start":
                setup.start(room, actor, self._content, self._secret, setup.kyiv_year())
            case "reroll_world":
                setup.reroll_world(room, actor, self._content, self._secret)
            case "back_to_lobby":
                setup.back_to_lobby(room, actor)
            case "leave":
                lobby.leave(room, actor, live.online() - {actor})
                live.watch_host()
            case _:
                raise GameError("unknown_action")

        removed = room.game.removed if room.game else []
        present = {p.id for p in room.players} - set(removed)
        for gone in [c for c in live.connections if c.player_id not in present]:
            live.connections.remove(gone)
            gone.close(CLOSE_REMOVED)
        if not room.players:
            self._drop(live, CLOSE_ROOM_GONE)
            task = asyncio.create_task(self._delete_from_store(room.code))
            self._tasks.append(task)
            task.add_done_callback(self._tasks.remove)
        else:
            self._changed(live)

    async def _delete_from_store(self, code: str) -> None:
        try:
            await self._store.delete(code)
        except StoreUnavailable:
            log.warning("пустая комната останется в базе до уборки")
