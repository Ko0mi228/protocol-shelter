"""Проверки на настоящем процессе и настоящих сокетах."""

import json
import ssl
import subprocess
import sys

import httpx
import pytest
from websockets.asyncio.client import connect
from websockets.exceptions import InvalidStatus

from tests.conftest import BACKEND, ORIGIN


def get(url, **kwargs):
    return httpx.get(url, trust_env=False, **kwargs)


async def ping(url, origin=ORIGIN, **kwargs):
    async with connect(url.replace("http", "ws", 1) + "/ws/diag", origin=origin, proxy=None, **kwargs) as ws:
        hello = json.loads(await ws.recv())
        await ws.send("не json")
        bad = json.loads(await ws.recv())
        await ws.send(json.dumps({"type": "ping", "id": 7}))
        return hello, bad, json.loads(await ws.recv())


async def test_http_mode(run_server, pool):
    url = run_server()
    response = get(f"{url}/health", headers={"Origin": ORIGIN})
    assert response.status_code == 200
    assert response.json()["database"] == "ok"
    assert response.headers["access-control-allow-origin"] == ORIGIN

    foreign = get(f"{url}/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in foreign.headers

    hello, bad, pong = await ping(url)
    assert hello["type"] == "hello"
    assert bad == {"type": "error", "code": "bad_message"}
    assert pong["type"] == "pong" and pong["id"] == 7

    for origin in ("https://evil.example", None, "https://game.example.evil.example"):
        with pytest.raises(InvalidStatus) as err:
            await ping(url, origin=origin)
        assert err.value.response.status_code == 403


async def test_https_mode(run_server, pool, tmp_path):
    cert, key = tmp_path / "cert.pem", tmp_path / "key.pem"
    subprocess.run(
        ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
         "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost",
         "-keyout", key, "-out", cert],
        check=True, capture_output=True,
    )
    context = ssl.create_default_context(cafile=str(cert))
    url = run_server("https", verify=context, SSL_CERTFILE=str(cert), SSL_KEYFILE=str(key))
    assert get(f"{url}/health", verify=context).json()["ok"] is True
    _, _, pong = await ping(url, ssl=context)
    assert pong["type"] == "pong"


async def test_database_down_is_reported_without_details(run_server):
    url = run_server(DB_PASSWORD="wrong-password")
    response = get(f"{url}/health")
    assert response.status_code == 503
    assert response.json() == {"ok": False, "version": response.json()["version"], "database": "access_denied"}
    assert "shelter" not in response.text


def test_missing_settings_stop_the_server(env):
    broken = {**env, "SERVER_SECRET": "", "DB_HOST": ""}
    result = subprocess.run(
        [sys.executable, str(BACKEND / "main.py")], env=broken, capture_output=True, text=True, timeout=20
    )
    assert result.returncode == 1
    assert "SERVER_SECRET" in result.stderr and "DB_HOST" in result.stderr
    assert "Traceback" not in result.stderr
