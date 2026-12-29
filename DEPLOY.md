# Запуск

Игра состоит из трёх частей:

| Часть | Где живёт | Кто настраивает |
|---|---|---|
| База MariaDB | панель Pterodactyl | владелец сервера или ты, если есть доступ |
| Сервер игры, `backend/` | контейнер Pterodactyl, Python egg | то же |
| Сайт, `frontend/` | Vercel | ты |

Порядок важен: база → сервер → домен → сайт → связать сайт с сервером.

Дальше в примерах `api.example.com` значит адрес сервера, а `my-shelter.vercel.app` значит адрес сайта. Подставь свои. Пароли и секреты никогда не клади в репозиторий и не присылай в общий чат.

---

## 0. Что попросить у владельца сервера

Скопируй и отправь:

> Привет! Для игры нужно:
> 1. Сервер в Pterodactyl с яйцом **python generic**, образ **Python 3.12**. Хватит 512 МБ памяти и 1 ГБ диска.
> 2. Одна база MariaDB в этом сервере: вкладка Databases, лимит баз не меньше 1.
> 3. Публичный адрес с HTTPS, который ведёт на порт контейнера по HTTP. Подойдёт cloudflared. WebSocket должен проходить.
> 4. Порт контейнера не должен быть открыт в интернет напрямую, только через прокси.
> 5. В настройках яйца, поле Start Configuration, вместо `change this part` написать `Uvicorn running on`. Иначе панель вечно показывает «Starting».
> 6. Доступ для меня: консоль, файлы, Startup, Databases, кнопка перезапуска.

---

## 1. База

Pterodactyl → сервер → **Databases** → **New Database**. В поле Connections From оставь `%`.

Нажми на глаз у созданной базы и выпиши:

| В панели | В настройках игры |
|---|---|
| Endpoint, часть до двоеточия | `DB_HOST` |
| Endpoint, часть после двоеточия | `DB_PORT` |
| Имя базы, вида `s12_shelter` | `DB_NAME` |
| Username, вида `u12_AbCdEf` | `DB_USER` |
| Password | `DB_PASSWORD` |

`DB_HOST` почти никогда не `localhost`: база живёт вне контейнера. Таблицы создавать не нужно, сервер сделает это сам.

---

## 2. Сервер игры

### Настройки во вкладке Startup

| Поле | Значение |
|---|---|
| Docker Image | Python 3.12 |
| Git Repo Address | адрес репозитория на GitHub |
| Git Branch | пусто |
| User Uploaded Files | 0 |
| Auto Update | 1 |
| App py file | `backend/main.py` |
| Additional Python packages | пусто |
| Git Username и Git Access Token | пусто, если репозиторий открытый |
| Requirements file | `backend/requirements.txt` |

Для закрытого репозитория нужен токен GitHub: Settings → Developer settings → Fine-grained tokens, доступ только к этому репозиторию, Contents: Read-only.

### Установка

Settings → **Reinstall Server**. Контейнер скачает код. Папка перед этим должна быть **пустой**: если в ней уже что-то лежит, установщик ничего не скачает и не всегда об этом скажет.

### Файл `.env`

Создавай его **после** установки. Files → New File → `.env` в корне, рядом с папкой `backend`:

```ini
DB_HOST=адрес из панели
DB_PORT=3306
DB_NAME=s12_shelter
DB_USER=u12_AbCdEf
DB_PASSWORD=пароль из панели

ALLOWED_ORIGINS=https://my-shelter.vercel.app
SERVER_SECRET=
CLIENT_IP_HEADER=CF-Connecting-IP
```

- `ALLOWED_ORIGINS`: адреса сайта через запятую, с `https://` и без `/` в конце. Пока сайта нет, впиши предполагаемый и поправь на шаге 5.
- `SERVER_SECRET`: случайная строка от 32 символов. Если оставить пустой, сервер не запустится, но предложит готовую в консоли: скопируй её. Не меняй во время партий.
- `CLIENT_IP_HEADER`: `CF-Connecting-IP` для cloudflared и Cloudflare. Для другого прокси укажи заголовок, в который он сам записывает адрес игрока. Без прокси оставь пустым.
- `SERVER_PORT` писать не нужно: его задаёт панель. Нужный порт выбирается во вкладке Network.
- Если в пароле есть `#`, пробел или кавычки, возьми его в одинарные кавычки: `DB_PASSWORD='пароль'`.

### Запуск

Нажми **Start**. В консоли по порядку появятся:

```text
Режим: HTTP (HTTPS даёт прокси). Разрешённые адреса: https://my-shelter.vercel.app
... Uvicorn running on http://0.0.0.0:3008
... миграция применена: 0001_init.sql
... база подключена
```

Вместо этого список с «Сервер не запущен, проверь настройки»? Там прямо написано, чего не хватает.

---

## 3. Домен и HTTPS

Сайт открывается по HTTPS, поэтому браузер пустит только к серверу с HTTPS. Выбери один способ.

### Способ А: cloudflared (рекомендуется)

Владелец сервера добавляет в туннель публичный адрес. В панели Cloudflare Zero Trust: Networks → Tunnels → туннель → Public Hostname:

- Subdomain и Domain: будущий адрес, например `api.example.com`
- Service: `HTTP`, `адрес-контейнера:порт`

То же самое в `config.yml`:

```yaml
ingress:
  - hostname: api.example.com
    service: http://адрес-контейнера:3008
  - service: http_status:404
```

WebSocket отдельно включать не нужно. Порт в адресе сайта не пишется.

### Способ Б: nginx

```nginx
server {
    listen 443 ssl;
    server_name api.example.com;
    ssl_certificate     /путь/fullchain.pem;
    ssl_certificate_key /путь/privkey.pem;

    location / {
        proxy_pass http://адрес-контейнера:3008;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header X-Real-IP $remote_addr;
        proxy_read_timeout 120s;
    }
}
```

В `.env` тогда `CLIENT_IP_HEADER=X-Real-IP`.

### Способ В: без прокси

Сервер сам отдаёт HTTPS, если положить в контейнер сертификат и указать в `.env` оба пути:

```ini
SSL_CERTFILE=/home/container/fullchain.pem
SSL_KEYFILE=/home/container/privkey.pem
CLIENT_IP_HEADER=
```

После продления сертификата контейнер нужно перезапустить. Порт попадёт в адрес: `https://api.example.com:3008`.

### Проверка

Открой в браузере `https://api.example.com/health`. Нужен ответ:

```json
{"ok": true, "version": "1.0.0", "database": "ok"}
```

Пока его нет, к сайту не переходи: смотри раздел «Если не работает».

---

## 4. Сайт на Vercel

1. Войди на [vercel.com](https://vercel.com) через GitHub.
2. **Add New → Project**, выбери репозиторий, **Import**.
3. **Root Directory** → Edit → `frontend`. Без этого сборка упадёт.
4. Framework Preset определится сам: Next.js. Команды сборки не трогай.
5. **Environment Variables**: имя `NEXT_PUBLIC_API_URL`, значение `https://api.example.com`. Без порта (кроме способа В) и без `/` в конце.
6. **Deploy**. Через минуту сайт получит адрес вида `https://my-shelter.vercel.app`.

Свой домен можно добавить в Settings → Domains.

---

## 5. Связать сайт с сервером

1. Скопируй точный адрес сайта из Vercel в `ALLOWED_ORIGINS` в `.env` на сервере. Доменов несколько? Перечисли через запятую:
   `ALLOWED_ORIGINS=https://my-shelter.vercel.app,https://shelter.example.com`
2. Перезапусти контейнер.
3. Открой на сайте страницу `/diag` и подожди 3 минуты. Все пять лампочек должны стать зелёными.
4. Создай комнату и зайди в неё с телефона через мобильный интернет.

Играть нужно по постоянному адресу. У каждой сборки Vercel есть ещё и временный адрес с длинным хвостом: сервер его не пустит, и это правильно.

---

## Обновление

После изменений в ветке `main`:

- **Сайт** Vercel пересоберёт сам за минуту-две.
- **Сервер** обновится при перезапуске контейнера (Auto Update = 1).

Обновляй обе части вместе. Перезапуск не рвёт партии: комнаты лежат в базе, игроки вернутся на свои места сами. Но лучше делать это между играми.

Проверить версию сервера можно на `/health`. Комнаты без действий 24 часа удаляются, резервные копии базы не нужны.

**Откатить сайт:** Vercel → Deployments → удачная сборка → Promote to Production (или Instant Rollback).

---

## Если не работает

### `/health`

| Что видно | Причина и решение |
|---|---|
| `"database": "access_denied"` | неверные `DB_USER` или `DB_PASSWORD` |
| `"database": "host_not_allowed"` | в панели у базы ограничено Connections From. Пересоздай базу с `%` |
| `"database": "unreachable"` | неверные `DB_HOST` или `DB_PORT`. Часто там по ошибке `localhost` |
| `"database": "unknown_database"` | неверное `DB_NAME` |
| `"database": "migration_failed"` | таблицы не создались, точная причина в консоли |
| `"database": "connecting"` | сервер только запустился, обнови страницу через 10 секунд |
| ошибка 502 или 1033 | прокси не достучался до контейнера: он выключен или в туннеле неверный адрес или порт |
| страница не открывается | домен ещё не настроен |

### `/diag` на сайте

| Лампочка | Что проверить |
|---|---|
| Адрес сервера | `NEXT_PUBLIC_API_URL` в Vercel. После изменения нужен новый деплой: Deployments → ⋯ → Redeploy |
| Сервер отвечает | открывается ли `/health`. Если да, адреса сайта нет в `ALLOWED_ORIGINS` |
| Живое соединение | `ALLOWED_ORIGINS` и поддержка WebSocket в прокси. В консоли сервера будет «WebSocket отклонён» с адресом, который нужно добавить |
| Соединение держится | прокси рвёт долгие соединения: увеличь его таймаут |

### Контейнер

| Что видно | Решение |
|---|---|
| Панель вечно показывает «Starting» | Start Configuration, пункт 5 из списка для владельца. Игра при этом работает |
| `can't open file '/home/container/backend/main.py'` | код не скачался: папка перед установкой была не пустой. Сохрани `.env` себе, удали все файлы, нажми Reinstall, верни `.env` |
| `git pull` пишет про diverged или unrelated histories | история репозитория менялась. Решение то же: сохранить `.env`, удалить всё, Reinstall |
| `No module named ...` | неверно указан Requirements file или не хватило диска |
| `address already in use` | в контейнере остался старый процесс: Kill, затем Start |
| Слишком много попыток входа у всех сразу | не задан `CLIENT_IP_HEADER`: сервер считает всех одним человеком |

### В игре

| Что происходит | Решение |
|---|---|
| Нет звука | нажми на динамик вверху и коснись страницы: до первого касания браузеры звук не дают. На iPhone проверь боковой переключатель |
| Ведущий пропал | через минуту у остальных появится кнопка, чтобы забрать роль |
| Игрок закрыл вкладку | пусть откроет ту же ссылку в том же браузере, место сохранится |

---

## Запуск на своём компьютере

Нужны Python 3.12, Node.js 22 и MariaDB.

```bash
cp .env.example .env
cp frontend/.env.example frontend/.env.local
```

Впиши в `.env` доступ к базе и `SERVER_SECRET`, затем в двух терминалах:

```bash
cd backend && python -m pip install -r requirements.txt && python main.py
```

```bash
cd frontend && npm ci && npm run dev
```

Сайт откроется на http://localhost:3000.
