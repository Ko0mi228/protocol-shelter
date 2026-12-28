"""Состояние комнаты. Целиком сохраняется в базу; наружу уходит только через view.py."""

from __future__ import annotations

import secrets

from typing import Literal

from pydantic import model_validator, BaseModel, ConfigDict, Field

Humor = Literal["family", "dark", "adult", "all"]
Chaos = Literal["realism", "balance", "trash"]


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    humor: Humor = "family"
    chaos: Chaos = "balance"
    # None = авто: половина игроков с округлением вниз
    capacity: int | None = Field(default=None, ge=1, le=11)
    # 0 = без таймера
    speech_seconds: int = Field(default=60, ge=0, le=300)
    discussion_seconds: int = Field(default=300, ge=0, le=1800)
    events: bool = True

    @model_validator(mode="before")
    @classmethod
    def _no_packs(cls, data):
        """Паки карт убраны, но остались в сохранённых комнатах и открытых вкладках."""
        return {k: v for k, v in data.items() if k != "packs"} if isinstance(data, dict) else data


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
    # Действовавшие спецкарты: двойные голоса, снятые голоса, лишённые голоса, защищённые
    extra: dict[str, int] = {}
    minus: dict[str, int] = {}
    muted: list[str] = []
    shields: list[str] = []
    marks: dict[str, int] = {}
    bans: list[tuple[str, str]] = []
    judge: str | None = None
    friends: dict[str, str] = {}
    # Ничью решил голос этого игрока
    by_judge: str | None = None
    # Юрист отменил этот результат
    cancelled: bool = False


class LogEntry(BaseModel):
    """Запись хроники. Видна всем, поэтому закрытые карты в неё не пишутся."""

    round: int
    stage: str | None = None
    source: Literal["special", "ability", "event", "outside"]
    card: str
    outcome: str
    player: str | None = None
    target: str | None = None
    category: str | None = None
    room: str | None = None
    resource: str | None = None
    amount: int = 0
    # Второй игрок, если меняли местами двух других
    second: str | None = None
    # Полученные вещи. Добыча открыта всем
    items: list[str] = []


class Note(BaseModel):
    """Что игрок узнал тайно. Видит только он сам."""

    round: int
    id: str | None
    player: str | None = None
    category: str | None = None
    value: dict[str, int | str] = {}


class Offer(BaseModel):
    sender: str
    target: str


class Line(BaseModel):
    """Готовая фраза на двух языках."""

    ru: str
    uk: str
    mood: Literal["good", "bad"] | None = None


class Chapter(BaseModel):
    months: int
    # Шанс дожить до этого срока, в процентах
    chance: int
    lines: list[Line]


class Fate(BaseModel):
    """Судьба тех, кто внутри, или тех, кто снаружи."""

    players: list[str]
    chapters: list[Chapter]
    verdict: Line
    # Чего хватало и чего нет: от 1 до 5
    needs: dict[str, int]


class Award(BaseModel):
    id: str
    player: str
    title: Line
    text: Line


class Epilogue(BaseModel):
    """Считается один раз, когда закрылись двери. Главы открывает ведущий."""

    shown: int = 0
    inside: Fate | None = None
    outside: Fate | None = None
    summary: list[Line] = []
    awards: list[Award] = []


class Reveal(BaseModel):
    player: str
    category: str


class Checkpoint(BaseModel):
    label: Literal["reveal", "turn", "stage", "vote", "kick", "power", "outside"]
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
    # Случайность партии. Не меняется при отмене, чтобы результат нельзя было перебросить
    entropy: str = Field(default_factory=lambda: secrets.token_hex(32), repr=False)
    specials: dict[str, list[str]] = {}
    # id использованных спецкарт и профессий
    spent: list[str] = []
    # Из них тайные (подсмотреть, прогноз): отмена их не возвращает
    spent_secretly: list[str] = []
    discarded: list[str] = []
    # Вещи сверх десяти карт, всегда вскрыты
    loot: dict[str, list[CardState]] = {}
    # Действуют до ближайшего изгнания
    shields: list[str] = []
    extra_votes: dict[str, int] = {}
    minus_votes: dict[str, int] = {}
    muted: list[str] = []
    # Голоса против, добавленные спецкартами
    marks: dict[str, int] = {}
    # (кто, за кого) голосовать не может
    bans: list[tuple[str, str]] = []
    # Чей голос решает ничью
    judge: str | None = None
    # Кто за кого поручился: изгонят друга, поручитель пропустит следующее голосование
    friends: dict[str, str] = {}
    # Раунд, в котором решено никого не изгонять
    truce: int = 0
    # Кто в этом раунде не обязан вскрывать карты
    excused: list[str] = []
    offer: Offer | None = None
    offer_refused_in: int = 0
    notes: dict[str, list[Note]] = {}
    log: list[LogEntry] = []
    seen_events: list[str] = []
    # Закреплено прогнозом радиста или событием снаружи, чтобы прогноз сбылся
    next_event: str | None = None
    outside_used: list[str] = []
    epilogue: Epilogue | None = None
    history: list[Checkpoint] = []

    @model_validator(mode="after")
    def _old_save(self):
        """Партии, сохранённые до появления случайной очереди."""
        self.order = self.order or list(self.characters)
        return self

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
    # Карты трёх прошлых партий: в новой они выпадают, только если других нет
    recent: list[list[str]] = []
    games_started: int = 0
    game: Game | None = None

    def player(self, player_id: str | None) -> Player | None:
        return next((p for p in self.players if p.id == player_id), None)

    def capacity(self) -> int:
        if self.game and self.game.capacity:
            return self.game.capacity
        return self.settings.capacity or max(1, len(self.players) // 2)
