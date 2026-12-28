"""Единственное место, где состояние превращается в сообщение для игрока.

Поля перечисляются явно. Не отдавай сюда model_dump() целиком: так утекают
токены и чужие закрытые карты.
"""

from __future__ import annotations

from .content import Content
from .rules.epilogue import STEPS
from .rules.play import Play
from .rules.powers import Powers
from .rules.state import CardState, Character, Epilogue, Fate, Game, Room, VoteResult, World


def view_for(
    room: Room, viewer_id: str, online: set[str], host_claimable: bool, now: float, content: Content
) -> dict:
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
            **_progress(room, room.game, viewer_id, now, content),
            **_powers(room, room.game, viewer_id, now, content),
            "world": _world(room.game.world),
            "epilogue": _epilogue(room.game.epilogue) if room.phase == "final" else None,
            "characters": {
                player_id: _character(character, mine=player_id == viewer_id)
                for player_id, character in room.game.characters.items()
            },
        }
    return view


def _progress(room: Room, game: Game, viewer_id: str, now: float, content: Content) -> dict:
    play = Play(room, now, content)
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
            "voters": play.voters(),
            "voted": sorted(vote.ballots),
            "mine": vote.ballots.get(viewer_id),
            "choices": play.choices(viewer_id),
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


def _powers(room: Room, game: Game, viewer_id: str, now: float, content: Content) -> dict:
    powers = Powers(Play(room, now, content))
    final = room.phase == "final"
    offer = game.offer if game.offer and viewer_id in (game.offer.sender, game.offer.target) else None
    return {
        # Свои спецкарты и способность: что нужно выбрать и почему нельзя применить
        "powers": [
            {
                "id": source.id,
                "source": source.kind,
                "kind": source.effect.kind,
                "spent": source.id in game.spent,
                "blocked": powers.blocked(viewer_id, source),
                **powers.options(viewer_id, source),
            }
            for source in powers.sources(viewer_id)
        ],
        # Чужие спецкарты: сколько осталось, а в финале какие были
        "specialsLeft": {p: sum(c not in game.spent for c in cards) for p, cards in game.specials.items()},
        "specials": game.specials if final else {},
        # Добыча вскрыта для всех
        "loot": {
            p: [_loot(item, content) for item in items] for p, items in game.loot.items()
        },
        "notes": [
            {"round": n.round, "id": n.id, "player": n.player, "category": n.category, "value": n.value}
            for n in game.notes.get(viewer_id, [])
        ],
        "log": [entry.model_dump() for entry in game.log],
        "offer": offer and {"sender": offer.sender, "target": offer.target},
        "effects": {
            "shields": game.shields, "muted": game.muted,
            "extra": game.extra_votes, "minus": game.minus_votes,
            "marks": game.marks, "bans": game.bans, "judge": game.judge, "friends": game.friends,
            "truce": game.truce == game.round and room.phase == "round", "excused": game.excused,
        },
        "revotable": powers.revotable(),
        "canOutside": (
            room.phase == "round" and room.settings.events
            and viewer_id in game.exiled and viewer_id not in game.outside_used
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
        "extra": result.extra,
        "minus": result.minus,
        "marks": result.marks,
        "byJudge": result.by_judge,
        "cancelled": result.cancelled,
    }


def _card(card: CardState) -> dict:
    return {"id": card.id, "value": card.value, "open": card.open}


def _loot(item: CardState, content: Content) -> dict:
    card = content.cards.get(item.id)
    return {**_card(item), "category": card.category if card else "backpack"}


def _character(character: Character, *, mine: bool) -> dict:
    """Закрытая чужая карта превращается в null: ни id, ни значения."""
    return {
        category: _card(card) if mine or card.open else None
        for category, card in character.cards.items()
    }


def _epilogue(epilogue: Epilogue | None) -> dict | None:
    """Только открытые ведущим главы: чем всё кончится, заранее не узнать."""
    if epilogue is None:
        return None
    done = epilogue.shown >= STEPS

    def fate(side: Fate | None) -> dict | None:
        return side and {
            "players": side.players,
            "chapters": [
                {"months": c.months, "chance": c.chance, "lines": [line.model_dump() for line in c.lines]}
                for c in side.chapters[: epilogue.shown]
            ],
            "verdict": side.verdict.model_dump() if done else None,
            "needs": side.needs if done else None,
        }

    return {
        "shown": epilogue.shown,
        "inside": fate(epilogue.inside),
        "outside": fate(epilogue.outside),
        "summary": [line.model_dump() for line in epilogue.summary] if done else [],
        "awards": [
            {"id": a.id, "player": a.player, "title": a.title.model_dump(), "text": a.text.model_dump()}
            for a in epilogue.awards
        ] if done else [],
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
    states = [card for cards in game["characters"].values() for card in cards.values() if card]
    states += [item for items in game["loot"].values() for item in items] + game["notes"]
    ids.update(state["value"].get("quirk") for state in states)
    ids.update(item["id"] for items in game["loot"].values() for item in items)
    ids.update(item for entry in game["log"] for item in entry["items"])
    ids.update(entry["room"] for entry in game["log"])
    ids.update(power["id"] for power in game["powers"])
    ids.update(note["id"] for note in game["notes"])
    ids.update(entry["card"] for entry in game["log"])
    ids.update(card for cards in game["specials"].values() for card in cards)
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
    if card.power:
        text["ability"], text["heals"] = card.ability or "heal", card.heals
    return text
