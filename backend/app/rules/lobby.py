"""Правила лобби: вход, настройки, ведущий."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import unicodedata

from pydantic import ValidationError

from .errors import GameError
from .schedule import MAX_PLAYERS
from .state import Player, Room, Settings

MAX_NAME = 20


def clean_name(raw: object) -> str:
    if not isinstance(raw, str) or len(raw) > 200:
        raise GameError("bad_name")
    # Управляющие и невидимые символы (Cc, Cf) ломают вёрстку и маскируют чужие имена
    visible = "".join(" " if c.isspace() else c for c in unicodedata.normalize("NFC", raw)
                      if c.isspace() or unicodedata.category(c) not in ("Cc", "Cf", "Co", "Cs", "Cn"))
    name = " ".join(visible.split())
    if not 1 <= len(name) <= MAX_NAME or not any(c.isalnum() for c in name):
        raise GameError("bad_name")
    return name


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8", "replace")).hexdigest()


def new_player(name: str, taken_ids: set[str]) -> tuple[Player, str]:
    token = secrets.token_urlsafe(32)
    while (player_id := secrets.token_hex(4)) in taken_ids:
        pass
    return Player(id=player_id, name=name, token_hash=hash_token(token)), token


def create_room(code: str, raw_name: object) -> tuple[Room, Player, str]:
    host, token = new_player(clean_name(raw_name), set())
    return Room(code=code, host_id=host.id, players=[host]), host, token


def join(room: Room, raw_name: object) -> tuple[Player, str]:
    name = clean_name(raw_name)
    if room.phase != "lobby":
        raise GameError("already_started")
    if len(room.players) >= MAX_PLAYERS:
        raise GameError("room_full")
    if any(p.name.casefold() == name.casefold() for p in room.players):
        raise GameError("name_taken")
    player, token = new_player(name, {p.id for p in room.players})
    room.players.append(player)
    return player, token


def find_by_token(room: Room, token: object) -> Player | None:
    if not isinstance(token, str) or not token:
        return None
    digest = hash_token(token)
    return next((p for p in room.players if hmac.compare_digest(p.token_hash, digest)), None)


def require_host(room: Room, actor_id: str) -> None:
    if room.host_id != actor_id:
        raise GameError("host_only")


def other_player(room: Room, actor_id: str, target_id: object) -> Player:
    target = room.player(target_id) if isinstance(target_id, str) else None
    if target is None:
        raise GameError("no_such_player")
    if target.id == actor_id:
        raise GameError("not_yourself")
    return target


def set_settings(room: Room, actor_id: str, raw: object) -> None:
    require_host(room, actor_id)
    if room.phase != "lobby":
        raise GameError("already_started")
    try:
        room.settings = Settings.model_validate(raw)
    except ValidationError:
        raise GameError("bad_settings") from None


def kick(room: Room, actor_id: str, target_id: object) -> None:
    require_host(room, actor_id)
    if room.phase != "lobby":
        raise GameError("already_started")
    room.players.remove(other_player(room, actor_id, target_id))


def transfer_host(room: Room, actor_id: str, target_id: object) -> None:
    require_host(room, actor_id)
    target = other_player(room, actor_id, target_id)
    if room.game and target.id in room.game.removed:
        raise GameError("no_such_player")
    room.host_id = target.id


def claim_host(room: Room, actor_id: str, *, host_gone: bool) -> None:
    """Если ведущий пропал, его роль может забрать любой игрок."""
    if room.host_id == actor_id:
        raise GameError("already_host")
    if not host_gone:
        raise GameError("host_present")
    room.host_id = actor_id


def leave(room: Room, actor_id: str, online: set[str]) -> None:
    """Выход из лобби. Роль ведущего уходит тому, кто сейчас в сети."""
    if room.phase != "lobby":
        raise GameError("already_started")
    room.players = [p for p in room.players if p.id != actor_id]
    if room.players and room.host_id == actor_id:
        heir = next((p for p in room.players if p.id in online), room.players[0])
        room.host_id = heir.id
