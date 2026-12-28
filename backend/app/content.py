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
WORLD_FILES = {"cataclysms": "cataclysm", "rooms": "room", "features": "feature", "secrets": "secret"}
# Порядок карт у игрока. Биология не карта из файла, а пол и возраст.
CATEGORIES = ("profession", "biology", "body", "health", "trait", "hobby", "phobia", "large", "backpack", "extra")
WITH_HELP = {"profession", "health", "trait", "hobby", "phobia", "large", "backpack"}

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


class Card(Strict):
    id: str = Field(pattern=r"^[a-z]+(_[a-z0-9]+)+$")
    category: str
    pack: Literal["common", "classic", "zombie", "space", "fantasy", "dino"]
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
    ability: Literal["revive"] | None = None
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
        if self.category == "cataclysm":
            if not self.story or len(self.threats) < 3:
                raise ValueError("катаклизму нужны story и минимум 3 угрозы")
            for pair in (self.survivors, self.destruction, self.months):
                if len(pair) != 2 or pair[0] > pair[1]:
                    raise ValueError("диапазон записывается как [от, до]")
        return self


class Content:
    def __init__(self, cards: list[Card]):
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
    for name, category in {**CHARACTER_FILES, **WORLD_FILES}.items():
        path = directory / f"{name}.json"
        for raw in json.loads(path.read_text("utf-8")):
            try:
                cards.append(Card.model_validate({**raw, "category": category}))
            except ValidationError as exc:
                reasons = "; ".join(e["msg"] for e in exc.errors())
                raise ContentError(f"{path.name}, {raw.get('id')}: {reasons}") from None
    return Content(cards)
