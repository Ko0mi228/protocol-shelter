import asyncio

import pytest

from app.config import load_settings
from app.db import Database, MigrationError, migrate, split_statements


async def tables(pool):
    async with pool.acquire() as conn, conn.cursor() as cur:
        await cur.execute("SHOW TABLES")
        return {row[0] for row in await cur.fetchall()}


async def test_migrations_apply_once(pool):
    assert "0001_init.sql" in await migrate(pool)
    assert {"rooms", "schema_migrations"} <= await tables(pool)
    assert await migrate(pool) == []


async def test_parallel_start_is_safe(pool):
    results = await asyncio.gather(migrate(pool), migrate(pool))
    assert sorted(map(len, results))[0] == 0


async def test_failed_migration_is_not_recorded(pool, tmp_path):
    (tmp_path / "0001_bad.sql").write_text("CREATE TABLE a (id INT);\nНЕ SQL;\n")
    with pytest.raises(MigrationError, match="0001_bad.sql"):
        await migrate(pool, tmp_path)
    async with pool.acquire() as conn, conn.cursor() as cur:
        await cur.execute("SELECT COUNT(*) FROM schema_migrations")
        assert (await cur.fetchone())[0] == 0


def test_split_statements():
    assert split_statements("-- c;\nA 'x;y';\n\nB\n;\n") == ["A 'x;y'", "B"]


@pytest.mark.parametrize(
    "change, code",
    [({"DB_PASSWORD": "wrong"}, "access_denied"), ({"DB_PORT": "1"}, "unreachable")],
)
async def test_bad_connection_has_clear_status(env, change, code):
    db = Database(load_settings({**env, **change}))
    db.start()
    try:
        for _ in range(100):
            if db.status != "connecting":
                break
            await asyncio.sleep(0.05)
        assert await db.check() == code
    finally:
        await db.stop()


async def test_recovers_when_database_appears(env, pool):
    """База недоступна при старте, потом появляется: перезапуск не нужен."""

    async def proxy(reader, writer):
        up_r, up_w = await asyncio.open_connection(env["DB_HOST"], int(env["DB_PORT"]))

        async def pipe(src, dst):
            try:
                while data := await src.read(65536):
                    dst.write(data)
                    await dst.drain()
            finally:
                dst.close()

        await asyncio.gather(pipe(reader, up_w), pipe(up_r, writer), return_exceptions=True)

    probe = await asyncio.start_server(proxy, "127.0.0.1", 0)
    port = probe.sockets[0].getsockname()[1]
    probe.close()
    await probe.wait_closed()

    db = Database(load_settings({**env, "DB_HOST": "127.0.0.1", "DB_PORT": str(port)}), retry_max=0.2)
    db.start()
    server = None
    try:
        while db.status == "connecting":
            await asyncio.sleep(0.02)
        assert db.status == "unreachable"
        server = await asyncio.start_server(proxy, "127.0.0.1", port)
        async with asyncio.timeout(10):
            while db.status != "ok":
                await asyncio.sleep(0.05)
        assert await db.check() == "ok"
    finally:
        await db.stop()
        if server:
            server.close()
