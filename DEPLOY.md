# Запуск

Черновик. Полная версия появится на этапе 8.

## 1. База (Pterodactyl → Databases)
Создай базу. Понадобятся Endpoint (это `DB_HOST:DB_PORT`), имя базы, Username и Password.

## 2. Контейнер (Python egg)
| Поле | Значение |
|---|---|
| Docker Image | Python 3.12 |
| Git Repo Address | адрес репозитория |
| Git Username / Access Token | для закрытого репозитория: токен GitHub только на чтение этого репозитория (Contents: Read-only) |
| Auto Update | 1 |
| App py file | `backend/main.py` |
| Requirements file | `backend/requirements.txt` |

После установки создай в File Manager файл `/home/container/.env` по образцу `.env.example`. За cloudflared укажи `CLIENT_IP_HEADER=CF-Connecting-IP`, строки `SSL_*` оставь пустыми.

Запусти контейнер. Если чего-то не хватает, в консоли будет список. При пустом `SERVER_SECRET` сервер предложит готовую строку.

## 3. Попросить владельца сервера
- В cloudflared направить публичный домен на `http://<адрес контейнера>:<порт контейнера>`. WebSocket включать отдельно не нужно.
- Закрыть прямой доступ к порту снаружи: иначе IP игрока можно подделать.

## 4. Проверка
Открой `https://<домен>/health`. Должно быть `{"ok":true,...,"database":"ok"}`.

| `database` | Причина |
|---|---|
| `access_denied` | неверные имя или пароль |
| `host_not_allowed` | в панели у базы ограничено поле Connections From |
| `unreachable` | неверные `DB_HOST` или `DB_PORT` |
| `unknown_database` | неверное `DB_NAME` |

## 5. Vercel
1. Root Directory: `frontend`.
2. Переменная `NEXT_PUBLIC_API_URL=https://<домен>`, без порта.
3. Точный адрес сайта добавь в `ALLOWED_ORIGINS` и перезапусти контейнер.
4. Открой `/diag` и подожди 3 минуты.
