"""Клиент игры для тестов: говорит с настоящим сервером, как браузер."""

import asyncio
import json

import httpx
from websockets.asyncio.client import connect

from tests.conftest import ORIGIN


def post(url, path, body, **headers):
    return httpx.post(url + path, json=body, trust_env=False, headers={"Origin": ORIGIN, **headers})


class Client:
    def __init__(self, url, session):
        self.url, self.session = url, session
        self.id, self.code = session["playerId"], session["code"]
        self.frames: list[str] = []
        self.state = None
        self.cards = {}
        self._n = 0

    async def open(self, token=None, code=None):
        self.ws = await connect(self.url.replace("http", "ws", 1) + "/ws/room", origin=ORIGIN, proxy=None)
        await self.ws.send(json.dumps(
            {"type": "auth", "code": code or self.code, "token": token or self.session["token"]}
        ))
        await self.until(lambda s: True)
        return self

    async def recv(self):
        raw = await asyncio.wait_for(self.ws.recv(), 5)
        self.frames.append(raw)
        message = json.loads(raw)
        if message["type"] == "state":
            self.state = message["state"]
            self.check_private()
        elif message["type"] == "cards":
            self.cards.update(message["cards"])
        return message

    def check_private(self):
        """Каждое состояние: у чужих только вскрытые карты, тексты только к видимому."""
        game = self.state["game"]
        if not game:
            return
        for player_id, cards in game["characters"].items():
            for card in cards.values():
                assert card is None or card["open"] or player_id == self.id
        if game["vote"]:
            assert set(game["vote"]) == {"kind", "candidates", "runoff", "voters", "voted", "mine", "choices"}
        if story := game["epilogue"]:
            # Главы, которые ведущий ещё не открыл, клиенту не приходят
            assert self.state["phase"] == "final"
            for fate in (story["inside"], story["outside"]):
                if fate:
                    assert len(fate["chapters"]) == min(story["shown"], 4)
                    assert (fate["verdict"] is None) == (story["shown"] < 5)
            assert story["shown"] == 5 or not story["awards"]
        told = self.state["phase"] == "final" or any(e["outcome"] == "secret" for e in game["log"])
        assert told or game["world"]["secret"] is None

    async def until(self, check):
        while True:
            message = await self.recv()
            if message["type"] == "state" and check(self.state):
                return self.state

    async def act(self, action, **fields):
        """Ждёт ответ на своё действие. Возвращает 'ok' или код ошибки."""
        self._n += 1
        await self.ws.send(json.dumps({"type": "action", "id": self._n, "action": action, **fields}))
        while True:
            message = await self.recv()
            if message["type"] in ("ack", "error") and message.get("id") == self._n:
                return "ok" if message["type"] == "ack" else message["code"]

    async def close_code(self):
        try:
            while True:
                await self.recv()
        except Exception:
            await self.ws.wait_closed()
            return self.ws.close_code


async def make_room(url, count):
    first = post(url, "/api/rooms", {"name": "Игрок 1"}).json()
    sessions = [first] + [
        post(url, "/api/join", {"code": first["code"], "name": f"Игрок {i}"}).json()
        for i in range(2, count + 1)
    ]
    return [await Client(url, s).open() for s in sessions]
