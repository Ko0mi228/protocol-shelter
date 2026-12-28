"""Хранение снимков комнат в MariaDB."""

from __future__ import annotations

import pymysql

from .db import Database


class StoreUnavailable(Exception):
    pass


class RoomStore:
    def __init__(self, db: Database):
        self._db = db

    async def _run(self, sql: str, args: tuple = ()) -> tuple[int, tuple | None]:
        if self._db.pool is None:
            raise StoreUnavailable
        try:
            async with self._db.pool.acquire() as conn, conn.cursor() as cur:
                count = await cur.execute(sql, args)
                return count, (await cur.fetchone() if cur.description else None)
        except pymysql.err.IntegrityError:
            raise
        except (pymysql.err.MySQLError, OSError, RuntimeError) as exc:
            raise StoreUnavailable from exc

    async def insert(self, code: str, state: str) -> bool:
        """False, если код уже занят."""
        try:
            await self._run(
                "INSERT INTO rooms (code, state, updated_at) VALUES (%s, %s, UTC_TIMESTAMP())",
                (code, state),
            )
            return True
        except pymysql.err.IntegrityError:
            return False

    async def load(self, code: str) -> str | None:
        _, row = await self._run("SELECT state FROM rooms WHERE code = %s", (code,))
        return row[0] if row else None

    async def save(self, code: str, state: str, idle_seconds: int) -> None:
        await self._run(
            "INSERT INTO rooms (code, state, updated_at)"
            " VALUES (%s, %s, UTC_TIMESTAMP() - INTERVAL %s SECOND)"
            " ON DUPLICATE KEY UPDATE state = VALUES(state), updated_at = VALUES(updated_at)",
            (code, state, idle_seconds),
        )

    async def delete(self, code: str) -> None:
        await self._run("DELETE FROM rooms WHERE code = %s", (code,))

    async def delete_idle(self, seconds: int) -> int:
        count, _ = await self._run(
            "DELETE FROM rooms WHERE updated_at < UTC_TIMESTAMP() - INTERVAL %s SECOND", (seconds,)
        )
        return count
