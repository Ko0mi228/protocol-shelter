"""Полная партия ботов через настоящий сервер, с обрывом связи и проверкой утечек."""

import json
import random

import pytest

from tests.client import make_room

pytestmark = pytest.mark.usefixtures("pool")


async def sync(clients, step):
    for client in clients:
        if client.state["game"] is None or client.state["game"]["step"] < step:
            await client.until(lambda s: s["game"] and s["game"]["step"] >= step)


@pytest.mark.parametrize("count, first_vote", [(4, False), (12, True), (12, False)])
async def test_full_game_over_websocket(run_server, count, first_vote):
    rng = random.Random(count)
    clients = await make_room(run_server(), count)
    by_id = {c.id: c for c in clients}
    host = clients[0]
    assert await host.act("set_settings", settings={**host.state["settings"], "humor": "all"}) == "ok"
    assert await host.act("start") == "ok"
    # Что кому выпало: сверяем с тем, что реально прошло по сети
    await sync(clients, 0)
    hands = {c.id: dict(c.state["game"]["characters"][c.id]) for c in clients}
    assert await clients[1].act("next", step=0) == "host_only"
    dropped = False

    while host.state["phase"] != "final":
        game = host.state["game"]
        await sync(clients, game["step"])
        if game["stage"] == "reveal":
            speaker = by_id[game["turns"][0]]
            await speaker.until(lambda s: True) if speaker.state["game"]["turns"] != game["turns"] else None
            while (now := speaker.state["game"])["cardsToOpen"]:
                closed = [k for k, v in now["characters"][speaker.id].items() if not v["open"]]
                assert await speaker.act("reveal", category=now["mustOpen"] or rng.choice(closed)) == "ok"
            assert await speaker.act("end_turn") == "ok"
        elif game["stage"] == "vote":
            vote = game["vote"]
            alive = [p for p in by_id if p not in game["exiled"]]
            if not dropped:
                dropped = True
                clients[-1].ws.transport.abort()
                await clients[-1].open()
            for voter in alive:
                if vote["kind"] == "poll":
                    choice = "yes" if first_vote else "no"
                else:
                    choice = rng.choice([c for c in vote["candidates"] if c != voter])
                assert await by_id[voter].act("ballot", choice=choice, step=game["step"]) == "ok"
        else:
            assert await host.act("next", step=game["step"]) == "ok"
        if host.state["game"]["step"] <= game["step"]:
            await sync([host], game["step"] + 1)
        if host.state["phase"] != "final":
            check_wire(clients, hands, host.state["game"])

    await sync(clients, host.state["game"]["step"])
    final = host.state["game"]
    assert len(final["exiled"]) == count - count // 2
    for client in clients:
        assert client.state["phase"] == "final"
        for player_id, hand in hands.items():
            shown = client.state["game"]["characters"][player_id]
            assert {k: v["id"] for k, v in shown.items()} == {k: v["id"] for k, v in hand.items()}


def check_wire(clients, hands, game):
    """Ни один кадр не содержит id чужой карты, которая сейчас закрыта."""
    closed = {
        hand[category]["id"]: owner
        for owner, hand in hands.items()
        for category, card in game["characters"][owner].items()
        if (card is None or not card["open"]) and hand[category]["id"]
    }
    for client in clients:
        for frame in client.frames:
            message = json.loads(frame)
            if message["type"] == "cards":
                assert all(closed.get(card_id, client.id) == client.id for card_id in message["cards"])
        client.frames.clear()
