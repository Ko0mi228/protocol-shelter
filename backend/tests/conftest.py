import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import aiomysql
import httpx
import pytest

BACKEND = Path(__file__).resolve().parent.parent
ORIGIN = "https://game.example"


@pytest.fixture
def env() -> dict[str, str]:
    """Настройки для тестовой базы. Её таблицы удаляются, рабочую не указывать."""
    name = os.environ.get("TEST_DB_NAME", "shelter_test")
    assert name.endswith("_test"), "имя тестовой базы должно заканчиваться на _test"
    return {
        "SERVER_PORT": "3008",
        "DB_HOST": os.environ.get("TEST_DB_HOST", "127.0.0.1"),
        "DB_PORT": os.environ.get("TEST_DB_PORT", "3306"),
        "DB_NAME": name,
        "DB_USER": os.environ.get("TEST_DB_USER", "shelter"),
        "DB_PASSWORD": os.environ.get("TEST_DB_PASSWORD", "devpass"),
        "ALLOWED_ORIGINS": f"{ORIGIN}, http://localhost:3000/",
        "SERVER_SECRET": "test-secret-" + "x" * 40,
    }


@pytest.fixture
async def pool(env):
    """Пул к пустой базе."""
    pool = await aiomysql.create_pool(
        host=env["DB_HOST"], port=int(env["DB_PORT"]), db=env["DB_NAME"],
        user=env["DB_USER"], password=env["DB_PASSWORD"], autocommit=True, charset="utf8mb4",
    )
    async with pool.acquire() as conn, conn.cursor() as cur:
        await cur.execute("SHOW TABLES")
        for (table,) in await cur.fetchall():
            await cur.execute(f"DROP TABLE `{table}`")
    yield pool
    pool.close()
    await pool.wait_closed()


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def run_server(env, tmp_path):
    """Запускает настоящий `python backend/main.py` из корня, как это делает egg."""
    processes = []

    def start(scheme="http", verify=True, **overrides) -> str:
        port = free_port()
        full = {**os.environ, **env, "SERVER_PORT": str(port), **overrides}
        log = open(tmp_path / f"server-{port}.log", "w")
        process = subprocess.Popen(
            [sys.executable, str(BACKEND / "main.py")],
            cwd=BACKEND.parent, env=full, stdout=log, stderr=subprocess.STDOUT,
        )
        processes.append(process)
        url = f"{scheme}://localhost:{port}"
        for _ in range(100):
            try:
                body = httpx.get(f"{url}/health", verify=verify, trust_env=False).json()
                if body["database"] != "connecting":
                    return url
            except httpx.TransportError:
                assert process.poll() is None, Path(log.name).read_text()
            time.sleep(0.1)
        raise AssertionError(Path(log.name).read_text())

    def stop_all():
        while processes:
            process = processes.pop()
            process.terminate()
            process.wait(10)

    start.stop_all = stop_all
    yield start
    stop_all()
