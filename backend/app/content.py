"""Карты из backend/content. Ошибка в любой карте останавливает запуск сервера."""

from __future__ import annotations

import json
import re
from functools import cached_property
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

CONTENT_DIR = Path(__file__).resolve().parent.parent / "content"

# Файл -> категория карты персонажа
CHARACTER_FILES = {
    "professions": "profession", "bodies": "body", "health": "health", "traits": "trait",
    "hobbies": "hobby", "phobias": "phobia", "large_items": "large", "backpack": "backpack",
    "extras": "extra",
}
ACTION_FILES = {"specials": "special", "events": "event"}
WORLD_FILES = {"cataclysms": "cataclysm", "rooms": "room", "features": "feature", "secrets": "secret", "quirks": "quirk"}
# Порядок карт у игрока. Биология не карта из файла, а пол и возраст.
CATEGORIES = ("profession", "biology", "body", "health", "trait", "hobby", "phobia", "large", "backpack", "extra")
WITH_HELP = {"special", "profession", "health", "trait", "hobby", "phobia", "large", "backpack"}

TAGS = {
    # помогают
    "medicine", "food", "water", "tech", "defense", "science", "morale", "leadership",
    "repro", "strength", "craft", "comfort",
    # мешают
    "conflict", "panic", "infection", "burden", "sabotage", "waste", "infertile", "risk",
}
SYSTEMS = {
    "ent", "heart", "teeth", "lungs", "stomach", "skin", "eyes", "nerves", "psyche", "joints",
    "endocrine", "urinary", "repro", "blood", "immune",
}
MIXED_WORD = re.compile(r"[A-Za-z][А-Яа-яЁёІіЇїЄєҐґ]|[А-Яа-яЁёІіЇїЄєҐґ][A-Za-z]")


class ContentError(Exception):
    pass


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class Text(Strict):
    ru: str
    uk: str

    @model_validator(mode="after")
    def check(self):
        for lang, value in (("ru", self.ru), ("uk", self.uk)):
            if not value.strip() or value != value.strip():
                raise ValueError(f"{lang}: пустой текст или лишние пробелы")
            if MIXED_WORD.search(value):
                raise ValueError(f"{lang}: латинская буква внутри слова: {value!r}")
        if re.search("[ыэъё]", self.uk, re.I):
            raise ValueError(f"uk: русская буква: {self.uk!r}")
        if re.search("[іїєґ]", self.ru, re.I):
            raise ValueError(f"ru: украинская буква: {self.ru!r}")
        return self


class Requires(Strict):
    sex: Literal["male", "female"] | None = None
    min_age: int = 18
    max_age: int = 95


# Что можно получить сверх своих десяти карт и что можно отнять
LOOT = ("backpack", "large", "hobby", "phobia", "trait", "extra")
ITEMS = ("backpack", "large")
GROUPS = {
    "loot": ("give", "steal", "inherit", "donate"), "swap": ("swap", "swap_two", "rotate", "shuffle"),
    "replace": ("replace", "redeal", "renew"), "biology": ("rebirth", "age", "sex", "fertility"),
    "help": ("heal", "calm", "master"), "scare": ("illness", "scare", "strip"),
    "bunker": ("repair", "secret", "room_add", "room_swap", "feature"),
    "open": ("force", "reveal_all"),
}
NEEDS_CATEGORY = ("rotate", "redeal", "shuffle", "reveal_all")


class Effect(Strict):
    """Что делает спецкарта, профессия или событие. Правила в rules/powers.py."""

    kind: Literal[
        "swap", "replace", "peek", "force", "shield", "double", "silence", "capacity", "repair",
        "break", "supply", "secret", "bonus", "revive", "heal", "heal_any", "calm", "revote",
        "guard", "forecast", "trade", "illness", "none",
        "give", "steal", "swap_two", "rotate", "redeal", "scare", "master",
        # Карты
        "shuffle", "reveal_all", "renew", "strip", "inherit", "donate", "quiet",
        "rebirth", "age", "sex", "fertility",
        # Голосование
        "mark", "ban", "pact", "friend", "steal_vote", "isolate", "tiebreak", "truce",
        # Мир
        "cataclysm", "room_add", "room_swap", "feature", "months",
    ]
    who: Literal["self", "other", "any", "exiled"] | None = None
    # Пусто = категорию выбирает игрок
    category: str | None = None
    amount: int = 0
    resource: Literal["food", "water"] | None = None
    system: str | None = None
    tag: str | None = None
    reward: Literal["shield", "double"] | None = None
    # Играет только изгнанный
    ghost: bool = False

    @model_validator(mode="after")
    def check(self):
        if self.category and self.category not in CATEGORIES:
            raise ValueError(f"неизвестная категория: {self.category}")
        if self.kind == "supply" and not (self.resource and self.amount):
            raise ValueError("supply: нужны resource и amount")
        if self.kind == "capacity" and not self.amount:
            raise ValueError("capacity: нужен amount")
        if self.tag and self.tag not in TAGS:
            raise ValueError(f"неизвестный тег: {self.tag}")
        if self.kind == "give" and self.category not in LOOT:
            raise ValueError(f"give: category из {LOOT}")
        if self.kind in ("steal", "strip", "inherit", "donate") and self.category not in ITEMS:
            raise ValueError(f"{self.kind}: только рюкзак или крупный инвентарь")
        if self.kind in NEEDS_CATEGORY and self.category is None:
            raise ValueError(f"{self.kind}: нужна category")
        if self.kind in ("rotate", "redeal", "shuffle") and self.category == "biology":
            raise ValueError(f"{self.kind}: биологию так менять нельзя")
        if self.kind in ("age", "fertility", "months") and not self.amount:
            raise ValueError(f"{self.kind}: нужен amount")
        if self.ghost and self.who == "self":
            raise ValueError("изгнанный не может выбрать себя")
        if self.kind == "bonus" and not (self.tag in TAGS and self.reward):
            raise ValueError("bonus: нужны известный tag и reward")
        return self

    @property
    def group(self) -> str:
        """Две спецкарты игрока всегда из разных групп."""
        if self.ghost:
            return "ghost"
        for group, kinds in GROUPS.items():
            if self.kind in kinds:
                return group
        if self.kind == "supply" and self.amount > 0:
            return "bunker"
        return "sabotage" if self.kind in ("break", "supply") else self.kind


# Способности профессий, утверждённые заказчиком. «Ступень» запаса = 2 месяца
ABILITIES = {
    "revive": Effect(kind="revive", who="exiled"),
    "repair": Effect(kind="repair"),
    "water": Effect(kind="supply", resource="water", amount=2),
    "food": Effect(kind="supply", resource="food", amount=2),
    "calm": Effect(kind="calm", who="other"),
    "heal_any": Effect(kind="heal_any", who="other"),
    "revote": Effect(kind="revote"),
    "peek": Effect(kind="peek", who="other"),
    "search": Effect(kind="force", who="other", category="backpack"),
    "guard": Effect(kind="guard", who="any"),
    "forecast": Effect(kind="forecast"),
    "trade": Effect(kind="trade", who="other"),
    # Дают вещь сверх своих карт
    "loot_bag": Effect(kind="give", who="self", category="backpack"),
    "loot_big": Effect(kind="give", who="self", category="large"),
    "loot_food": Effect(kind="give", who="self", category="backpack", tag="food"),
    "loot_medicine": Effect(kind="give", who="self", category="backpack", tag="medicine"),
    "loot_tech": Effect(kind="give", who="self", category="backpack", tag="tech"),
    "gift_bag": Effect(kind="give", who="other", category="backpack"),
    "pickpocket": Effect(kind="steal", who="other", category="backpack"),
    # Меняют характеристики
    "swap_trait": Effect(kind="swap", who="other", category="trait"),
    "swap_large": Effect(kind="swap", who="other", category="large"),
    "swap_backpack": Effect(kind="swap", who="other", category="backpack"),
    "swap_two": Effect(kind="swap_two", who="other"),
    "rotate_bag": Effect(kind="rotate", category="backpack"),
    "new_trait": Effect(kind="replace", who="other", category="trait"),
    "master": Effect(kind="master", who="any"),
    "scare": Effect(kind="scare", who="other"),
    "expose": Effect(kind="force", who="other", category="extra"),
    # Голосование и бункер
    "vote_double": Effect(kind="double", who="self"),
    "shield_self": Effect(kind="shield", who="self"),
    "shield_other": Effect(kind="shield", who="other"),
    "silence": Effect(kind="silence", who="other"),
    "secret": Effect(kind="secret"),
    "mark": Effect(kind="mark", who="other"),
    "ban": Effect(kind="ban", who="other"),
    "pact": Effect(kind="pact", who="other"),
    "friend": Effect(kind="friend", who="other"),
    "steal_vote": Effect(kind="steal_vote", who="other"),
    "isolate": Effect(kind="isolate", who="other"),
    "tiebreak": Effect(kind="tiebreak"),
    "truce": Effect(kind="truce"),
    "room_add": Effect(kind="room_add"),
    "room_swap": Effect(kind="room_swap"),
    "feature": Effect(kind="feature"),
    "months": Effect(kind="months", amount=-2),
    # Карты и биология
    "strip": Effect(kind="strip", who="other", category="backpack"),
    "inherit": Effect(kind="inherit", who="exiled", category="large"),
    "donate": Effect(kind="donate", who="other", category="backpack"),
    "renew": Effect(kind="renew", who="self"),
    "quiet": Effect(kind="quiet", who="any"),
    "younger": Effect(kind="age", who="any", amount=-15),
    "sex_change": Effect(kind="sex", who="other"),
    "fertile": Effect(kind="fertility", who="any", amount=1),
    "second_hobby": Effect(kind="give", who="any", category="hobby"),
    "shuffle_trait": Effect(kind="shuffle", category="trait"),
    "shuffle_health": Effect(kind="shuffle", category="health"),
    "all_health": Effect(kind="reveal_all", category="health"),
    "all_phobia": Effect(kind="reveal_all", category="phobia"),
}


class Card(Strict):
    id: str = Field(pattern=r"^[a-z]+(_[a-z0-9]+)+$")
    category: str
    tone: Literal["family", "dark", "adult"]
    chaos: Literal[0, 1, 2]
    tags: list[str]
    name: Text
    help: Text | None = None
    requires: Requires = Requires()
    # Две карты с общим ключом не достаются одному персонажу
    exclusive: list[str] = []
    levels: list[Literal["light", "medium", "severe", "remission"]] = []
    system: str | None = None
    curable: bool = False
    heals: str | None = None
    ability: str | None = None
    # Спецкарты и события
    effect: Effect | None = None
    rare: bool = False
    # Пустышка вместо отнятой вещи: не раздаётся
    blank: bool = False
    # Только у примет: к картам каких категорий подходит
    applies: list[str] = []
    mood: Literal["good", "bad"] | None = None
    # Только у катаклизмов
    story: Text | None = None
    threats: list[Text] = []
    survivors: list[int] = []
    destruction: list[int] = []
    months: list[int] = []

    @model_validator(mode="after")
    def check(self):
        if unknown := set(self.tags) - TAGS:
            raise ValueError(f"неизвестные теги: {sorted(unknown)}")
        if unknown := {self.system, self.heals} - SYSTEMS - {None}:
            raise ValueError(f"неизвестная система организма: {unknown}")
        if self.category in WITH_HELP and self.help is None:
            raise ValueError("нет пояснения help")
        if self.curable and not self.system:
            raise ValueError("излечимой болезни нужна система организма")
        if self.levels and self.category != "health":
            raise ValueError("степень бывает только у здоровья")
        if self.ability and self.ability not in ABILITIES:
            raise ValueError(f"неизвестная способность: {self.ability}")
        if self.category in ACTION_FILES.values() and self.effect is None:
            raise ValueError("нужен effect")
        if self.category == "quirk" and not self.applies:
            raise ValueError("примете нужен applies")
        if self.category == "event" and not (self.story and self.mood):
            raise ValueError("событию нужны story и mood")
        if self.category == "cataclysm":
            if not self.story or len(self.threats) < 3:
                raise ValueError("катаклизму нужны story и минимум 3 угрозы")
            for pair in (self.survivors, self.destruction, self.months):
                if len(pair) != 2 or pair[0] > pair[1]:
                    raise ValueError("диапазон записывается как [от, до]")
        return self

    @property
    def power(self) -> Effect | None:
        """Способность профессии, если она есть."""
        if self.heals:
            return Effect(kind="heal", who="other", system=self.heals)
        return ABILITIES.get(self.ability) if self.ability else None


# Что можно подставить в тексты эпилога
TALE_WORDS = {"who", "other", "card", "threat", "months", "years", "n", "m"}


class Tale(Strict):
    """Заготовка фразы эпилога. Имена и вещи подставляет rules/epilogue.py."""

    kind: Literal[
        "beat", "cure", "birth", "baby", "secret", "feature", "threat", "open", "verdict", "compare",
        "award", "prize",
    ]
    # У beat это тег карты, у остальных условие или код награды
    key: str = ""
    # Для карт каких категорий подходит beat
    source: list[str] = []
    side: Literal["in", "out"] | None = None
    tone: Literal["family", "dark", "adult"] = "family"
    title: Text | None = None
    text: Text

    @model_validator(mode="after")
    def check(self):
        words = [set(re.findall(r"\{(\w*)\}", t)) for t in (self.text.ru, self.text.uk)]
        if words[0] != words[1] or words[0] - TALE_WORDS:
            raise ValueError(f"подстановки не совпадают или неизвестны: {self.text.ru}")
        if self.kind == "beat" and (self.key not in TAGS or not self.source or set(self.source) - set(CATEGORIES)):
            raise ValueError(f"фразе нужны тег и категории карт: {self.text.ru}")
        if self.kind in ("award", "prize") and not self.title:
            raise ValueError(f"награде нужно название: {self.key}")
        return self


class Content:
    def __init__(self, cards: list[Card], tales: list[Tale] = ()):
        self.tales = list(tales)
        self.cards: dict[str, Card] = {}
        for card in cards:
            if card.id in self.cards:
                raise ContentError(f"{card.id}: повтор id")
            self.cards[card.id] = card

    @cached_property
    def by_category(self) -> dict[str, list[Card]]:
        # Сортировка: порядок строк в файле не должен менять раздачу
        result: dict[str, list[Card]] = {}
        for card in sorted(self.cards.values(), key=lambda c: c.id):
            result.setdefault(card.category, []).append(card)
        return result


def load_content(directory: Path = CONTENT_DIR) -> Content:
    cards: list[Card] = []
    for name, category in {**CHARACTER_FILES, **WORLD_FILES, **ACTION_FILES}.items():
        path = directory / f"{name}.json"
        for raw in json.loads(path.read_text("utf-8")):
            try:
                cards.append(Card.model_validate({**raw, "category": category}))
            except ValidationError as exc:
                reasons = "; ".join(e["msg"] for e in exc.errors())
                raise ContentError(f"{path.name}, {raw.get('id')}: {reasons}") from None
    try:
        tales = [Tale.model_validate(raw) for raw in json.loads((directory / "epilogue.json").read_text("utf-8"))]
    except ValidationError as exc:
        raise ContentError(f"epilogue.json: {'; '.join(e['msg'] for e in exc.errors())}") from None
    return Content(cards, tales)
