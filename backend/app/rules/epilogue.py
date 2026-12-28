"""Эпилог: что стало с бункером и изгнанными. Считается по тегам карт, без внешних сервисов."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

from ..content import Card, Content, Tale, Text
from .generator import TONES
from .rng import Stream, derive
from .state import Award, Chapter, Epilogue, Fate, Line, Room

MONTHS = (3, 6, 9, 12)
# Главы и последний шаг: итог с наградами
STEPS = len(MONTHS) + 1

# Тег -> (что он меняет, насколько)
EFFECTS = {
    "food": ("food", 1.0), "water": ("water", 1.0), "medicine": ("health", 1.0),
    "infection": ("health", -1.0), "burden": ("health", -0.5),
    "tech": ("tech", 1.0), "craft": ("tech", 0.7), "science": ("tech", 0.5),
    "sabotage": ("tech", -1.0), "waste": ("food", -0.5),
    "morale": ("peace", 0.7), "comfort": ("peace", 0.6), "leadership": ("peace", 0.8),
    "conflict": ("peace", -0.8), "panic": ("peace", -0.7),
    "defense": ("safety", 1.0), "strength": ("safety", 0.6), "risk": ("safety", -0.6),
}
NEEDS = ("food", "water", "health", "tech", "peace", "safety")
BAD = {"conflict", "panic", "infection", "burden", "sabotage", "waste", "infertile", "risk"}
# Среднее и разброс по случайным раздачам: с ними сравнивается команда
USUAL = {
    "food": (2.2, 1.35), "water": (0.65, 0.75), "health": (-0.65, 1.4),
    "tech": (4.25, 1.75), "peace": (1.45, 1.85), "safety": (1.9, 1.5),
}

BASE = {"profession": 3.0, "large": 2.0, "health": 2.0}
LEVELS = {
    "hobby": {"novice": 0.5, "amateur": 0.8, "skilled": 1.2, "master": 1.8},
    "health": {"remission": 0.3, "light": 0.5, "medium": 1.0, "severe": 1.6, "cured": 0.0},
    "phobia": {"overcome": 0.0, "light": 0.5, "medium": 1.0, "severe": 1.5},
}
FORMS = {
    "months": {"ru": ("месяц", "месяца", "месяцев"), "uk": ("місяць", "місяці", "місяців")},
    "years": {"ru": ("год", "года", "лет"), "uk": ("рік", "роки", "років")},
}


@dataclass(frozen=True)
class Trait:
    """Один тег одной карты игрока."""

    player: str
    category: str
    card: Card
    tag: str
    power: float


def _count(word: str, n: int, lang: str) -> str:
    one, few, many = FORMS[word][lang]
    if n % 10 == 1 and n % 100 != 11:
        return f"{n} {one}"
    return f"{n} {few if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else many}"


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


class Writer:
    def __init__(self, room: Room, content: Content):
        self.room, self.game, self.content = room, room.game, content
        self.world = self.game.world
        self.rng = Stream(derive(self.game.entropy.encode(), "epilogue"))
        self.names = {p.id: p.name for p in room.players}
        tones = TONES[room.settings.humor]
        self.tales = [t for t in content.tales if t.tone in tones]
        self.used: set[int] = set()
        self.traits = {p: self._traits(p) for p in self.game.characters}

    # --- сила команды ---

    def _card(self, card_id: str | None) -> Card | None:
        card = self.content.cards.get(card_id)
        return None if card is None or card.blank else card

    def _states(self, player: str):
        yield from self.game.characters[player].cards.items()
        for item in self.game.loot.get(player, []):
            if card := self._card(item.id):
                yield card.category, item

    def _traits(self, player: str) -> list[Trait]:
        found = []
        for category, state in self._states(player):
            if (card := self._card(state.id)) is None:
                continue
            power = BASE.get(category, 1.0) * LEVELS.get(category, {}).get(state.value.get("level"), 1.0)
            if category == "profession":
                power *= 0.7 + min(state.value.get("years", 0), 15) / 25
            if power:
                found += [Trait(player, category, card, tag, power) for tag in card.tags]
        return found

    def _cures(self, players: list[str]) -> list[tuple[str, str, Card]]:
        """(врач, больной, болезнь), если нужный врач оказался в той же группе."""
        cures = []
        for patient in players:
            state = self.game.characters[patient].cards["health"]
            illness = self._card(state.id)
            if not illness or not illness.curable or state.value.get("level") == "cured":
                continue
            for doctor in players:
                job = self._card(self.game.characters[doctor].cards["profession"].id)
                if doctor != patient and job and job.heals == illness.system:
                    cures.append((doctor, patient, illness))
        return cures

    def raw(self, players: list[str]) -> dict[str, float]:
        total = dict.fromkeys(NEEDS, 0.0)
        for player in players:
            for trait in self.traits[player]:
                need, sign = EFFECTS.get(trait.tag, ("health", 0.0))
                total[need] += sign * trait.power
        total["health"] += 2 * len({patient for _, patient, _ in self._cures(players)})
        # Один врач нужен и троим, и десятерым: польза растёт медленнее, чем команда
        return {need: value / max(1, len(players)) ** 0.6 for need, value in total.items()}

    def needs(self, players: list[str], inside: bool) -> dict[str, float]:
        """Насколько команда лучше (+) или хуже (-) обычной, от -2 до 2."""
        score = {need: (value - USUAL[need][0]) / USUAL[need][1] for need, value in self.raw(players).items()}
        if inside:
            around = [(card, 0.25) for card in (*self.world.rooms, *self.world.features)]
            for card_id, share in [*around, (self.world.secret, 0.5)]:
                card = self._card(card_id)
                for tag in card.tags if card else ():
                    need, sign = EFFECTS.get(tag, ("health", 0.0))
                    score[need] += sign * share
            score["tech"] -= 0.25 * len(self.world.broken_rooms)
        return {need: _clamp(value, -2, 2) for need, value in score.items()}

    def _wanted(self) -> set[str]:
        """Что особенно важно при этой катастрофе."""
        card = self._card(self.world.cataclysm)
        return {EFFECTS[tag][0] for tag in (card.tags if card else ()) if tag in EFFECTS}

    def chances(self, players: list[str], inside: bool) -> list[int]:
        score, wanted, world = self.needs(players, inside), self._wanted(), self.world
        weights = {need: 2 if need in wanted else 1 for need in NEEDS}
        strength = sum(score[n] * weights[n] for n in NEEDS) / sum(weights.values())
        result, best = [], 97.0
        for i, months in enumerate(MONTHS):
            chance = (82 if inside else 58) + 38 * strength - 6 * i
            if inside:
                hungry = min(months, world.months)
                for need, stock in (("food", world.food_months), ("water", world.water_months)):
                    # Умелые люди растягивают запасы
                    chance -= 2.5 * max(0, hungry - stock - 2 * max(0.0, score[need]))
            if not inside or months >= world.months:
                chance += (world.survivors - world.destruction) * (0.12 if inside else 0.2)
            best = _clamp(chance, 3, best)
            result.append(round(best))
        return result

    # --- фразы ---

    def _find(self, kind: str, key: str = "", side: str | None = None) -> list[Tale]:
        found = [t for t in self.tales if t.kind == kind and t.key == key and t.side in (None, side)]
        return [t for t in found if id(t) not in self.used] or found

    def _fill(self, text: Text, words: dict, mood: str | None = None) -> Line:
        """Подстановка за один проход: имя вида «{card}» ничего не сломает."""

        def render(lang: str) -> str:
            def word(match: re.Match) -> str:
                value = words[match[1]]
                if isinstance(value, Text):
                    return getattr(value, lang)
                return _count(match[1], value, lang) if match[1] in FORMS else str(value)

            return re.sub(r"\{(\w+)\}", word, getattr(text, lang))

        return Line(ru=render("ru"), uk=render("uk"), mood=mood)

    def _say(self, kind: str, key: str = "", side: str | None = None, mood: str | None = None, **words) -> list[Line]:
        found = self._find(kind, key, side)
        if not found:
            return []
        tale = self.rng.choice(found)
        self.used.add(id(tale))
        return [self._fill(tale.text, words, mood)]

    def _beat(self, players: list[str], place: str, good: bool, told: set, silent: set[str], must: bool) -> Line | None:
        """Случай с конкретным человеком и его картой."""
        wanted = self._wanted()
        options: list[tuple[Trait, list[Tale]]] = []
        for player in players:
            if must and player not in silent:
                continue
            for trait in self.traits[player]:
                if (player, trait.card.id) in told:
                    continue
                tales = [
                    t for t in self._find("beat", trait.tag, place)
                    if trait.category in t.source and (len(players) > 1 or "{other}" not in t.text.ru)
                ]
                if tales:
                    options.append((trait, tales))
        options = [o for o in options if (o[0].tag not in BAD) == good] or options
        # Новая фраза лучше повторённой
        options = [o for o in options if any(id(t) not in self.used for t in o[1])] or options
        if not options:
            return None
        weights = [
            max(1, round(10 * t.power * (2 if EFFECTS.get(t.tag, ("",))[0] in wanted else 1) * (5 if t.player in silent else 1)))
            for t, _ in options
        ]
        trait, tales = self.rng.weighted(options, weights)
        tale = self.rng.choice(tales)
        self.used.add(id(tale))
        told.add((trait.player, trait.card.id))
        silent.discard(trait.player)
        words = {"who": self.names[trait.player], "card": trait.card.name}
        if "{other}" in tale.text.ru:
            words["other"] = self.names[self.rng.choice([p for p in players if p != trait.player])]
        return self._fill(tale.text, words, "bad" if trait.tag in BAD else "good")

    def _parents(self, players: list[str]) -> list[tuple[str, str]]:
        """Кто с кем может стать родителями."""
        can: dict[str, list[str]] = {"female": [], "male": []}
        for player in players:
            value = self.game.characters[player].cards["biology"].value
            fertile = value.get("fertile")
            if fertile is None:
                young = value["age"] <= (45 if value["sex"] == "female" else 65)
                fertile = "yes" if young and all(t.tag != "infertile" for t in self.traits[player]) else "no"
            if fertile == "yes":
                can[value["sex"]].append(player)
        return [(w, m) for w in can["female"] for m in can["male"]]

    def _expecting(self, players: list[str]) -> list[str]:
        cards = {p: self._card(self.game.characters[p].cards["health"].id) for p in players}
        return [p for p, card in cards.items() if card and "repro" in card.tags and card.requires.sex == "female"]

    def _opening(self, inside: bool, i: int, chance: int, score: dict[str, float], said: set[str]) -> list[Line]:
        months, world = MONTHS[i], self.world
        mood = "good" if chance >= 65 else "mid" if chance >= 40 else "bad"
        tone = None if mood == "mid" else mood
        if not inside:
            return self._say("open", mood, "out", tone)
        if months >= world.months:
            if "door" in said:
                return self._say("open", "free_good" if chance >= 50 else "free_bad", "in", "good" if chance >= 50 else "bad")
            said.add("door")
            return self._say("open", "door", "in", "good")
        for need, stock in (("food", world.food_months), ("water", world.water_months)):
            if need not in said and months > stock + 2 * max(0.0, score[need]):
                said.add(need)
                return self._say("open", f"{need}_out", "in", "bad")
        if months == MONTHS[-1]:
            return self._say("open", "wait", "in", months=world.months - months)
        if mood == "good" and said:
            # Полки уже пусты: хвастаться рано
            mood, tone = "mid", None
        return self._say("open", mood, "in", tone)

    def _around(self, inside: bool, i: int) -> list[Line]:
        """Бункер и катастрофа тоже участвуют."""
        if not inside:
            card = self._card(self.world.cataclysm)
            return self._say("threat", "", "out", "bad", threat=self.rng.choice(card.threats)) if i == 0 and card else []
        if MONTHS[i] >= self.world.months or i not in (1, 2):
            return []
        card = self._card(self.world.secret if i == 1 else self.rng.choice(self.world.features or [""]))
        if not card:
            return []
        mood = "bad" if BAD & set(card.tags) or not card.tags else "good"
        return self._say("secret" if i == 1 else "feature", mood, "in", mood, card=card.name)

    def fate(self, players: list[str], inside: bool) -> Fate | None:
        if not players:
            return None
        score, chances = self.needs(players, inside), self.chances(players, inside)
        told: set[tuple[str, str]] = set()
        said: set[str] = set()
        silent = set(players)
        per_chapter = 3 if len(players) > 2 else 2
        special = self._milestones(players, inside, chances, told)
        chapters = []
        for i, chance in enumerate(chances):
            lines = self._opening(inside, i, chance, score, said) + self._around(inside, i)
            place = "in" if inside and MONTHS[i] < self.world.months else "out"
            moods = [True, False, True] if chance >= 60 else [False, True, chance >= 35]
            for j, good in enumerate(moods[:per_chapter]):
                left = per_chapter * (len(MONTHS) - i) - j
                # Каждого вспомнят хотя бы раз
                if line := self._beat(players, place, good, told, silent, len(silent) >= left):
                    lines.append(line)
            chapters.append(Chapter(months=MONTHS[i], chance=chance, lines=lines + special.get(i, [])))
        final = chances[-1]
        key = "great" if final >= 70 else "good" if final >= 45 else "thin" if final >= 25 else "dead"
        if key == "dead" and "door" in said:
            key = "dead_free"
        return Fate(
            players=players, chapters=chapters,
            verdict=self._say("verdict", key, "in" if inside else "out", "good" if final >= 45 else None if final >= 25 else "bad")[0],
            needs={need: round(value) + 3 for need, value in score.items()},
        )

    def _milestones(self, players: list[str], inside: bool, chances: list[int], told: set) -> dict[int, list[Line]]:
        """Лечение и дети: случаются, только если карты это позволяют."""
        events: dict[int, list[Line]] = {}
        if cures := self._cures(players):
            doctor, patient, illness = self.rng.choice(cures)
            told.add((patient, illness.id))
            events[self.rng.below(3)] = self._say(
                "cure", "", None, "good", who=self.names[doctor], other=self.names[patient], card=illness.name
            )
        side = "in" if inside and MONTHS[1] < self.world.months else "out"
        if mothers := self._expecting(players):
            mother = self.rng.choice(mothers)
            told.add((mother, self.game.characters[mother].cards["health"].id))
            events.setdefault(1, []).extend(self._say("birth", "", side, "good", who=self.names[mother]))
        elif chances[-1] >= 40 and (pairs := self._parents(players)) and self.rng.below(100) < 60:
            woman, man = self.rng.choice(pairs)
            events.setdefault(3, []).extend(
                self._say("baby", "", None, "good", who=self.names[woman], other=self.names[man])
            )
        return events

    # --- награды ---

    def awards(self, inside: list[str], outside: list[str]) -> list[Award]:
        everyone = [p for p in self.game.order if p in inside or p in outside]
        found: list[Award] = []

        def give(award: str, who: dict[str, float], **words) -> None:
            """Награду получает только настоящий победитель, вторых мест не бывает."""
            who = {p: value for p, value in who.items() if p in everyone}
            if not who:
                return
            top = max(who.values())
            winner = self.rng.choice([p for p in everyone if who.get(p) == top])
            held = sum(a.player == winner for a in found)
            if held >= (2 if len(found) < 6 else 1):
                return
            own = {key: value[winner] if isinstance(value, dict) else value for key, value in words.items()}
            tale = self._find("award", award)[0]
            found.append(Award(
                id=award, player=winner, title=Line(**tale.title.model_dump()),
                text=self._fill(tale.text, {"who": self.names[winner], **own}),
            ))

        votes = [r for r in self.game.results if r.kind == "exile" and r.exiled and not r.cancelled]
        cast = Counter(p for r in votes for p in r.ballots)
        hits = Counter(p for r in votes for p, target in r.ballots.items() if target == r.exiled)
        against = Counter(target for r in votes for target in r.ballots.values())
        base = self.chances(inside, True)[-1] if inside else 0

        swaps: dict[str, tuple[int, str]] = {}
        for player in outside:
            tries = [(self.chances([*(p for p in inside if p != other), player], True)[-1], other) for other in inside]
            if tries and max(tries)[0] >= base + 5 and player in self.game.exiled:
                swaps[player] = max(tries)
        give(
            "regret", {p: chance for p, (chance, _) in swaps.items()}, m=base,
            n={p: chance for p, (chance, _) in swaps.items()},
            other={p: self.names[other] for p, (_, other) in swaps.items()},
        )
        give("puppet", {p: n + n / cast[p] / 10 for p, n in hits.items() if n >= 2}, n=hits, m=cast)
        without = {
            p: self.chances([q for q in inside if q != p], True)[-1] for p in inside if len(inside) > 1
        }
        give("hope", {p: base - chance for p, chance in without.items() if base - chance >= 3}, n=without)
        give("boomerang", {r.exiled: 1 for r in votes if r.exiled in inside})
        give("revenge", {
            e.player: 1 for e in self.game.log if e.player in outside and (
                e.source == "outside"
                or ((card := self._card(e.card)) and card.effect and card.effect.ghost)
            )
        })
        give("teflon", {p: against[p] for p in inside if against[p] >= 2}, n=against)
        give("unanimous", {
            r.exiled: len(r.ballots) for r in votes if r.exiled in outside and len(r.ballots) > 3
            and all(target == r.exiled for p, target in r.ballots.items() if p != r.exiled)
        })
        give("lot", {r.exiled: 1 for r in votes if r.by_lot and r.exiled in outside})
        played = Counter(e.player for e in self.game.log if e.source in ("special", "ability") and e.player)
        give("cards", {p: n for p, n in played.items() if n >= 2}, n=played)
        peace = {
            p: sum(EFFECTS[t.tag][1] * t.power for t in self.traits[p] if EFFECTS.get(t.tag, ("",))[0] == "peace")
            for p in everyone
        }
        give("storm", {p: -value for p, value in peace.items() if value <= -3})
        give("soul", {p: value for p, value in peace.items() if p in inside and value >= 3})
        loot = {p: len(items) for p, items in self.game.loot.items() if len(items) >= 2}
        give("loot", loot, n=loot)
        useful = {
            p: sum(EFFECTS.get(t.tag, ("", 0.0))[1] * t.power for t in self.traits[p]) for p in outside
        }
        give("robinson", useful if len(outside) > 1 and max(useful.values()) > 0 else {})
        give("blind", {p: n for p, n in cast.items() if n >= 2 and not hits[p]}, n=cast)
        ill = {
            p: card for p in everyone if self.game.characters[p].cards["health"].value.get("level") == "severe"
            and (card := self._card(self.game.characters[p].cards["health"].id))
        }
        give("hospital", dict.fromkeys(ill, 1), card={p: card.name for p, card in ill.items()})
        give("ghost", {p: 1 for p in inside if len(votes) > 1 and not against[p]})
        ages = {p: self.game.characters[p].cards["biology"].value["age"] for p in everyone}
        give("elder", ages, years=ages)
        give("young", {p: -age for p, age in ages.items()}, years=ages)

        # Без приза никто не уходит
        for player in everyone:
            if any(a.player == player for a in found):
                continue
            choices = [
                (tale, card) for category, state in self.game.characters[player].cards.items()
                if (card := self._card(state.id)) for tale in self._find("prize", category)
            ]
            choices = [c for c in choices if id(c[0]) not in self.used] or choices
            if choices:
                tale, card = self.rng.choice(choices)
                self.used.add(id(tale))
                found.append(Award(
                    id=f"prize_{tale.key}", player=player, title=Line(**tale.title.model_dump()),
                    text=self._fill(tale.text, {"card": card.name}),
                ))
        return found

    def write(self) -> Epilogue:
        inside = [p for p in self.game.order if p in self.game.alive()]
        outside = [p for p in self.game.order if p not in inside]
        bunker, wild = self.fate(inside, True), self.fate(outside, False)
        summary = []
        if bunker and wild:
            gap = bunker.chapters[-1].chance - wild.chapters[-1].chance
            summary += self._say("compare", "in" if gap > 10 else "out" if gap < -10 else "same")
        if inside:
            summary += self._say("compare", "kids" if self._expecting(inside) or self._parents(inside) else "no_kids")
        # Убранные ведущим живут в эпилоге, но наград не получают: они не играли до конца
        awards = self.awards(inside, [p for p in outside if p not in self.game.removed])
        return Epilogue(inside=bunker, outside=wild, summary=summary, awards=awards)
