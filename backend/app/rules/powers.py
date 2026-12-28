"""Спецкарты, способности профессий и события. Все три источника используют одни эффекты."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from ..content import CATEGORIES, Card, Effect
from .errors import GameError
from .generator import AGES, card_value, fits, pick, pool
from .rng import Stream, derive
from .state import CardState, LogEntry, Note, Offer

if TYPE_CHECKING:
    from .play import Play

# Обычно действуют до голосования. Эти можно применить и после его итога
LATE = {"revive", "capacity"}
# Биология не меняется: от неё зависят возраст, стаж и беременность
CHANGEABLE = tuple(c for c in CATEGORIES if c != "biology")
SECRET_KINDS = {"peek", "forecast"}
PHOBIA = ("overcome", "light", "medium", "severe")
SEVERITY = ("remission", "light", "medium", "severe")


@dataclass(frozen=True)
class Source:
    id: str
    kind: str  # special | ability
    effect: Effect


class Powers:
    def __init__(self, play: Play):
        self.play, self.room, self.game, self.content = play, play.room, play.game, play.content

    # --- что есть у игрока и можно ли это применить ---

    def sources(self, actor: str) -> list[Source]:
        cards = self.content.cards
        result = [
            Source(i, "special", cards[i].effect) for i in self.game.specials.get(actor, []) if i in cards
        ]
        job = cards.get(self._state(actor, "profession").id)
        if job and job.power:
            result.append(Source(job.id, "ability", job.power))
        return result

    def _state(self, player: str, category: str) -> CardState:
        return self.game.characters[player].cards[category]

    def _card(self, player: str, category: str) -> Card | None:
        return self.content.cards.get(self._state(player, category).id)

    def revotable(self) -> str | None:
        """Кого изгнали только что, если результат ещё можно отменить."""
        last = self.game.results[-1] if self.game.results else None
        if self.game.stage != "result" or not last or last.kind != "exile" or last.cancelled:
            return None
        return last.exiled if last.exiled in self.game.exiled else None

    def blocked(self, actor: str, source: Source) -> str | None:
        """Код причины, почему применить нельзя, либо None."""
        game, effect = self.game, source.effect
        if source.id in game.spent:
            return "already_used"
        if self.room.phase != "round":
            return "not_now"
        if source.kind == "ability" and not self._state(actor, "profession").open:
            return "profession_closed"
        alive = game.alive()
        if effect.kind == "revote":
            # Юрист может отменить и собственное изгнание
            loser = self.revotable()
            return None if loser and (actor in alive or actor == loser) else "only_after_vote"
        if effect.ghost:
            if actor not in game.exiled:
                return "only_when_exiled"
        elif actor not in alive:
            return "exiled_cannot_act"
        stages = ("reveal", "discussion", "result") if effect.kind in LATE else ("reveal", "discussion")
        if game.stage not in stages:
            return "not_now"
        match effect.kind:
            case "bonus":
                if not self._has_open_tag(actor, effect.tag):
                    return "condition_not_met"
                if effect.reward == "shield" and not self._can_shield(actor):
                    return "no_target"
            case "capacity":
                if not 1 <= game.capacity + effect.amount <= len(alive):
                    return "capacity_limit"
            case "repair" if not game.world.broken_rooms:
                return "nothing_broken"
            case "break" if not game.world.rooms:
                return "no_target"
            case "secret" if game.world.secret_open:
                return "secret_known"
            case "forecast" if not self.room.settings.events:
                return "events_off"
            case "truce" if game.round == 1 or game.truce == game.round:
                return "not_now"
            case "quiet" if game.round == 1 or game.stage != "reveal":
                return "not_now"
            case "tiebreak" if game.judge:
                return "judge_taken"
            case "shuffle" if len(self._opened(effect.category)) < 2:
                return "few_open"
            case "reveal_all" if all(self._state(p, effect.category).open for p in alive):
                return "all_open"
            case "renew" if not self.options(actor, source)["categories"]:
                return "few_open"
            case "donate" if self._blank(actor, effect.category):
                return "nothing_to_give"
            case "room_add" | "room_swap" if not self._new_world("room"):
                return "no_target"
            case "months" if self.game.world.months + effect.amount < 1:
                return "no_target"
            case "trade" if game.offer or game.offer_refused_in == game.round:
                return "offer_wait"
        if effect.who and len(self.targets(actor, effect)) < (2 if effect.kind == "swap_two" else 1):
            return "no_target"
        return None

    def _has_open_tag(self, player: str, tag: str) -> bool:
        cards = [*self.game.characters[player].cards.values(), *self.game.loot.get(player, [])]
        return any(
            c.open and c.id in self.content.cards and tag in self.content.cards[c.id].tags for c in cards
        )

    def _opened(self, category: str) -> list[str]:
        """Оставшиеся в игре, у кого эта карта вскрыта, по порядку круга."""
        alive = self.game.alive()
        return [p for p in self.game.order if p in alive and self._state(p, category).open]

    def _blank(self, player: str, category: str) -> bool:
        card = self._card(player, category)
        return bool(card and card.blank)

    def _new_world(self, category: str) -> list[Card]:
        """Комнаты или особенности, которых в бункере ещё нет."""
        world = self.game.world
        have = {*world.rooms, *world.broken_rooms, *world.features, world.cataclysm}
        return [c for c in pool(self.content, category, self.room.settings) if c.id not in have]

    def _can_shield(self, target: str) -> bool:
        left = [p for p in self.game.alive() if p not in self.game.shields and p != target]
        return target not in self.game.shields and len(left) >= 2

    def targets(self, actor: str, effect: Effect) -> list[str]:
        """Кого можно выбрать. Список видит игрок, поэтому он строится только на открытом."""
        game = self.game
        if effect.who == "exiled":
            return [p for p in game.exiled if effect.kind != "inherit" or not self._blank(p, effect.category)]
        if effect.who == "self":
            people = [actor]
        else:
            people = [p for p in game.order if p in game.alive() and (effect.who == "any" or p != actor)]

        def suits(player: str) -> bool:
            match effect.kind:
                case "peek" | "force":
                    closed = self.play.closed(player)
                    return effect.category in closed if effect.category else bool(closed)
                case "shield":
                    return self._can_shield(player)
                case "silence" | "steal_vote" | "isolate":
                    if effect.kind == "isolate" and not self._can_shield(player):
                        return False
                    voters = [p for p in game.alive() if p not in game.muted and p != player]
                    return player not in game.muted and len(voters) >= 2
                case "steal" | "strip":
                    return not self._blank(player, effect.category)
                case "quiet":
                    started = player == self.play.speaker and game.opened_this_turn > 0
                    return player in game.turns and player not in game.excused and not started
                case "fertility":
                    # Биология бывает закрыта, поэтому сверяемся только с тем, что объявлено всем
                    wanted = "yes" if effect.amount > 0 else "no"
                    return self._state(player, "biology").value.get("fertile") != wanted
                case "ban":
                    return (player, actor) not in game.bans
                case "pact":
                    return (player, actor) not in game.bans or (actor, player) not in game.bans
                case "heal" | "heal_any":
                    state, card = self._state(player, "health"), self._card(player, "health")
                    return bool(
                        state.open and card and card.curable and state.value.get("level") != "cured"
                        and effect.system in (None, card.system)
                    )
                case "calm":
                    state = self._state(player, "phobia")
                    return state.open and state.value.get("level") != "overcome"
                case "scare":
                    state = self._state(player, "phobia")
                    return state.open and state.value.get("level") != "severe"
            return True

        return [p for p in people if suits(p)]

    def options(self, actor: str, source: Source) -> dict:
        """Что игроку нужно выбрать. None = выбирать не нужно."""
        effect = source.effect
        choose_target = effect.who in ("other", "any", "exiled")
        categories = None
        if effect.kind in ("swap", "swap_two", "replace", "peek", "force") and effect.category is None:
            categories = list(CATEGORIES if effect.kind in ("peek", "force") else CHANGEABLE)
        if effect.kind == "renew":
            categories = [c for c in CHANGEABLE if self._state(actor, c).open]
        world = self.game.world
        rooms = {
            "repair": world.broken_rooms, "break": world.rooms,
            "room_swap": world.rooms + world.broken_rooms, "feature": world.features,
        }.get(effect.kind)
        return {
            "targets": self.targets(actor, effect) if choose_target else None,
            "categories": categories,
            "rooms": rooms,
            # Нужно ли выбрать второго игрока из того же списка
            "pair": effect.kind == "swap_two",
        }

    # --- применение ---

    def use(
        self, actor: str, source_id: object, target: object, category: object, room: object,
        second: object = None,
    ) -> None:
        source = next((s for s in self.sources(actor) if s.id == source_id), None)
        if source is None:
            raise GameError("no_such_card")
        if reason := self.blocked(actor, source):
            raise GameError(reason)
        effect, options = source.effect, self.options(actor, source)
        if options["targets"] is None:
            target = actor if effect.who == "self" else None
        elif target not in options["targets"]:
            raise GameError("bad_target")
        if options["categories"] is None:
            category = effect.category
        elif category not in options["categories"]:
            raise GameError("bad_target")
        if options["rooms"] is None:
            room = None
        elif room not in options["rooms"]:
            raise GameError("bad_target")
        if not options["pair"]:
            second = None
        elif second not in options["targets"] or second == target:
            raise GameError("bad_target")
        if effect.kind in ("peek", "force") and category not in self.play.closed(target):
            raise GameError("bad_target")

        if effect.kind == "trade":
            # Потратится, только если второй игрок согласится
            self.game.offer = Offer(sender=actor, target=target)
            return
        if effect.kind in SECRET_KINDS:
            self.game.spent_secretly.append(source.id)
        else:
            self.play._checkpoint("power", actor)
        self.game.spent.append(source.id)
        entry = LogEntry(
            round=self.game.round, stage=self.game.stage, source=source.kind, card=source.id, player=actor, outcome=effect.kind,
            target=target, category=None if effect.kind == "peek" else category, room=room,
            second=second,
        )
        self._apply(effect, entry, actor, target, category, room)
        self.game.log.append(entry)

    def _apply(
        self, effect: Effect, entry: LogEntry, actor: str | None, target: str | None,
        category: str | None, room: str | None,
    ) -> None:
        game, world = self.game, self.game.world
        match effect.kind:
            case "swap":
                self._swap(actor, target, category)
            case "replace":
                self._replace(target, category)
            case "shuffle":
                self._shuffle(category)
            case "reveal_all":
                for player in game.alive():
                    self._state(player, category).open = True
            case "renew":
                self._replace(target, category)
                self._state(target, category).open = False
            case "strip":
                self._empty(target, category)
            case "inherit" | "donate":
                giver, taker = (target, actor) if effect.kind == "inherit" else (actor, target)
                state = self._state(giver, category)
                game.loot.setdefault(taker, []).append(state.model_copy(update={"open": True}, deep=True))
                entry.items.append(state.id)
                if effect.kind == "inherit":
                    self._empty(giver, category)
                else:
                    self._replace(giver, category)
            case "quiet":
                game.excused.append(target)
            case "rebirth" | "age" | "sex":
                self._change_biology(target, effect)
            case "fertility":
                self._state(target, "biology").value["fertile"] = "yes" if effect.amount > 0 else "no"
                entry.amount = effect.amount
            case "mark":
                game.marks[target] = game.marks.get(target, 0) + 1
            case "ban":
                game.bans.append((target, actor))
            case "pact":
                game.bans += [p for p in ((target, actor), (actor, target)) if p not in game.bans]
            case "friend":
                game.friends[actor] = target
                game.extra_votes[actor] = game.extra_votes.get(actor, 0) + 1
            case "steal_vote":
                game.muted.append(target)
                game.extra_votes[actor] = game.extra_votes.get(actor, 0) + 1
            case "isolate":
                game.muted.append(target)
                game.shields.append(target)
            case "tiebreak":
                game.judge = actor
            case "truce":
                game.truce = game.round
            case "cataclysm":
                card = pick(self.play.rng, self._new_world("cataclysm"), self.room.settings)
                world.cataclysm = card.id
                for field in ("survivors", "destruction", "months"):
                    setattr(world, field, self.play.rng.between(*getattr(card, field)))
                entry.items.append(card.id)
            case "room_add" | "room_swap":
                card = pick(self.play.rng, self._new_world("room"), self.room.settings)
                for rooms in (world.rooms, world.broken_rooms):
                    if room in rooms:
                        rooms.remove(room)
                world.rooms.append(card.id)
                entry.items.append(card.id)
            case "feature":
                card = pick(self.play.rng, self._new_world("feature"), self.room.settings)
                world.features[world.features.index(room)] = card.id
                entry.items.append(card.id)
            case "months":
                world.months += effect.amount
                entry.amount = effect.amount
            case "swap_two":
                self._swap(target, entry.second, category)
            case "rotate":
                self._rotate(category)
            case "redeal":
                for player in game.alive():
                    self._replace(player, category)
            case "give":
                for _ in range(effect.amount or 1):
                    if item := self._find_item(target, category, effect.tag):
                        game.loot.setdefault(target, []).append(item)
                        entry.items.append(item.id)
                if not entry.items:
                    entry.outcome = "nothing"
            case "steal":
                state = self._state(target, category)
                game.loot.setdefault(actor, []).append(state.model_copy(update={"open": True}, deep=True))
                entry.items.append(state.id)
                self._replace(target, category)
            case "master":
                self._state(target, "hobby").value = {"level": "master"}
            case "scare":
                state = self._state(target, "phobia")
                state.value = {"level": PHOBIA[PHOBIA.index(state.value["level"]) + 1]}
            case "illness":
                if not self._sicken(entry, [target]):
                    entry.outcome = "nothing"
            case "peek":
                state = self._state(target, category)
                self._note(actor, id=state.id, player=target, category=category, value=dict(state.value))
            case "force":
                self._state(target, category).open = True
            case "shield":
                game.shields.append(target)
            case "double":
                game.extra_votes[target] = game.extra_votes.get(target, 0) + 1
            case "silence":
                game.muted.append(target)
            case "guard":
                game.minus_votes[target] = game.minus_votes.get(target, 0) + 1
            case "bonus":
                entry.outcome, entry.target = effect.reward, actor
                if effect.reward == "shield":
                    game.shields.append(actor)
                else:
                    game.extra_votes[actor] = game.extra_votes.get(actor, 0) + 1
            case "capacity":
                game.capacity += effect.amount
                game.votes_left = min(game.votes_left, max(0, game.to_remove()))
                entry.amount = effect.amount
            case "repair":
                world.broken_rooms.remove(room)
                world.rooms.append(room)
            case "break":
                world.rooms.remove(room)
                world.broken_rooms.append(room)
            case "supply":
                field = f"{effect.resource}_months"
                before = getattr(world, field)
                setattr(world, field, max(0, before + effect.amount))
                entry.resource, entry.amount = effect.resource, getattr(world, field) - before
            case "secret":
                world.secret_open = True
            case "revive":
                self._revive(target)
            case "heal":
                self._state(target, "health").value = {"level": "cured"}
            case "heal_any":
                if self.play.rng.below(2):
                    self._state(target, "health").value = {"level": "cured"}
                    entry.outcome = "heal"
                else:
                    self._worsen(target)
                    entry.outcome = "heal_failed"
            case "calm":
                state = self._state(target, "phobia")
                state.value = {"level": PHOBIA[PHOBIA.index(state.value["level"]) - 1]}
                entry.outcome = "calm_full" if state.value["level"] == "overcome" else "calm"
            case "revote":
                self._revote(entry)
            case "forecast":
                self._note(actor, id=self.upcoming_event().id)
            case "none":
                entry.outcome = "nothing"

    def _note(self, viewer: str, **fields) -> None:
        self.game.notes.setdefault(viewer, []).append(Note(round=self.game.round, **fields))

    # --- карты ---

    def _swap(self, a: str, b: str, category: str) -> None:
        # Вскрытая карта остаётся вскрытой у нового хозяина: её уже все видели
        first, second = self.game.characters[a].cards, self.game.characters[b].cards
        first[category], second[category] = second[category], first[category]
        for player in (a, b):
            self._settle(player, category)

    def _shuffle(self, category: str) -> None:
        """Вскрытые карты собирают, тасуют и раздают тем же людям."""
        people = self._opened(category)
        states, left = [self._state(p, category) for p in people], list(range(len(people)))
        order: list[int] = []
        while left:
            order.append(left.pop(self.play.rng.below(len(left))))
        if order == sorted(order):
            order = order[1:] + order[:1]
        for player, index in zip(people, order):
            self.game.characters[player].cards[category] = states[index]
        for player in people:
            self._settle(player, category)

    def _empty(self, player: str, category: str) -> None:
        blank = next(c for c in self.content.by_category[category] if c.blank)
        state = self._state(player, category)
        self.game.discarded.append(state.id)
        state.id, state.value, state.open = blank.id, {}, True

    def _change_biology(self, player: str, effect: Effect) -> None:
        value, rng = self._state(player, "biology").value, self.play.rng
        taken = {ch.cards["biology"].value["age"] for ch in self.game.characters.values()}
        low, high = AGES[0][0], AGES[-1][1]
        free = [a for a in range(low, high + 1) if a not in taken]
        if effect.kind == "sex" or (effect.kind == "rebirth" and rng.below(2)):
            value["sex"] = "female" if value["sex"] == "male" else "male"
        if effect.kind == "rebirth":
            value["age"] = rng.choice(free)
        elif effect.kind == "age":
            wanted = min(high, max(low, value["age"] + effect.amount))
            value["age"] = min(free, key=lambda a: (abs(a - wanted), a))
        self._settle(player, "biology")

    def _rotate(self, category: str) -> None:
        """Каждый оставшийся получает карту соседа по кругу."""
        circle = [p for p in self.game.order if p in self.game.alive()]
        states = [self._state(p, category) for p in circle]
        for index, player in enumerate(circle):
            self.game.characters[player].cards[category] = states[index - 1]
        for player in circle:
            self._settle(player, category)

    def _held(self) -> set[str]:
        """Карты и приметы, которые уже есть у кого-то за столом."""
        states = [c for ch in self.game.characters.values() for c in ch.cards.values()]
        states += [c for items in self.game.loot.values() for c in items]
        return {i for c in states for i in (c.id, c.value.get("quirk")) if i}

    def _value(self, player: str, card: Card, held: set[str]) -> dict[str, int | str]:
        quirks = pool(self.content, "quirk", self.room.settings)
        return card_value(self.play.rng, card, self._state(player, "biology").value["age"], quirks, held)

    def _find_item(self, player: str, category: str, tag: str | None) -> CardState | None:
        held, settings = self._held(), self.room.settings
        bio = self._state(player, "biology").value
        items = [
            c for c in pool(self.content, category, settings)
            if c.id not in held and fits(c, bio["sex"], bio["age"], set())
        ]
        choice = [c for c in items if tag in c.tags] if tag else items
        choice = [c for c in choice if c.id not in self.game.discarded] or choice or items
        if not choice:
            return None
        card = pick(self.play.rng, choice, settings)
        return CardState(id=card.id, value=self._value(player, card, held), open=True)

    def _exclusive(self, player: str, category: str) -> set[str]:
        others = (self._card(player, c) for c in CATEGORIES if c not in (category, "biology"))
        return {key for card in others if card for key in card.exclusive}

    def _suits(self, player: str, category: str, card: Card) -> bool:
        bio = self._state(player, "biology").value
        return fits(card, bio["sex"], bio["age"], self._exclusive(player, category))

    def _settle(self, player: str, category: str) -> None:
        """После обмена карта может не подойти хозяину: тогда она заменяется новой.

        Отказать нельзя: отказ выдал бы содержимое закрытой карты.
        """
        if category == "biology":
            # Другой пол или возраст: проверяем все остальные карты
            for other in CHANGEABLE:
                self._settle(player, other)
            return
        state, card = self._state(player, category), self._card(player, category)
        if card and not self._suits(player, category, card):
            self._replace(player, category)
        elif "years" in state.value:
            age = self._state(player, "biology").value["age"]
            state.value = {"years": min(state.value["years"], age - 18)}

    def _replace(self, player: str, category: str, only: Callable[[Card], bool] = lambda c: True) -> None:
        state, settings = self._state(player, category), self.room.settings
        held = self._held()
        unused = [
            c for c in pool(self.content, category, settings)
            if c.id not in held and only(c) and self._suits(player, category, c)
        ]
        # Сначала новые карты, и только если они кончились, уже сброшенные
        choice = [c for c in unused if c.id not in self.game.discarded] or unused
        if not choice:
            return  # менять не на что: карта остаётся прежней
        card = pick(self.play.rng, choice, settings)
        if state.id:
            self.game.discarded.append(state.id)
        state.id = card.id
        state.value = self._value(player, card, held)

    def _worsen(self, player: str) -> None:
        state, card = self._state(player, "health"), self._card(player, "health")
        level = state.value.get("level")
        above = SEVERITY[SEVERITY.index(level) + 1:] if level in SEVERITY else ()
        worse = [s for s in above if card and s in card.levels]
        if worse:
            state.value = {"level": worse[0]}

    # --- люди ---

    def _revive(self, target: str) -> None:
        game = self.game
        game.exiled.remove(target)
        if game.stage == "reveal" and self.play.closed(target):
            game.turns.append(target)

    def _revote(self, entry: LogEntry) -> None:
        game, last = self.game, self.game.results[-1]
        entry.target = last.exiled
        last.cancelled = True
        game.exiled.remove(last.exiled)
        # Голосуют заново на тех же условиях
        game.extra_votes, game.minus_votes = dict(last.extra), dict(last.minus)
        game.muted, game.shields = list(last.muted), list(last.shields)
        game.marks, game.bans = dict(last.marks), list(last.bans)
        game.judge, game.friends = last.judge, dict(last.friends)
        game.votes_left += 1
        self.play._open_vote("exile")

    def answer_offer(self, actor: str, accept: object) -> None:
        game, offer = self.game, self.game.offer
        if offer is None or actor != offer.target:
            raise GameError("no_offer")
        source = next((s for s in self.sources(offer.sender) if s.effect.kind == "trade"), None)
        if accept is not True or source is None:
            game.offer, game.offer_refused_in = None, game.round
            return
        self.play._checkpoint("power", offer.sender)
        game.offer = None
        game.spent.append(source.id)
        self._swap(offer.sender, offer.target, "backpack")
        game.log.append(LogEntry(
            round=game.round, stage=game.stage, source="ability", card=source.id, player=offer.sender,
            outcome="swap", target=offer.target, category="backpack",
        ))

    # --- события ---

    def upcoming_event(self) -> Card:
        """Событие перед следующим раундом. Известно заранее, поэтому радист не ошибается."""
        if self.game.next_event in self.content.cards:
            return self.content.cards[self.game.next_event]
        rng = Stream(derive(self.game.entropy.encode(), "event", self.game.round + 1))
        events = pool(self.content, "event", self.room.settings)
        fresh = [e for e in events if e.id not in self.game.seen_events]
        event = pick(rng, fresh or events, self.room.settings)
        self.game.next_event = event.id
        return event

    def between_rounds(self) -> None:
        # Номер раунда уже увеличен, а событие выбиралось для «следующего»
        self.game.round -= 1
        event = self.upcoming_event()
        self.game.round += 1
        self.game.next_event = None
        self._happen(event, "event", None)

    def outside(self, actor: str, mood: object) -> None:
        """Изгнанный один раз за игру подбрасывает событие снаружи."""
        game = self.game
        if self.room.phase != "round" or game.stage == "vote":
            raise GameError("not_now")
        if actor not in game.exiled:
            raise GameError("only_exiled")
        if not self.room.settings.events:
            raise GameError("events_off")
        if actor in game.outside_used:
            raise GameError("already_used")
        if mood not in ("good", "bad"):
            raise GameError("bad_target")
        reserved = self.upcoming_event().id
        events = [
            e for e in pool(self.content, "event", self.room.settings)
            if e.mood == mood and e.id != reserved and e.effect.kind != "none"
        ]
        fresh = [e for e in events if e.id not in game.seen_events]
        self.play._checkpoint("outside", actor)
        game.outside_used.append(actor)
        self._happen(pick(self.play.rng, fresh or events, self.room.settings), "outside", actor)

    def _happen(self, event: Card, source: str, player: str | None) -> None:
        game, world, rng, effect = self.game, self.game.world, self.play.rng, event.effect
        game.seen_events.append(event.id)
        entry = LogEntry(
            round=game.round, stage="reveal" if source == "event" else game.stage,
            source=source, card=event.id, player=player, outcome=effect.kind,
        )
        alive = game.alive()
        possible = True
        match effect.kind:
            case "repair" | "break":
                rooms = world.broken_rooms if effect.kind == "repair" else world.rooms
                possible = bool(rooms)
                entry.room = rng.choice(rooms) if rooms else None
            case "secret":
                possible = not world.secret_open
            case "replace" | "give":
                entry.target, entry.category = rng.choice(alive), effect.category
            case "rotate" | "redeal":
                entry.category = effect.category
            case "shuffle":
                entry.category = effect.category
                possible = len(self._opened(effect.category)) >= 2
            case "reveal_all":
                entry.category = effect.category
                possible = any(effect.category in self.play.closed(p) for p in alive)
            case "strip" | "age" | "sex" | "rebirth":
                people = [p for p in alive if effect.kind != "strip" or not self._blank(p, effect.category)]
                possible = bool(people)
                entry.target, entry.category = rng.choice(people) if people else None, effect.category
            case "room_add":
                possible = bool(self._new_world("room"))
            case "months":
                possible = world.months + effect.amount >= 1
            case "calm" | "scare":
                people = [p for p in alive if p in self.targets(p, Effect(kind=effect.kind, who="any"))]
                possible = bool(people)
                entry.target = rng.choice(people) if people else None
            case "force":
                people = [p for p in alive if self.play.closed(p)]
                possible = bool(people)
                if people:
                    entry.target = rng.choice(people)
                    entry.category = rng.choice(self.play.closed(entry.target))
            case "illness":
                possible = self._sicken(entry, alive)
        if not possible:
            entry.outcome = "nothing"
        elif effect.kind != "illness":
            self._apply(effect, entry, None, entry.target, entry.category, entry.room)
        game.log.append(entry)

    def _sicken(self, entry: LogEntry, alive: list[str]) -> bool:
        people = [p for p in alive if self._state(p, "health").value.get("level") != "severe"]
        if not people:
            return False
        entry.target, entry.category = self.play.rng.choice(people), "health"
        level = self._state(entry.target, "health").value.get("level")
        if level in SEVERITY:
            self._worsen(entry.target)
        else:
            # Здоровый или вылеченный подхватывает что-то новое
            self._replace(entry.target, "health", only=lambda c: bool(c.levels))
        return True
