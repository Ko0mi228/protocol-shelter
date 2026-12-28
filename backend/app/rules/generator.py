"""Раздача персонажей, катаклизма и бункера."""

from __future__ import annotations

from ..content import CATEGORIES, Card, Content
from .errors import GameError
from .rng import Stream, derive
from .state import CardState, Character, Settings, World

# Вес карты по её полю chaos (0 обычная, 1 странная, 2 абсурдная)
CHAOS_WEIGHTS = {"realism": (100, 15, 2), "balance": (100, 60, 30), "trash": (20, 80, 150)}
TONES = {
    "family": {"family"},
    "dark": {"family", "dark"},
    "adult": {"family", "adult"},
    "all": {"family", "dark", "adult"},
}
PACK_BONUS = 3
TONE_BONUS = 2
RARE_DIVIDER = 5
# Возраст: (от, до, вес)
AGES = ((18, 30, 35), (31, 50, 40), (51, 70, 18), (71, 95, 7))
ATTEMPTS = 100
QUIRK_CHANCE = 45


def game_seed(secret: str, code: str, year: int, players: int, settings: Settings, number: int) -> bytes:
    return derive(secret.encode(), "game", code, year, players, settings.model_dump(), number)


def pool(content: Content, category: str, settings: Settings) -> list[Card]:
    packs = {"common", *settings.packs}
    tones = TONES[settings.humor]
    return [c for c in content.by_category.get(category, []) if c.pack in packs and c.tone in tones]


def weight(card: Card, settings: Settings, pack_bonus: int = PACK_BONUS) -> int:
    value = CHAOS_WEIGHTS[settings.chaos][card.chaos]
    if card.pack != "common":
        value *= pack_bonus
    if card.tone != "family":
        value *= TONE_BONUS
    return max(1, value // RARE_DIVIDER) if card.rare else value


def pick(rng: Stream, cards: list[Card], settings: Settings, **kwargs) -> Card:
    return rng.weighted(cards, [weight(c, settings, **kwargs) for c in cards])


def fits(card: Card, sex: str, age: int, exclusive: set[str]) -> bool:
    need = card.requires
    return (
        need.sex in (None, sex)
        and need.min_age <= age <= need.max_age
        and exclusive.isdisjoint(card.exclusive)
    )


def fresh(cards: list[Card], avoid: set[str]) -> list[Card]:
    """Без карт прошлых партий, пока есть из чего выбирать."""
    return [c for c in cards if c.id not in avoid] or cards


def card_value(
    rng: Stream, card: Card, age: int, quirks: list[Card], used: set[str]
) -> dict[str, int | str]:
    """Стаж, степень, уровень или примета: то, что пишется рядом с названием."""
    match card.category:
        case "backpack" | "large" | "trait" if rng.below(100) < QUIRK_CHANCE:
            choice = [q for q in quirks if card.category in q.applies and q.id not in used]
            return {"quirk": rng.choice(choice).id} if choice else {}
        case "profession":
            return {"years": rng.between(0, min(age - 18, 45))}
        case "health" if card.levels:
            return {"level": rng.choice(card.levels)}
        case "hobby":
            return {"level": rng.weighted(("novice", "amateur", "skilled", "master"), (30, 35, 25, 10))}
        case "phobia":
            return {"level": rng.weighted(("light", "medium", "severe"), (40, 40, 20))}
    return {}


def _character(
    rng: Stream, pools: dict[str, list[Card]], quirks: list[Card], used: set[str], ages: set[int],
    avoid: set[str], settings: Settings,
) -> Character | None:
    sex = rng.choice(("male", "female"))
    low, high, _ = rng.weighted(AGES, [w for *_, w in AGES])
    # Ровесников за столом не бывает: полос по возрасту хватает на всех
    free = [a for a in range(low, high + 1) if a not in ages]
    if not free:
        return None
    age = rng.choice(free)
    ages.add(age)
    cards = {"biology": CardState(value={"sex": sex, "age": age})}
    exclusive: set[str] = set()
    for category, available in pools.items():
        candidates = [c for c in available if c.id not in used and fits(c, sex, age, exclusive)]
        if not candidates:
            return None
        card = pick(rng, fresh(candidates, avoid), settings)
        used.add(card.id)
        exclusive.update(card.exclusive)
        value = card_value(rng, card, age, quirks, used)
        if "quirk" in value:
            used.add(value["quirk"])
        cards[category] = CardState(id=card.id, value=value)
    return Character(cards={category: cards[category] for category in CATEGORIES})


def deal(
    content: Content, seed: bytes, players: int, settings: Settings, avoid: set[str] = frozenset()
) -> list[Character]:
    quirks = pool(content, "quirk", settings)
    pools = {c: pool(content, c, settings) for c in CATEGORIES if c != "biology"}
    for attempt in range(ATTEMPTS):
        # Последнему игроку могло не хватить подходящих карт: раздаём заново
        rng = Stream(derive(seed, "deal", attempt))
        used: set[str] = set()
        ages: set[int] = set()
        characters: list[Character] = []
        while len(characters) < players:
            character = _character(rng, pools, quirks, used, ages, avoid, settings)
            if character is None:
                break
            characters.append(character)
        else:
            return characters
    raise GameError("not_enough_cards")


def deal_specials(
    content: Content, seed: bytes, players: int, settings: Settings, avoid: set[str] = frozenset()
) -> list[list[str]]:
    """По 2 спецкарты из разных групп каждому."""
    available = pool(content, "special", settings)
    for attempt in range(ATTEMPTS):
        rng, left, hands = Stream(derive(seed, "specials", attempt)), list(available), []
        for _ in range(players):
            hand: list[Card] = []
            for _ in range(2):
                choice = [c for c in left if all(c.effect.group != h.effect.group for h in hand)]
                if not choice:
                    break
                hand.append(pick(rng, fresh(choice, avoid), settings))
                left.remove(hand[-1])
            if len(hand) < 2:
                break
            hands.append([c.id for c in hand])
        else:
            return hands
    raise GameError("not_enough_cards")


def seating(seed: bytes, players: list[str]) -> list[str]:
    """Случайный порядок хода: не тот, в котором люди заходили в комнату."""
    rng, left, order = Stream(derive(seed, "seating")), list(players), []
    while left:
        order.append(left.pop(rng.below(len(left))))
    return order


def _several(rng: Stream, cards: list[Card], count: int, settings: Settings, avoid: set[str]) -> list[str]:
    left, taken = list(cards), []
    for _ in range(min(count, len(left))):
        card = pick(rng, fresh(left, avoid), settings)
        left.remove(card)
        taken.append(card.id)
    return taken


def make_world(
    content: Content, seed: bytes, reroll: int, settings: Settings, avoid: set[str] = frozenset()
) -> World:
    rng = Stream(derive(seed, "world", reroll))
    # Катаклизм задаёт тему партии, поэтому свой пак почти всегда важнее общего слоя
    cataclysm = pick(
        rng, fresh(pool(content, "cataclysm", settings), avoid), settings, pack_bonus=12
    )
    months = rng.between(*cataclysm.months)
    rooms = _several(rng, pool(content, "room", settings), rng.between(6, 8), settings, set())
    broken = rng.between(1, 3)
    return World(
        cataclysm=cataclysm.id,
        survivors=rng.between(*cataclysm.survivors),
        destruction=rng.between(*cataclysm.destruction),
        months=months,
        area=rng.between(8, 40) * 10,
        # Еды и воды бывает меньше срока: иначе не о чем спорить
        food_months=rng.between(max(2, months // 3), months + 2),
        water_months=rng.between(max(2, months // 3), months + 2),
        rooms=rooms[broken:],
        broken_rooms=rooms[:broken],
        features=_several(rng, pool(content, "feature", settings), 3, settings, avoid),
        secret=pick(rng, fresh(pool(content, "secret", settings), avoid), settings).id,
    )
