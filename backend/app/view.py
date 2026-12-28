"""Единственное место, где состояние превращается в сообщение для игрока.

Поля перечисляются явно. Не отдавай сюда model_dump() целиком: так утекают
токены и чужие закрытые карты.
"""

from __future__ import annotations

from .content import Content
from .rules.play import Play
from .rules.state import CardState, Character, Game, Room, VoteResult, World


def view_for(room: Room, viewer_id: str, online: set[str], host_claimable: bool, now: float) -> dict:
    view = {
        "code": room.code,
        "phase": room.phase,
        "you": viewer_id,
        "hostId": room.host_id,
        "hostClaimable": host_claimable and viewer_id != room.host_id,
        "players": [
            {"id": p.id, "name": p.name, "online": p.id in online} for p in room.players
        ],
        "settings": {
            "packs": room.settings.packs,
            "humor": room.settings.humor,
            "chaos": room.settings.chaos,
            "capacity": room.settings.capacity,
            "speech_seconds": room.settings.speech_seconds,
            "discussion_seconds": room.settings.discussion_seconds,
            "events": room.settings.events,
        },
        "capacity": room.capacity(),
        "game": None,
    }
    if room.game:
        view["game"] = {
            "number": room.game.number,
            **_progress(room, room.game, viewer_id, now),
            "world": _world(room.game.world),
            "characters": {
                player_id: _character(character, mine=player_id == viewer_id)
                for player_id, character in room.game.characters.items()
            },
        }
    return view


def _progress(room: Room, game: Game, viewer_id: str, now: float) -> dict:
    play = Play(room, now)
    vote, timer = game.vote, game.timer
    is_host = viewer_id == room.host_id
    return {
        "round": game.round,
        "stage": game.stage,
        "step": game.step,
        "order": game.order,
        "turns": game.turns,
        "cardsToOpen": play.cards_to_open(),
        "mustOpen": play.must_open(),
        "lastReveal": game.last_reveal.model_dump() if game.last_reveal else None,
        "exiled": game.exiled,
        "removed": game.removed,
        "toRemove": max(0, game.to_remove()),
        # Кто проголосовал, видно всем. За кого, видно только самому игроку
        "vote": vote and {
            "kind": vote.kind,
            "candidates": vote.candidates,
            "runoff": vote.runoff,
            "voted": sorted(vote.ballots),
            "mine": vote.ballots.get(viewer_id),
        },
        "results": [_result(result) for result in game.results],
        "timer": timer and {
            "left": round(timer.remaining(now), 1),
            "total": timer.total,
            "paused": timer.ends_at is None,
        },
        "nextAction": play.next_action() if is_host else None,
        "undo": (
            {"label": game.history[-1].label, "player": game.history[-1].player}
            if is_host and game.history else None
        ),
    }


def _result(result: VoteResult) -> dict:
    return {
        "round": result.round,
        "kind": result.kind,
        "ballots": result.ballots,
        "firstBallots": result.first_ballots,
        "accepted": result.accepted,
        "exiled": result.exiled,
        "byLot": result.by_lot,
    }


def _card(card: CardState) -> dict:
    return {"id": card.id, "value": card.value, "open": card.open}


def _character(character: Character, *, mine: bool) -> dict:
    """Закрытая чужая карта превращается в null: ни id, ни значения."""
    return {
        category: _card(card) if mine or card.open else None
        for category, card in character.cards.items()
    }


def _world(world: World) -> dict:
    return {
        "cataclysm": world.cataclysm,
        "survivors": world.survivors,
        "destruction": world.destruction,
        "months": world.months,
        "area": world.area,
        "food": world.food_months,
        "water": world.water_months,
        "rooms": world.rooms,
        "brokenRooms": world.broken_rooms,
        "features": world.features,
        "secret": world.secret if world.secret_open else None,
    }


def visible_ids(view: dict) -> set[str]:
    """Карты, которые этот игрок уже видит. Тексты остальных ему не отправляются."""
    game = view["game"]
    if not game:
        return set()
    world = game["world"]
    ids = {world["cataclysm"], world["secret"], *world["rooms"], *world["brokenRooms"], *world["features"]}
    for cards in game["characters"].values():
        ids.update(card["id"] for card in cards.values() if card)
    return ids - {None}


def card_text(content: Content, card_id: str) -> dict:
    card = content.cards.get(card_id)
    if card is None:
        # Карту убрали из набора, пока шла партия
        return {"name": {"ru": "Карта утеряна", "uk": "Карту втрачено"}}
    text: dict = {"name": card.name.model_dump()}
    if card.help:
        text["help"] = card.help.model_dump()
    if card.story:
        text["story"] = card.story.model_dump()
        text["threats"] = [threat.model_dump() for threat in card.threats]
    if card.category == "health":
        text["system"], text["curable"] = card.system, card.curable
    if card.heals:
        text["heals"] = card.heals
    return text
