"""Старт партии: раздача и знакомство с катаклизмом до первого раунда."""

from __future__ import annotations

import secrets
from datetime import datetime
from zoneinfo import ZoneInfo

from ..content import Content
from .errors import GameError
from .generator import deal, deal_specials, game_seed, make_world, seating
from .lobby import require_host
from .schedule import MIN_PLAYERS
from .state import Game, Room

KYIV = ZoneInfo("Europe/Kyiv")


def kyiv_year(now: datetime | None = None) -> int:
    return (now or datetime.now(KYIV)).astimezone(KYIV).year


def _seed(room: Room, secret: str, year: int, number: int) -> bytes:
    return game_seed(secret, room.code, year, len(room.players), room.settings, number)


def start(room: Room, actor_id: str, content: Content, secret: str, year: int) -> None:
    require_host(room, actor_id)
    if room.phase != "lobby":
        raise GameError("already_started")
    if len(room.players) < MIN_PLAYERS:
        raise GameError("not_enough_players")
    if room.capacity() >= len(room.players):
        raise GameError("capacity_too_big")
    number = room.games_started + 1
    seed = _seed(room, secret, year, number)
    characters = deal(content, seed, len(room.players), room.settings)
    room.game = Game(
        number=number,
        capacity=room.capacity(),
        year=year,
        characters=dict(zip((p.id for p in room.players), characters, strict=True)),
        world=make_world(content, seed, 0, room.settings),
        order=seating(seed, [p.id for p in room.players]),
        specials=dict(
            zip((p.id for p in room.players), deal_specials(content, seed, len(room.players), room.settings))
        ),
        entropy=secrets.token_hex(32),
    )
    room.games_started = number
    room.phase = "intro"


def reroll_world(room: Room, actor_id: str, content: Content, secret: str) -> None:
    """Другие катаклизм и бункер. Карты персонажей остаются."""
    require_host(room, actor_id)
    if room.phase != "intro" or room.game is None:
        raise GameError("wrong_phase")
    game = room.game
    game.reroll += 1
    game.world = make_world(content, _seed(room, secret, game.year, game.number), game.reroll, room.settings)


def back_to_lobby(room: Room, actor_id: str) -> None:
    require_host(room, actor_id)
    if room.phase not in ("intro", "final") or room.game is None:
        raise GameError("wrong_phase")
    removed = room.game.removed
    room.players = [p for p in room.players if p.id not in removed]
    room.phase, room.game = "lobby", None
