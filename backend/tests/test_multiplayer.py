"""Комнаты на настоящем сервере: вход, приватность, обрыв, перезапуск."""

import asyncio

import httpx
import pytest

from tests.client import Client, make_room, post

pytestmark = pytest.mark.usefixtures("pool")


async def test_twelve_players_and_no_secret_leaks(run_server):
    url = run_server()
    clients = await make_room(url, 12)
    host = clients[0]
    await host.until(lambda s: len(s["players"]) == 12 and all(p["online"] for p in s["players"]))
    assert host.state["capacity"] == 6
    assert post(url, "/api/join", {"code": host.code, "name": "Лишний"}).json() == {"error": "room_full"}

    settings = {**host.state["settings"], "packs": ["space", "zombie"], "humor": "dark"}
    assert await clients[3].act("set_settings", settings=settings) == "host_only"
    assert await host.act("set_settings", settings=settings) == "ok"
    for client in clients:
        if client.state["settings"]["humor"] != "dark":
            await client.until(lambda s: s["settings"]["humor"] == "dark")
        assert client.state["settings"]["packs"] == ["zombie", "space"]

    wire = "\n".join(frame for client in clients for frame in client.frames)
    assert "token" not in wire
    for client in clients:
        assert client.session["token"] not in wire


async def test_reconnect_same_seat(run_server):
    url = run_server()
    host, guest = await make_room(url, 2)
    await host.until(lambda s: len(s["players"]) == 2 and s["players"][1]["online"])
    guest.ws.transport.abort()  # обрыв без прощания, как при сне телефона
    await host.until(lambda s: not s["players"][1]["online"])
    await guest.open()
    assert guest.state["you"] == guest.id
    state = await host.until(lambda s: s["players"][1]["online"])
    assert len(state["players"]) == 2


async def test_room_survives_server_restart(run_server):
    url = run_server()
    host, guest = await make_room(url, 2)
    assert await host.act("transfer_host", player=guest.id) == "ok"
    run_server.stop_all()
    assert await host.close_code() in (1012, 1001, 1006)
    url = run_server()
    back = await Client(url, guest.session).open()
    assert back.state["hostId"] == guest.id
    assert [p["name"] for p in back.state["players"]] == ["Игрок 1", "Игрок 2"]


async def test_kick_closes_and_blocks_token(run_server):
    url = run_server()
    host, guest = await make_room(url, 2)
    assert await host.act("kick", player=guest.id) == "ok"
    assert await guest.close_code() == 4003
    with pytest.raises(Exception):
        await guest.open()
    assert guest.ws.close_code == 4001


async def test_wrong_token_and_other_room(run_server):
    url = run_server()
    a = (await make_room(url, 1))[0]
    b = (await make_room(url, 1))[0]
    with pytest.raises(Exception):
        await a.open(code=b.code)
    assert a.ws.close_code == 4001


async def test_code_guessing_is_limited(run_server):
    url = run_server(CLIENT_IP_HEADER="CF-Connecting-IP")
    room = post(url, "/api/rooms", {"name": "Ведущий"}).json()
    wrong = f"{(int(room['code']) + 1) % 1_000_000:06d}"
    attacker = {"CF-Connecting-IP": "203.0.113.7"}
    replies = [post(url, "/api/join", {"code": wrong, "name": "X"}, **attacker).status_code for _ in range(16)]
    assert replies == [404] * 15 + [429]
    blocked = post(url, "/api/join", {"code": room["code"], "name": "Икс"}, **attacker)
    assert blocked.status_code == 429 and blocked.json()["retryAfter"] > 0
    friend = {"CF-Connecting-IP": "203.0.113.8"}
    assert post(url, "/api/join", {"code": room["code"], "name": "Друг"}, **friend).status_code == 200


async def test_bad_input(run_server):
    url = run_server()
    client = (await make_room(url, 1))[0]
    for body in ({}, {"name": 5}, {"name": ""}):
        assert post(url, "/api/rooms", body).json() == {"error": "bad_name"}
    assert post(url, "/api/join", {"code": "١٢٣٤٥٦", "name": "Аня"}).status_code == 404
    assert post(url, "/api/rooms", {"name": "x" * 5000}).status_code == 413
    broken = httpx.post(f"{url}/api/rooms", content="[" * 2000, trust_env=False)
    assert broken.json() == {"error": "bad_message"}
    assert await client.act("нет такого") == "unknown_action"
    results = [await client.act("claim_host") for _ in range(45)]
    assert results[0] == "already_host" and results[-1] == "too_fast"


async def test_many_tabs(run_server):
    url = run_server()
    first = (await make_room(url, 1))[0]
    others = [await Client(url, first.session).open() for _ in range(3)]
    assert await first.close_code() == 4009
    assert await others[-1].act("claim_host") == "already_host"


async def test_leave_is_confirmed_before_close(run_server):
    url = run_server()
    host, guest = await make_room(url, 2)
    assert await guest.act("leave") == "ok"
    assert await guest.close_code() == 4003
    await host.until(lambda s: len(s["players"]) == 1)
    assert await host.act("leave") == "ok"
    assert await host.close_code() == 4003
    assert post(url, "/api/join", {"code": host.code, "name": "Аня"}).status_code == 404


def closed_secrets(client, others):
    """Чего этот игрок видеть не должен: id и названия чужих закрытых карт."""
    mine = {c["id"] for c in client.state["game"]["characters"][client.id].values()}
    for other in others:
        for card in other.state["game"]["characters"][other.id].values():
            if card["id"] and card["id"] not in mine:
                yield card["id"]
                yield other.cards[card["id"]]["name"]["ru"]


@pytest.mark.parametrize("count", [4, 12])
async def test_deal_never_leaks_closed_cards(run_server, count):
    url = run_server()
    clients = await make_room(url, count)
    host = clients[0]
    settings = {**host.state["settings"], "packs": ["classic", "zombie", "space", "fantasy", "dino"], "humor": "all"}
    assert await host.act("set_settings", settings=settings) == "ok"
    assert await clients[1].act("start") == "host_only"
    assert await host.act("start") == "ok"
    assert await host.act("reroll_world") == "ok"
    guest = clients[-1]
    if not guest.state["game"]:
        await guest.until(lambda s: s["game"])
    guest.ws.transport.abort()
    await guest.open()  # после обрыва приходит то же самое, не больше
    for client in clients:
        if not client.state["game"]:
            await client.until(lambda s: s["game"])
        # Дочитать всё, что сервер уже отправил
        assert await client.act("нет такого") == "unknown_action"
    for client in clients:
        others = [c for c in clients if c is not client]
        wire = "\n".join(client.frames)
        assert "\\u" not in wire, "текст в кадрах должен искаться как есть"
        for secret in closed_secrets(client, others):
            assert f'"{secret}"' not in wire
        game = client.state["game"]
        assert game["world"]["secret"] is None and "secret_" not in wire
        for other in others:
            assert set(game["characters"][other.id].values()) == {None}
        assert len(game["characters"][client.id]) == 10
    assert '"year"' not in "".join(host.frames)


async def test_game_survives_restart(run_server):
    url = run_server()
    clients = await make_room(url, 4)
    assert await clients[0].act("start") == "ok"
    before = clients[0].state["game"]
    run_server.stop_all()
    url = run_server()
    back = await Client(url, clients[0].session).open()
    assert back.state["game"] == before
    assert back.cards.keys() == clients[0].cards.keys()
