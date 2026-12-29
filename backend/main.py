"""Точка входа. На Pterodactyl: PY_FILE=backend/main.py"""

from __future__ import annotations

import logging
import sys

import uvicorn

from app.config import ConfigError, load_settings
from app.content import ContentError
from app.server import create_app


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        settings = load_settings()
    except ConfigError as exc:
        print("\nСервер не запущен, проверь настройки (.env):", file=sys.stderr)
        for problem in exc.problems:
            print(f"  - {problem}", file=sys.stderr)
        return 1

    try:
        app = create_app(settings)
    except (ContentError, OSError, ValueError) as exc:
        print(f"\nСервер не запущен, ошибка в картах: {exc}", file=sys.stderr)
        return 1

    mode = "HTTPS (свой сертификат)" if settings.ssl_certfile else "HTTP (HTTPS даёт прокси)"
    print(f"Режим: {mode}. Разрешённые адреса: {', '.join(sorted(settings.allowed_origins))}", flush=True)
    # Состояние партий живёт в памяти, поэтому процесс всегда один.
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=settings.server_port,
        ssl_certfile=settings.ssl_certfile,
        ssl_keyfile=settings.ssl_keyfile,
        workers=1,
        ws_ping_interval=20,
        ws_ping_timeout=30,
        ws_max_size=64 * 1024,
        proxy_headers=False,
        server_header=False,
        access_log=False,
        log_config=None,
        timeout_graceful_shutdown=5,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
