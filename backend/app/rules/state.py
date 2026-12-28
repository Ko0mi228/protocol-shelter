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


class Room(BaseModel):
    code: str
    phase: Literal["lobby"] = "lobby"
    host_id: str
    players: list[Player]
    settings: Settings = Settings()

    def player(self, player_id: str | None) -> Player | None:
        return next((p for p in self.players if p.id == player_id), None)

    def capacity(self) -> int:
        return self.settings.capacity or max(1, len(self.players) // 2)
