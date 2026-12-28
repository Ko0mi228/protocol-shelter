"""Полная партия ботов через настоящий сервер, с обрывом связи и проверкой утечек."""

import asyncio
import json
import random

import pytest

from tests.client import Client, make_room

pytestmark = pytest.mark.usefixtures("pool")


@pytest.fixture(autouse=True)
def patient_bots(monkeypatch):
    """Боты нажимают быстрее людей и упираются в ограничение частоты: ждут и повторяют."""
    plain = Client.act

    async def act(self, action, **fields):
        while (answer := await plain(self, action, **fields)) == "too_fast":
            await asyncio.sleep(0.5)
        return answer

    monkeypatch.setattr(Client, "act", act)


async def sync(clients, step):
    for client in clients:
        if client.state["game"] is None or client.state["game"]["step"] < step:
            await client.until(lambda s: s["game"] and s["game"]["step"] >= step)


def allowed_now(client):
    """Что игроку можно знать: своё, вскрытое, подсмотренное."""
    game = client.state["game"]
    ids = {card["id"] for cards in game["characters"].values() for card in cards.values() if card}
    ids |= {p["id"] for p in game["powers"]} | {n["id"] for n in game["notes"]} | {e["card"] for e in game["log"]}
    ids |= {i for e in game["log"] for i in e["items"]}
    return ids


def check_wire(clients, known):
    """Ни один кадр не содержит id чужой закрытой карты или чужой неиспользованной спецкарты."""
    hidden = {}
    for owner in clients:
        game = owner.state["game"]
        for card in game["characters"][owner.id].values():
            if card["id"] and not card["open"]:
                hidden[card["id"]] = owner.id
        for power in game["powers"]:
            if power["source"] == "special" and not power["spent"]:
                hidden[power["id"]] = owner.id
    for client in clients:
        known[client.id] |= allowed_now(client)
        # Карта могла побывать у игрока между проверками: обмен туда и обмен дальше
        passed = set()
        for frame in client.frames:
            message = json.loads(frame)
            if message["type"] == "state" and message["state"]["game"]:
                mine = message["state"]["game"]["characters"][client.id]
                passed |= {card["id"] for card in mine.values()}
        known[client.id] |= passed
        secret = [i for i, owner in hidden.items() if owner != client.id and i not in known[client.id]]
        for frame in client.frames:
            assert not [i for i in secret if f'"{i}"' in frame]
        client.frames.clear()


async def use_powers(rng, clients, used):
    """Каждый с шансом применяет что-нибудь доступное. Все ждут, пока разойдётся новость."""
    for client in rng.sample(clients, len(clients)):
        game = client.state["game"]
        ready = [p for p in game["powers"] if not p["blocked"]]
        if not ready or rng.random() < 0.4:
            continue
        power, before = rng.choice(ready), len(game["log"])
        body = {"card": power["id"]}
        if power["targets"] is not None:
            body["target"] = rng.choice(power["targets"])
        if power["pair"]:
            body["second"] = rng.choice([p for p in power["targets"] if p != body["target"]])
        if power["categories"] is not None:
            choice = power["categories"]
            if power["kind"] in ("peek", "force"):
                shown = game["characters"][body["target"]]
                choice = [c for c in choice if not (shown[c] and shown[c]["open"])]
            body["category"] = rng.choice(choice)
        if power["rooms"] is not None:
            body["room"] = rng.choice(power["rooms"])
        assert await client.act("use", **body) == "ok", power
        if power["kind"] == "trade":
            partner = next(c for c in clients if c.id == body["target"])
            if not partner.state["game"]["offer"]:
                await partner.until(lambda s: s["game"]["offer"])
            assert await partner.act("answer_offer", accept=True) == "ok"
        used.add(power["kind"])
        for other in clients:
            if len(other.state["game"]["log"]) <= before:
                await other.until(lambda s: len(s["game"]["log"]) > before)
        if power["kind"] == "revote":
            return


@pytest.mark.parametrize("count, first_vote", [(4, False), (12, True), (12, False)])
async def test_full_game_over_websocket(run_server, count, first_vote):
    rng = random.Random(count)
    clients = await make_room(run_server(), count)
    by_id = {c.id: c for c in clients}
    known = {c.id: set() for c in clients}
    host = clients[0]
    assert await host.act("set_settings", settings={**host.state["settings"], "humor": "all"}) == "ok"
    assert await host.act("start") == "ok"
    await sync(clients, 0)
    assert await clients[1].act("next", step=0) == "host_only"
    dropped, used = False, set()

    while host.state["phase"] != "final":
        game = host.state["game"]
        await sync(clients, game["step"])
        check_wire(clients, known)
        if game["stage"] == "reveal":
            speaker = by_id[game["turns"][0]]
            await speaker.until(lambda s: True) if speaker.state["game"]["turns"] != game["turns"] else None
            while (now := speaker.state["game"])["cardsToOpen"]:
                closed = [k for k, v in now["characters"][speaker.id].items() if not v["open"]]
                assert await speaker.act("reveal", category=now["mustOpen"] or rng.choice(closed)) == "ok"
            assert await speaker.act("end_turn") == "ok"
        elif game["stage"] == "vote":
            vote = game["vote"]
            if not dropped:
                dropped = True
                clients[-1].ws.transport.abort()
                await clients[-1].open()
            for voter in vote["voters"]:
                if vote["kind"] == "poll":
                    choice = "yes" if first_vote else "no"
                else:
                    choice = rng.choice([c for c in vote["candidates"] if c != voter])
                assert await by_id[voter].act("ballot", choice=choice, step=game["step"]) == "ok"
        else:
            if game["stage"]:
                await use_powers(rng, clients, used)
            if host.state["game"]["step"] == game["step"]:
                assert await host.act("next", step=game["step"]) == "ok"
        if host.state["game"]["step"] <= game["step"]:
            await sync([host], game["step"] + 1)

    await sync(clients, host.state["game"]["step"])
    final = host.state["game"]
    assert len(final["exiled"]) == count - host.state["capacity"]
    assert any(e["source"] == "event" for e in final["log"]) and used
    for client in clients:
        assert client.state["phase"] == "final"
        for owner in clients:
            mine = owner.state["game"]["characters"][owner.id]
            assert client.state["game"]["characters"][owner.id] == mine, "в финале все карты у всех"
