"""Состояние комнаты. Целиком сохраняется в базу; наружу уходит только через view.py."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Pack = Literal["classic", "zombie", "space", "fantasy", "dino"]
Humor = Literal["family", "dark", "adult", "all"]
Chaos = Literal["realism", "balance", "trash"]
PACKS: tuple[Pack, ...] = ("classic", "zombie", "space", "fantasy", "dino")


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    packs: list[Pack] = Field(default=["classic"], min_length=1, max_length=len(PACKS))
    humor: Humor = "family"
    chaos: Chaos = "balance"
    # None = авто: половина игроков с округлением вниз
    capacity: int | None = Field(default=None, ge=1, le=11)
    # 0 = без таймера
    speech_seconds: int = Field(default=60, ge=0, le=300)
    discussion_seconds: int = Field(default=300, ge=0, le=1800)
    events: bool = True

    @field_validator("packs")
    @classmethod
    def canonical_packs(cls, value: list[Pack]) -> list[Pack]:
        # Порядок выбора не должен менять раздачу
        return [pack for pack in PACKS if pack in value]


class Player(BaseModel):
    id: str
    name: str
    token_hash: str = Field(repr=False)


class CardState(BaseModel):
    """Карта на руках. У биологии нет id: только пол и возраст."""

    id: str | None = None
    value: dict[str, int | str] = {}
    open: bool = False


class Character(BaseModel):
    cards: dict[str, CardState]


class World(BaseModel):
    cataclysm: str
    survivors: int
    destruction: int
    months: int
    area: int
    food_months: int
    water_months: int
    rooms: list[str]
    broken_rooms: list[str]
    features: list[str]
    # Тайна бункера закрыта для всех, пока её не вскроет событие или финал
    secret: str
    secret_open: bool = False


class Timer(BaseModel):
    total: int
    # Время окончания (unix) либо остаток, если таймер на паузе
    ends_at: float | None = None
    left: float = 0

    def remaining(self, now: float) -> float:
        return max(0.0, self.ends_at - now) if self.ends_at is not None else self.left


class Vote(BaseModel):
    """Идущее голосование. Чужие голоса до конца не показываются никому."""

    kind: Literal["poll", "exile"]
    candidates: list[str] = []
    runoff: bool = False
    # Кто -> за кого (id игрока) либо "yes" / "no" в опросе первого раунда
    ballots: dict[str, str] = {}


class VoteResult(BaseModel):
    round: int
    kind: Literal["poll", "exile"]
    ballots: dict[str, str]
    # Голоса до переголосования, если оно было
    first_ballots: dict[str, str] | None = None
    accepted: bool | None = None
    exiled: str | None = None
    by_lot: bool = False


class Reveal(BaseModel):
    player: str
    category: str


class Checkpoint(BaseModel):
    label: Literal["reveal", "turn", "stage", "vote", "kick"]
    player: str | None = None
    snapshot: str = Field(repr=False)


Stage = Literal["reveal", "discussion", "vote", "result"]


class Game(BaseModel):
    number: int
    # Год по Киеву на момент старта. Смена года во время партии ничего не меняет
    year: int
    reroll: int = 0
    characters: dict[str, Character]
    world: World
    capacity: int = 0

    round: int = 0
    stage: Stage | None = None
    # Растёт при каждой смене этапа: защищает от двойных нажатий ведущего
    step: int = 0
    # Случайный круг, в котором игроки «сидят» за столом всю партию
    order: list[str] = []
    # Кто начинал этот круг. Следующий круг начнёт сосед
    opener: str | None = None
    # Очередь тех, кто ещё не ходил. Первый в списке сейчас говорит
    turns: list[str] = []
    opened_this_turn: int = 0
    last_reveal: Reveal | None = None
    vote: Vote | None = None
    votes_left: int = 0
    first_round_skipped: bool = False
    results: list[VoteResult] = []
    timer: Timer | None = None
    exiled: list[str] = []
    # Убранные ведущим: выбыли, но без голосования
    removed: list[str] = []
    history: list[Checkpoint] = []

    def alive(self) -> list[str]:
        out = {*self.exiled, *self.removed}
        return [p for p in self.characters if p not in out]

    def to_remove(self) -> int:
        return len(self.alive()) - self.capacity


class Room(BaseModel):
    code: str
    phase: Literal["lobby", "intro", "round", "final"] = "lobby"
    host_id: str
    players: list[Player]
    settings: Settings = Settings()
    games_started: int = 0
    game: Game | None = None

    def player(self, player_id: str | None) -> Player | None:
        return next((p for p in self.players if p.id == player_id), None)

    def capacity(self) -> int:
        if self.game and self.game.capacity:
            return self.game.capacity
        return self.settings.capacity or max(1, len(self.players) // 2)
