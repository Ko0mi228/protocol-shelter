# Протокол: Убежище

Дискуссионная игра на выживание для 4–12 человек. Мест в бункере меньше, чем желающих: вскрывайте карты, спорьте в голосовом чате и решайте, кто останется за дверью. Интерфейс и карты на русском и украинском.

- Правила и решения: [docs/SPEC.md](docs/SPEC.md)
- Как запустить: [DEPLOY.md](DEPLOY.md)

| Папка | Что внутри |
|---|---|
| `backend/` | сервер: Python, FastAPI, WebSocket, MariaDB |
| `backend/content/` | карты и тексты эпилога |
| `frontend/` | сайт: Next.js, TypeScript |

Проверки: `python -m pytest -q` и `python scripts/check_content.py` в `backend/`, `npm run typecheck` и `npm test` во `frontend/`.
