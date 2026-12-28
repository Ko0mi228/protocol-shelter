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


def _world_ids(game: Game) -> list[str]:
    return [game.world.cataclysm, game.world.secret, *game.world.features]


def _avoid(room: Room) -> set[str]:
    return {card for game in room.recent for card in game}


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
    avoid = _avoid(room)
    characters = deal(content, seed, len(room.players), room.settings, avoid)
    room.game = Game(
        number=number,
        capacity=room.capacity(),
        year=year,
        characters=dict(zip((p.id for p in room.players), characters, strict=True)),
        world=make_world(content, seed, 0, room.settings, avoid),
        order=seating(seed, [p.id for p in room.players]),
        specials=dict(
            zip(
                (p.id for p in room.players),
                deal_specials(content, seed, len(room.players), room.settings, avoid),
            )
        ),
        entropy=secrets.token_hex(32),
    )
    dealt = [c.id for character in characters for c in character.cards.values() if c.id]
    hands = [card for hand in room.game.specials.values() for card in hand]
    room.recent = [*room.recent, dealt + hands + _world_ids(room.game)][-3:]
    room.games_started = number
    room.phase = "intro"


def reroll_world(room: Room, actor_id: str, content: Content, secret: str) -> None:
    """Другие катаклизм и бункер. Карты персонажей остаются."""
    require_host(room, actor_id)
    if room.phase != "intro" or room.game is None:
        raise GameError("wrong_phase")
    game = room.game
    game.reroll += 1
    seed = _seed(room, secret, game.year, game.number)
    game.world = make_world(content, seed, game.reroll, room.settings, _avoid(room))
    if room.recent:
        room.recent[-1] += _world_ids(game)


def back_to_lobby(room: Room, actor_id: str) -> None:
    require_host(room, actor_id)
    if room.phase not in ("intro", "final") or room.game is None:
        raise GameError("wrong_phase")
    removed = room.game.removed
    room.players = [p for p in room.players if p.id not in removed]
    room.phase, room.game = "lobby", None
