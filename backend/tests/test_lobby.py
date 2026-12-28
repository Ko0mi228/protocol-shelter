import pytest

from app.ratelimit import SlidingWindow, client_key
from app.rules import lobby
from app.rules.errors import GameError
from app.rules.state import Settings


def room_with(count):
    room, _, _ = lobby.create_room("000001", "Игрок 1")
    for i in range(2, count + 1):
        lobby.join(room, f"Игрок {i}")
    return room


def fails(code, func, *args, **kwargs):
    with pytest.raises(GameError) as err:
        func(*args, **kwargs)
    assert err.value.code == code


def test_names():
    assert lobby.clean_name("  Ґалаґан \n Їжак ") == "Ґалаґан Їжак"
    assert lobby.clean_name("Аня\u200b\u202e") == "Аня"
    for bad in ("", "   ", "\u200b", "!!!", "x" * 21, None, 5, ["a"]):
        fails("bad_name", lobby.clean_name, bad)


def test_join_limits():
    room = room_with(3)
    fails("name_taken", lobby.join, room, "игрок 2")
    for i in range(4, 13):
        lobby.join(room, f"Игрок {i}")
    fails("room_full", lobby.join, room, "Тринадцатый")


def test_host_only_actions():
    room = room_with(3)
    host, second, third = (p.id for p in room.players)
    settings = Settings().model_dump()
    fails("host_only", lobby.set_settings, room, second, settings)
    fails("host_only", lobby.kick, room, second, third)
    fails("host_only", lobby.transfer_host, room, second, third)
    fails("not_yourself", lobby.kick, room, host, host)
    fails("no_such_player", lobby.kick, room, host, {"a": 1})
    lobby.transfer_host(room, host, second)
    fails("host_only", lobby.kick, room, host, third)
    lobby.kick(room, second, third)
    assert [p.id for p in room.players] == [host, second]


def test_claim_and_leave():
    room = room_with(3)
    host, second, third = (p.id for p in room.players)
    fails("host_present", lobby.claim_host, room, second, host_gone=False)
    lobby.claim_host(room, second, host_gone=True)
    assert room.host_id == second
    lobby.leave(room, second, online={third})
    assert room.host_id == third


@pytest.mark.parametrize(
    "change",
    [{"packs": []}, {"packs": ["ark"]}, {"humor": "x"}, {"chaos": 1}, {"capacity": 0},
     {"capacity": True}, {"speech_seconds": -1}, {"discussion_seconds": 99999}, {"events": "да"}, {"extra": 1}],
)
def test_bad_settings(change):
    room = room_with(1)
    before = room.settings
    fails("bad_settings", lobby.set_settings, room, room.host_id, {**Settings().model_dump(), **change})
    assert room.settings == before


def test_pack_order_does_not_matter():
    a = Settings(packs=["dino", "classic", "dino"])
    assert a.packs == ["classic", "dino"]


@pytest.mark.parametrize("count, seats", [(4, 2), (5, 2), (7, 3), (12, 6)])
def test_auto_capacity(count, seats):
    room = room_with(count)
    assert room.capacity() == seats
    room.settings.capacity = 3
    assert room.capacity() == 3


def test_sliding_window():
    now = [0.0]
    window = SlidingWindow(2, 10, clock=lambda: now[0])
    window.hit("a"), window.hit("a")
    assert window.retry_after("a") == 10 and window.retry_after("b") == 0
    now[0] = 10.5
    assert window.retry_after("a") == 0
    window.sweep()
    assert not window._hits


def test_client_key():
    headers = {"CF-Connecting-IP": "203.0.113.7"}
    assert client_key("10.0.0.1", headers, None) == "10.0.0.1"
    assert client_key("10.0.0.1", headers, "CF-Connecting-IP") == "203.0.113.7"
    assert client_key("10.0.0.1", {"CF-Connecting-IP": "junk"}, "CF-Connecting-IP") == "10.0.0.1"
    assert client_key("2001:db8::1", {}, None) == client_key("2001:db8::2", {}, None)
