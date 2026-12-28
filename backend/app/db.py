"""Подключение к MariaDB и миграции."""

from __future__ import annotations

import asyncio
import logging
import re
from pathlib import Path

import aiomysql

from .config import Settings

log = logging.getLogger("shelter.db")
MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"
MIGRATION_LOCK = "protocol_shelter_migrations"

# Понятные причины вместо текста драйвера: в нём бывают хост и имя пользователя.
ERROR_CODES = {
    1044: "access_denied",
    1045: "access_denied",
    1049: "unknown_database",
    1130: "host_not_allowed",
    2003: "unreachable",
    2005: "unreachable",
    2013: "connection_lost",
}


class MigrationError(Exception):
    pass


def error_code(exc: BaseException) -> str:
    if isinstance(exc, MigrationError):
        return "migration_failed"
    if isinstance(exc, (asyncio.TimeoutError, TimeoutError, OSError)):
        return "unreachable"
    if exc.args and isinstance(exc.args[0], int):
        return ERROR_CODES.get(exc.args[0], "database_error")
    return "database_error"


def split_statements(sql: str) -> list[str]:
    """Делит файл миграции по `;` в конце строки. Комментарии `--` убираются."""
    lines = [line for line in sql.splitlines() if not line.lstrip().startswith("--")]
    parts = re.split(r";\s*(?:\n|$)", "\n".join(lines))
    return [part.strip() for part in parts if part.strip()]


async def migrate(pool: aiomysql.Pool, directory: Path = MIGRATIONS_DIR) -> list[str]:
    """Применяет новые файлы NNNN_*.sql по порядку, возвращает их имена."""
    applied_now: list[str] = []
    async with pool.acquire() as conn, conn.cursor() as cur:
        # Имя блокировки общее на весь сервер MariaDB, поэтому добавляем базу.
        await cur.execute("SELECT GET_LOCK(CONCAT(%s, ':', DATABASE()), 30)", (MIGRATION_LOCK,))
        if (await cur.fetchone())[0] != 1:
            raise MigrationError("другой процесс держит блокировку миграций")
        try:
            await cur.execute("SHOW TABLES LIKE 'schema_migrations'")
            if not await cur.fetchone():
                await cur.execute(
                    "CREATE TABLE schema_migrations ("
                    " name VARCHAR(190) NOT NULL PRIMARY KEY,"
                    " applied_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP"
                    ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"
                )
            await cur.execute("SELECT name FROM schema_migrations")
            done = {row[0] for row in await cur.fetchall()}
            for path in sorted(directory.glob("[0-9]*.sql")):
                if path.name in done:
                    continue
                for statement in split_statements(path.read_text("utf-8")):
                    try:
                        await cur.execute(statement)
                    except Exception as exc:
                        raise MigrationError(f"{path.name}: {exc}") from exc
                await cur.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (path.name,))
                applied_now.append(path.name)
                log.info("миграция применена: %s", path.name)
        finally:
            await cur.execute(
                "SELECT RELEASE_LOCK(CONCAT(%s, ':', DATABASE()))", (MIGRATION_LOCK,)
            )
    return applied_now


class Database:
    """Пул соединений. Если база недоступна, сервер работает и пробует снова."""

    def __init__(self, settings: Settings, retry_max: float = 30.0):
        self._settings = settings
        self._retry_max = retry_max
        self._task: asyncio.Task | None = None
        self.pool: aiomysql.Pool | None = None
        self.status = "connecting"

    def start(self) -> None:
        self._task = asyncio.create_task(self._connect_forever())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
        await self._close_pool()

    async def _close_pool(self) -> None:
        pool, self.pool = self.pool, None
        if pool:
            pool.close()
            await pool.wait_closed()

    async def _connect_forever(self) -> None:
        delay = 1.0
        while True:
            pool = None
            try:
                s = self._settings
                pool = await aiomysql.create_pool(
                    host=s.db_host,
                    port=s.db_port,
                    db=s.db_name,
                    user=s.db_user,
                    password=s.db_password,
                    charset="utf8mb4",
                    autocommit=True,
                    minsize=1,
                    maxsize=10,
                    pool_recycle=600,
                    connect_timeout=5,
                    init_command="SET time_zone = '+00:00'",
                )
                await migrate(pool)
                self.pool, self.status = pool, "ok"
                log.info("база подключена")
                return
            except asyncio.CancelledError:
                if pool:
                    pool.terminate()
                raise
            except Exception as exc:
                if pool:
                    pool.terminate()
                self.status = error_code(exc)
                log.error("база недоступна (%s): %s. Повтор через %.0f с", self.status, exc, delay)
                await asyncio.sleep(delay)
                delay = min(delay * 2, self._retry_max)

    async def check(self) -> str:
        """Настоящий запрос к базе: `ok` или код причины."""
        if self.pool is None:
            return self.status
        try:
            async with asyncio.timeout(3):
                async with self.pool.acquire() as conn, conn.cursor() as cur:
                    await cur.execute("SELECT 1")
                    await cur.fetchone()
            return "ok"
        except Exception as exc:
            log.warning("проверка базы не прошла: %s", exc)
            return error_code(exc)
