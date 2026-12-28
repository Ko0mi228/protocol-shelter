"""Настройки из окружения и .env. Все ошибки собираются и показываются сразу."""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import dotenv_values

BACKEND_DIR = Path(__file__).resolve().parent.parent
ENV_FILES = (BACKEND_DIR.parent / ".env", BACKEND_DIR / ".env")
MIN_SECRET_LENGTH = 32


class ConfigError(Exception):
    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__("; ".join(problems))


@dataclass(frozen=True)
class Settings:
    server_port: int
    db_host: str
    db_port: int
    db_name: str
    db_user: str
    # repr=False: пароль и секрет не должны попасть в логи
    db_password: str = field(repr=False)
    allowed_origins: frozenset[str]
    server_secret: str = field(repr=False)
    client_ip_header: str | None = None
    ssl_certfile: str | None = None
    ssl_keyfile: str | None = None


def normalize_origin(raw: str) -> str | None:
    """`https://Site.app/` -> `https://site.app`; None, если это не origin."""
    try:
        parts = urlsplit(raw.strip())
        port = parts.port
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return None
    if parts.path not in ("", "/") or parts.query or parts.fragment or parts.username:
        return None
    if "*" in parts.hostname:
        return None
    default = {"http": 80, "https": 443}[parts.scheme]
    suffix = f":{port}" if port and port != default else ""
    return f"{parts.scheme}://{parts.hostname}{suffix}"


def read_env() -> dict[str, str]:
    merged: dict[str, str] = {}
    for path in ENV_FILES:
        if path.is_file():
            merged.update({k: v for k, v in dotenv_values(path).items() if v})
    # Пустая переменная в панели не должна затирать значение из .env
    merged.update({k: v for k, v in os.environ.items() if v})
    return merged


def load_settings(env: dict[str, str] | None = None) -> Settings:
    env = read_env() if env is None else env
    problems: list[str] = []

    def text(name: str) -> str:
        value = env.get(name, "").strip()
        if not value:
            problems.append(f"{name}: не задано")
        return value

    def port(name: str, default: str | None = None) -> int:
        raw = env.get(name, "").strip() or default
        if raw is None:
            problems.append(f"{name}: не задано")
            return 0
        if not raw.isdigit() or not 1 <= int(raw) <= 65535:
            problems.append(f"{name}: нужен номер порта, получено {raw!r}")
            return 0
        return int(raw)

    server_port = port("SERVER_PORT")
    db_host, db_port = text("DB_HOST"), port("DB_PORT", "3306")
    db_name, db_user = text("DB_NAME"), text("DB_USER")
    db_password = env.get("DB_PASSWORD", "")
    if not db_password:
        problems.append("DB_PASSWORD: не задано")

    origins: set[str] = set()
    raw_origins = [o for o in text("ALLOWED_ORIGINS").split(",") if o.strip()]
    for raw in raw_origins:
        origin = normalize_origin(raw)
        if origin is None:
            problems.append(
                f"ALLOWED_ORIGINS: {raw.strip()!r} не подходит, "
                "нужен точный адрес вида https://site.vercel.app"
            )
        else:
            origins.add(origin)

    secret = env.get("SERVER_SECRET", "").strip()
    if len(secret) < MIN_SECRET_LENGTH:
        problems.append(
            f"SERVER_SECRET: нужно от {MIN_SECRET_LENGTH} символов. "
            f"Можно взять эту строку: {secrets.token_urlsafe(48)}"
        )

    cert = env.get("SSL_CERTFILE", "").strip() or None
    key = env.get("SSL_KEYFILE", "").strip() or None
    if bool(cert) != bool(key):
        problems.append("SSL_CERTFILE и SSL_KEYFILE задаются только вместе")
    for name, value in (("SSL_CERTFILE", cert), ("SSL_KEYFILE", key)):
        if value and not Path(value).is_file():
            problems.append(f"{name}: файл {value} не найден")

    if problems:
        raise ConfigError(problems)

    return Settings(
        server_port=server_port,
        db_host=db_host,
        db_port=db_port,
        db_name=db_name,
        db_user=db_user,
        db_password=db_password,
        allowed_origins=frozenset(origins),
        server_secret=secret,
        client_ip_header=env.get("CLIENT_IP_HEADER", "").strip() or None,
        ssl_certfile=cert,
        ssl_keyfile=key,
    )
