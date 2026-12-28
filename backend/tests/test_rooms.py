"""Менеджер комнат с базой-заглушкой: отсутствие ведущего, уборка, сбои базы."""

import asyncio

import pytest

from app.content import load_content
from app.rooms import CLOSE_ROOM_GONE, ROOM_TTL, RoomManager
from app.rules.errors import GameError
from app.store import StoreUnavailable


class FakeStore:
    def __init__(self):
        self.rows, self.down, self.idle_deleted = {}, False, []

    def _check(self):
        if self.down:
            raise StoreUnavailable

    async def insert(self, code, state):
        self._check()
        if code in self.rows:
            return False
        self.rows[code] = state
        return True

    async def load(self, code):
        self._check()
        return self.rows.get(code)

    async def save(self, code, state, idle):
        self._check()
        self.rows[code] = state

    async def delete(self, code):
        self._check()
        self.rows.pop(code, None)

    async def delete_idle(self, seconds):
        self._check()
        self.idle_deleted.append(seconds)
        return 0


class FakeSocket:
    def __init__(self):
        self.sent, self.closed = [], None

    async def send_json(self, message):
        self.sent.append(message)

    async def close(self, code):
        self.closed = code


@pytest.fixture
async def manager():
    manager = RoomManager(FakeStore(), load_content(), "s" * 32, host_grace=0.1)
    manager.start()
    yield manager
    await manager.stop()


async def test_host_role_can_be_claimed_only_after_grace(manager):
    live, host, _ = await manager.create("Ведущий")
    guest, _ = manager.join(live, "Гость")
    host_tab = manager.connect(live, host.id, FakeSocket())
    socket = FakeSocket()
    tab = manager.connect(live, guest.id, socket)
    pump = asyncio.create_task(tab.pump())
    await asyncio.sleep(0.2)
    with pytest.raises(GameError, match="host_present"):
        manager.act(tab, {"action": "claim_host"})
    manager.disconnect(host_tab)
    with pytest.raises(GameError, match="host_present"):
        manager.act(tab, {"action": "claim_host"})
    await asyncio.sleep(0.25)
    # Клиент узнаёт о возможности сам, без нового действия
    assert socket.sent[-1]["state"]["hostClaimable"] is True
    manager.act(tab, {"action": "claim_host"})
    assert live.room.host_id == guest.id
    pump.cancel()


async def test_idle_room_removed_even_with_open_tab(manager):
    live, host, _ = await manager.create("Ведущий")
    socket = FakeSocket()
    tab = manager.connect(live, host.id, socket)
    live.last_activity -= ROOM_TTL + 1
    await manager.sweep()
    await asyncio.wait_for(tab.pump(), 1)
    assert socket.closed == CLOSE_ROOM_GONE
    assert live.room.code not in manager._rooms
    assert manager._store.idle_deleted == [ROOM_TTL]


async def test_unloaded_room_comes_back_from_store(manager):
    live, host, token = await manager.create("Ведущий")
    manager.join(live, "Гость")
    await asyncio.sleep(0.05)
    live.last_activity -= 3600
    await manager.sweep()
    assert live.room.code not in manager._rooms
    again = await manager.get(live.room.code)
    assert again is not live and again.room == live.room


async def test_database_outage_keeps_the_game_and_saves_later(manager):
    live, _, _ = await manager.create("Ведущий")
    store = manager._store
    store.down = True
    manager.join(live, "Гость")
    await asyncio.sleep(0.05)
    assert "Гость" not in store.rows[live.room.code] and live.dirty
    with pytest.raises(StoreUnavailable):
        await manager.create("Другой")
    store.down = False
    await manager.stop()
    assert "Гость" in store.rows[live.room.code]


async def test_last_player_leaving_deletes_room(manager):
    live, host, _ = await manager.create("Ведущий")
    tab = manager.connect(live, host.id, FakeSocket())
    manager.act(tab, {"action": "leave"})
    await asyncio.sleep(0.05)
    assert manager._store.rows == {}
    with pytest.raises(GameError, match="room_not_found"):
        manager.join(live, "Опоздавший")
