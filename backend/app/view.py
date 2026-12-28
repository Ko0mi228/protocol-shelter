"""Единственное место, где состояние превращается в сообщение для игрока.

Поля перечисляются явно. Не отдавай сюда model_dump() целиком: так утекают
токены и чужие закрытые карты.
"""

from __future__ import annotations

from .rules.state import Room


def view_for(room: Room, viewer_id: str, online: set[str], host_claimable: bool) -> dict:
    return {
        "code": room.code,
        "phase": room.phase,
        "you": viewer_id,
        "hostId": room.host_id,
        "hostClaimable": host_claimable and viewer_id != room.host_id,
        "players": [
            {"id": p.id, "name": p.name, "online": p.id in online} for p in room.players
        ],
        "settings": {
            "packs": room.settings.packs,
            "humor": room.settings.humor,
            "chaos": room.settings.chaos,
            "capacity": room.settings.capacity,
            "speech_seconds": room.settings.speech_seconds,
            "discussion_seconds": room.settings.discussion_seconds,
            "events": room.settings.events,
        },
        "capacity": room.capacity(),
    }
