# Развёртывание Language Helper на удалённой машине

> **ВАЖНО: на PROD ничего не деплоим без явной команды.**
> Ни `deploy_remote.sh`, ни `migrate_db.sh`, ни `docker compose` на
> `192.168.0.19` не запускаются «за компанию» с правками кода, обновлением
> документации или локальной отладкой. Пока пользователь явно не попросил
> «задеплой на PROD» / не дал команду на выкладку — изменения остаются только
> в рабочей копии. Изменения конфигов (`.env.remote`, compose) сами по себе
> тоже не являются разрешением на деплой.

Схема: **сборка локально (WSL) → образы по SSH на удалённую машину → запуск там через docker compose**.
На удалённой машине ничего не собирается — только `docker load` и `compose up`.

Целевой хост по умолчанию: `acidos@192.168.0.19`, каталог `~/lang-helper`.

## Компоненты

| Файл | Роль |
|---|---|
| `deployment/deploy_remote.sh` | главный скрипт: сборка + доставка + запуск |
| `deployment/migrate_db.sh` | перенос данных из исходной БД в контейнерную |
| `deployment/docker-compose.remote.yml` | описание стека (db + api + bot + frontend) |
| `deployment/.env.remote` | параметры стека (пути, uid/gid, порты, креды БД, токен бота) — **не в git** |
| `deployment/.env.remote.example` | шаблон для `.env.remote` (в git) |
| `deployment/Dockerfile_api` | образ API (FastAPI/uvicorn) |
| `deployment/Dockerfile_bot` | образ Telegram-бота (aiogram 3, long polling) |
| `deployment/Dockerfile_nginx_vanilla` | **основной** образ фронтенда (`lang-helper-nginx-vanilla:latest`): ванильный JS/HTML/CSS (`frontend-vanilla/`) + nginx + TLS, без Node-сборки |
| `deployment/nginx.container.vanilla.conf` | конфиг nginx ванильного фронтенда (слушает 8444, проксирует `/api/` на `api:8000`) |
| `deployment/Dockerfile_nginx` | легаси-образ React-фронтенда (`frontend/`), на PROD не используется |
| `deployment/nginx.container.conf` | легаси-конфиг nginx для React-фронтенда (слушает 8443) |
| `frontend-vanilla/` | исходники основного фронтенда: чистый JS (ES-модули) + HTML + CSS |
| `frontend/` | легаси React-фронтенд, на PROD не деплоится |
| `deployment/certs/` | TLS-сертификат под `192.168.0.19` (в `.gitignore`) |

## Что делает `deploy_remote.sh` (7 шагов)

1. **Сертификат** — если `deployment/certs/server.pem` нет, генерирует его через `mkcert`
   (SAN: `192.168.0.19`, `localhost`, `127.0.0.1`, `::1`); если mkcert недоступен — self-signed через openssl.
2. **Сборка API-образа** — `docker build -f deployment/Dockerfile_api`.
3. **Сборка nginx-образа** — `docker build -f deployment/Dockerfile_nginx_vanilla`
   (ванильная статика `frontend-vanilla/` копируется в `nginx:alpine` как есть, без Node-сборки).
4. **Сборка образа бота** — `docker build -f deployment/Dockerfile_bot`.
5. **Каталоги на удалённой машине** — `mkdir -p ~/lang-helper/pgdata ~/lang-helper/pgsock`.
6. **Передача образов** — `docker save | gzip | ssh "gunzip | docker load"`
   (образы не публикуются в registry, а передаются напрямую).
7. **Передача compose-файлов и запуск** — `scp` compose + `.env`, затем `docker compose up -d`.

## Как устроен стек на удалённой машине

- **`db`** — `postgres:18-alpine`, запускается от uid/gid `1001` (пользователь хоста),
  данные в bind-mount `~/lang-helper/pgdata`, сокет в `~/lang-helper/pgsock`. Есть healthcheck.
- **`api`** — ждёт `db` (`condition: service_healthy`), подключается к БД по имени сервиса `db:5432`.
- **`bot`** — Telegram-бот (aiogram 3, long polling), ходит только в `api:8000`
  с заголовком `X-Bot-Token`. Наружу портов не публикует.
- **`frontend`** — nginx с TLS, раздаёт ванильный фронтенд (`frontend-vanilla/`),
  проксирует `/api/` на `api:8000`. React на PROD не используется.
- Все четыре в сети `lang-helper-net`, `restart: unless-stopped`.

**Порты** (нестандартные, чтобы не конфликтовать с Caddy/obsidian на 80/443/8080):

- фронтенд: **8443** → https://192.168.0.19:8443
- API: **8001**
- бот: портов не публикует (long polling, исходящие соединения)

**Персистентность БД**: кластер лежит в `~/lang-helper/pgdata` на хосте, поэтому данные
переживают и `restart`, и полное пересоздание контейнера `db`.

## Как запустить

Всё выполняется **из WSL** в корне проекта.

### Первичное развёртывание

```bash
bash deployment/deploy_remote.sh
```

Затем (один раз) перенести данные из исходной БД:

```bash
bash deployment/migrate_db.sh
```

Открыть: **https://192.168.0.19:8443**

### Обновление после изменений в коде

```bash
bash deployment/deploy_remote.sh
```

Скрипт пересоберёт образы, зальёт их и перезапустит стек. Данные БД не затрагиваются.

### Параметры (можно переопределить через переменные окружения)

```bash
SSH_HOST=acidos@192.168.0.19 \
REMOTE_DIR=/home/acidos/lang-helper \
bash deployment/deploy_remote.sh
```

- `deploy_remote.sh`: `SSH_KEY`, `SSH_HOST`, `REMOTE_DIR`, `API_IMAGE`, `NGINX_IMAGE`, `MKCERT_BIN`, `CERT_HOSTS`
- `migrate_db.sh`: `SRC_HOST`, `SRC_PORT`, `SRC_USER`, `SRC_PASSWORD`, `SRC_DB`, `DST_USER`, `DST_DB`

### Полезные команды на удалённой машине

```bash
ssh -i ~/.ssh/lang_helper_key acidos@192.168.0.19
cd ~/lang-helper

docker compose ps                 # статус
docker compose logs -f api        # логи API
docker compose restart api        # перезапуск сервиса
docker compose down               # остановить стек (данные в pgdata сохранятся)
docker compose up -d              # поднять снова
```

## Требования к окружению

- WSL с Docker и доступом в интернет (для базовых образов). Node/npm для сборки фронтенда не нужны.
- SSH-ключ `~/.ssh/lang_helper_key` (в WSL), работающий без пароля.
- `mkcert.exe` на Windows (для валидного сертификата) — иначе будет self-signed.

## Telegram недоступен: прокси `TELEGRAM_PROXY`

В сетях, где провайдер блокирует `api.telegram.org`, бот падает в цикл с
`aiogram.exceptions.TelegramNetworkError: ... Request timeout error`. Причина
всегда сетевая, а не в коде. Лечится прокси до Telegram:

- **DEV (WSL на этом ПК)** — если VPN-клиент на Windows работает в TUN-режиме,
  трафик WSL и контейнеров идёт через него прозрачно, `TELEGRAM_PROXY` не нужен.
  Проверка: `docker exec lang-helper-dev-bot python -c "import socket;
  socket.create_connection(('149.154.166.110', 443), 10)"`.
- **PROD (удалённый хост)** — TUN с этого ПК туда не достаёт. Бот ходит в
  Telegram через HTTP-прокси, заданный переменной `TELEGRAM_PROXY`.

Прокси задаётся только для сервиса `bot` (`docker-compose.remote.yml`,
`docker-compose.dev.yml`) и не влияет на API и фронтенд. Пустое значение —
прямое подключение, поведение как раньше.

Пример — Karing на Windows-ПК с VPN, режим «Общий доступ к сети» (LAN share):

```ini
# deployment/.env.remote
TELEGRAM_PROXY=http://user:password@192.168.0.60:4067
```

- `4067` — порт `mixed_net_share_port` Karing (в UI: «Разрешить подключение по
  локальной сети»). Логин/пароль — оттуда же, в UI видны как `UserName` /
  `Password`.
- Хост `192.168.0.60` должен быть доступен с PROD-машины; удобно закрепить за
  ПК статический IP или DHCP-резервацию.
- Windows Firewall должен пропускать входящий TCP 4067 (при необходимости:
  `New-NetFirewallRule -DisplayName "Karing proxy 4067" -Direction Inbound
  -Action Allow -Protocol TCP -LocalPort 4067`).
- Прокси-ПК должен быть включён, а Karing — запущен, иначе бот останется без
  Telegram.

Проверка с удалённого хоста:

```bash
curl -s -m 10 -x http://user:password@192.168.0.60:4067 \
  -o /dev/null -w '%{http_code}\n' https://api.telegram.org/
# 302 — прокси работает
```

В логах бот пишет только хост прокси, логин/пароль маскируются (`config.mask_proxy`).
Формат URL проверяется на старте: `http(s)://`, `socks4://`, `socks5://` с явным
портом; для прокси используется `aiohttp-socks` (зависимость `bot/pyproject.toml`).

## Резервное копирование БД на Windows

`deployment/backup_db.ps1` снимает дамп PostgreSQL с удалённого хоста и складывает его
на этот компьютер. Скрипт рассчитан на запуск из Планировщика заданий Windows и
использует Windows-ключ `C:\Users\Acidos\.ssh\key` (не WSL-ключ).

Что делает:

1. По SSH запускает `pg_dump` внутри контейнера `lang-helper-db` (custom-формат) и проверяет архив через `pg_restore --list`.
2. Скачивает дамп через `scp` в локальный каталог.
3. Сверяет размер и SHA-256 с удалёнными значениями, пишет рядом `.sha256`.
4. Удаляет временный файл на хосте и чистит старые бэкапы.

### Ручной запуск

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File deployment\backup_db.ps1
```

Параметры (значения по умолчанию):

| Параметр | По умолчанию | Назначение |
|---|---|---|
| `-SshKey` | `C:\Users\Acidos\.ssh\key` | приватный ключ |
| `-SshHost` | `acidos@192.168.0.19` | адрес хоста |
| `-Container` | `lang-helper-db` | контейнер с PostgreSQL |
| `-DbUser` | `postgres` | пользователь БД |
| `-DbName` | `language` | имя БД |
| `-BackupDir` | `C:\Users\Acidos\Backups\LanguageHelper` | куда складывать дампы |
| `-RetentionDays` | `14` | удалять дампы старше N дней (`0` — не удалять) |
| `-MinKeep` | `3` | всегда оставлять N последних дампов |
| `-LogFile` | `<BackupDir>\backup.log` | лог |

Коды возврата: `0` — успех, `1` — ошибка окружения, `2` — сбой SSH/дампа,
`3` — не сошлась проверка, `4` — сбой скачивания.

### Планировщик заданий Windows

1. `Win+R` → `taskschd.msc` → «Создать задачу» (не «простую задачу»).
2. Вкладка **Триггеры** → «Создать»: ежедневно, например в 03:00.
3. Вкладка **Действия** → «Создать»:
   - Программа: `powershell.exe`
   - Аргументы: `-NoProfile -ExecutionPolicy Bypass -File "I:\Language_helper\deployment\backup_db.ps1"`
   - Рабочая папка: `I:\Language_helper`
4. Вкладка **Параметры**: при необходимости включить «Выполнить задачу при пропущенном запуске».
5. Проверка: правый клик по задаче → «Выполнить», затем смотреть `<BackupDir>\backup.log`.

### Восстановление

```powershell
# 1. Залить дамп на хост
scp -i C:\Users\Acidos\.ssh\key "C:\Users\Acidos\Backups\LanguageHelper\language_YYYYMMDD_HHMMSS.dump" acidos@192.168.0.19:/tmp/restore.dump

# 2. Восстановить в контейнер
ssh -i C:\Users\Acidos\.ssh\key acidos@192.168.0.19 "docker exec -i lang-helper-db pg_restore -U postgres -d language --clean --if-exists --no-owner < /tmp/restore.dump"
```

## Чтение в боте: предложения, перевод, озвучка

Бот читает книгу **по предложениям**. Для каждого абзаца:

1. отдельное сообщение-заголовок: книга и позиция внутри книги
   (`Абзац 4 778 из 8 547 · 56%`);
2. по одному сообщению на предложение:
   - английский текст (слова на изучении жирным),
   - перевод на русский под `<tg-spoiler>`,
   - список слов на изучении с транскрипцией и кратким переводом,
   - inline-кнопки «🔊 Озвучить» и «💡 Объяснить»;
3. отдельное сообщение с навигацией по абзацам: «Назад», «Книги», «Вперёд».

Список книг (`/books`) сортируется по времени последнего чтения
(`books.dt`): последняя читаемая книга — первой.

### Перевод

- Провайдер — DeepSeek (OpenAI-совместимый API), модель `deepseek-flash`.
- Переводится **весь абзац одним запросом** (контекст), кэшируется **по
  предложениям** в таблице `sentence_translations` (ключ: `sentence_id + lang`,
  плюс `source_hash` от текста).
- Если модель вернула массив другой длины или пустые строки — fallback:
  предложения переводятся по одному.
- Перевод приходит лениво: сообщения отправляются сразу без перевода, а
  фоновая задача догружает его и обновляет сообщения через `edit`.
- Запросы идут с `reasoning_effort: low` и увеличенным `max_tokens`: модель
  reasoning-типа тратит токены на рассуждение даже при `low`.

Переменные окружения API (в `.env.*`, не в git):

```ini
DEEPSEEK_API_KEY=sk-...
DEEPSEEK_MODEL=deepseek-flash
TRANSLATION_TARGET_LANG=ru
```

Без `DEEPSEEK_API_KEY` перевод отключается (сообщения приходят без спойлера),
чтение продолжает работать.

### Озвучка

- Кнопка на предложение → `POST /api/telegram/sentence/audio`.
- MP3 кэшируется в БД (`sentence_audio`, ключ `sentence_id + lang` +
  `source_hash`), повторные тапы не дергают gTTS.
- Аудио занимает десятки КБ на предложение; чистка кэша — отдельной
  задачей позже.

### Разбор структуры предложения

- Считается локально **spaCy** (без LLM и без внешних сервисов), модель
  выбирается в настройках пользователя.
- В боте и на сайте есть режимы отображения: `off`, `colors` (настоящие
  цвета), `emoji` (цветные метки), `labels` (подписи ролей), `marks`
  (акценты без цвета), `tree` (дерево зависимостей), `table` (таблица ролей).
- **`marks` — акценты без цвета** (работает в production и в браузере):
  подлежащее — фон (`<mark>`), сказуемое — подчёркивание (`<u>`),
  дополнение — фон+подчёркивание, обстоятельство — курсив (`<i>`),
  придаточное — фон+курсив. Соответствие хранится в `ROLE_DEFS[*]["accent"]`
  (`api/structure.py`) и отдаётся в `groups[].accent`. В браузере те же
  комбинации — CSS-классы `.structure-accent-*`.
- В Telegram режим `colors` отправляется **HTML-виджетом** (`sendWidget`)
  с настоящими цветами. Виджет нельзя редактировать, поэтому перевод и
  разбор сначала догружаются, а потом сообщение отправляется сразу готовым;
  если виджет не влезает в лимит (gzip ≤ 4096 байт) или не отправился,
  бот откатывается на rich-сообщение с эмодзи-метками.

  **Важно (ноябрь 2026).** Telegram отключил виджеты для обычных ботов в
  production: `sendWidget` отвечает `INPUT_MEDIA_WIDGET_NOT_ALLOWED` даже в
  личном чате, Premium не помогает, заявок на доступ нет
  ([tdlib/telegram-bot-api#947](https://github.com/tdlib/telegram-bot-api/issues/947),
  подтверждено контрибьютором Bot API: «Currently, it is impossible to enable
  widgets in production»). Поэтому по умолчанию виджеты **выключены**:
  переменная `TELEGRAM_WIDGETS` (default `0`), а режим `colors` в боте
  автоматически показывается эмодзи-метками. Когда/если Telegram вернёт фичу —
  достаточно поставить `TELEGRAM_WIDGETS=1` и перезапустить бот.

  На сайте режим `colors` работает как раньше (CSS-цвета) и от `TELEGRAM_WIDGETS`
  не зависит.
- Сообщения бота теперь **rich messages** (`sendRichMessage`): перевод в
  `<tg-spoiler>`, разбор — `<mark>`/`sup`/`table`/`pre`.
- **Отказоустойчивость rich-сообщений.** Если Telegram отклоняет rich-разметку,
  бот отправляет то же предложение простым текстом (HTML `b`/`i`), чтобы
  пользователь не остался без текста; такие сообщения помечаются и больше не
  редактируются (конвертация text↔rich через `edit` не гарантирована).
  Любой отказ логируется как `WARNING` с причиной (`send_rich failed` /
  `edit_rich failed`) и размерами HTML: `html_len` и `gzip_len`.
- Лимиты rich-сообщений на стороне Telegram: ≤ 32 768 UTF-8 символов, ≤ 500
  блоков (с вложенными), ≤ 16 уровней вложенности, ≤ 50 медиа, ≤ 20 колонок в
  таблице. HTML должен быть корректно экранирован (`<`, `>`, `&` вне тегов),
  в ячейках таблицы допустимо только inline-форматирование.
- Разбор догружается через `edit` после отправки предложения; в БД не
  кэшируется (гипотеза проверяется на CPU).
- Настройки: сайт → «Настройки аккаунта» → «Разбор предложений»
  (модель + способ отображения). Хранятся в `user_preferences`.
- Модели задаются переменной `STRUCTURE_MODELS` (по умолчанию
  `en_core_web_sm,en_core_web_md`).

### Объяснение предложения

- Кнопка «💡 Объяснить» → `POST /api/telegram/sentence/explain`.
- DeepSeek получает контекст книги (название) и само предложение и разбирает:
  идиомы и устойчивые выражения, культурные/языковые отсылки, грамматическую
  структуру, нестандартные/архаичные конструкции.
- Ответ приходит на русском, отправляется реплаем под спойлер-цитатой
  (`<blockquote expandable>`).
- Результат кэшируется в `sentence_explanations` (ключ `sentence_id + lang`,
  `source_hash` от текста предложения и названия книги).

### Эндпоинты бота

| Метод | Путь | Назначение |
|---|---|---|
| `GET` | `/api/telegram/book/{book_id}/paragraph/{n}` | предложения + кэшированные переводы + слова по предложениям |
| `POST` | `/api/telegram/book/{book_id}/paragraph/{n}/translations` | догрузить/закэшировать переводы абзаца |
| `POST` | `/api/telegram/book/{book_id}/paragraph/{n}/structures` | синтаксический разбор предложений (spaCy, без кэша) |
| `POST` | `/api/telegram/sentence/audio` | mp3 предложения (кэш в БД) |
| `POST` | `/api/telegram/sentence/explain` | LLM-разбор предложения (кэш в БД) |
| `GET/PUT` | `/api/settings/structure` | настройки разбора для пользователя (сайт) |
| `POST` | `/api/structure/preview` | разбор произвольного текста для превью |

## Локальный DEV-стенд (WSL)

Полностью независимый от PROD стек на этой машине: свой контейнер PostgreSQL,
свой volume и свои порты. Запускается одной командой из WSL.

| Файл | Роль |
|---|---|
| `deployment/dev_up.sh` | поднять DEV (сборка образов при необходимости, засев БД из дампа) |
| `deployment/dev_down.sh` | остановить DEV (`--wipe` — удалить и данные) |
| `deployment/docker-compose.dev.yml` | описание DEV-стека (db + api + opus-mt + bot + frontend + frontend-react) |
| `deployment/.env.dev` | параметры DEV (порты, креды БД, токен бота) — **не в git** |
| `deployment/.env.dev.example` | шаблон для `.env.dev` (в git) |

### Запуск

```bash
bash deployment/dev_up.sh
```

Скрипт:
1. Собирает образы `language-helper-api:latest`, `lang-helper-nginx-vanilla:latest`,
   `lang-helper-nginx:latest` (легаси React) и `language-helper-bot:latest`, если их нет (или при `--build`).
2. Поднимает контейнер `lang-helper-dev-db` (volume `lang-helper-dev-pgdata`).
3. Если БД пустая — заливает последний дамп из `C:\Users\Acidos\Backups\LanguageHelper`.
4. Запускает `api`, `bot`, основной ванильный `frontend` и легаси `frontend-react`.

Адреса:

- Frontend (ванильный, основной): **https://localhost:8443** (`lang-helper-dev-nginx`)
- Frontend (React, легаси): **https://localhost:8444** (`lang-helper-dev-nginx-react`)
- API: **http://localhost:8000/api/me**
- БД: **localhost:5433** (user `postgres`, db `language`)
- Бот: **@LangHelperDev_bot** (long polling, отдельный токен от PROD)

### Опции

```bash
bash deployment/dev_up.sh --build          # пересобрать образы
bash deployment/dev_up.sh --reseed         # перезалить дамп (с --clean)
bash deployment/dev_up.sh --dump /path/to.dump   # засеять из конкретного дампа
bash deployment/dev_down.sh                # остановить (данные сохраняются)
bash deployment/dev_down.sh --wipe         # остановить и удалить данные DEV
```

### Отличия от PROD

| | PROD (192.168.0.19) | DEV (локально, WSL) |
|---|---|---|
| БД | bind-mount `~/lang-helper/pgdata` | docker volume `lang-helper-dev-pgdata` |
| Порты | 8001 / 8443 | 8000 / 8443 (vanilla) / 8444 (React legacy) / 5433 |
| Фронтенд | `frontend-vanilla/` (nginx) | `frontend-vanilla/` (основной) + `frontend/` (легаси React) |
| Запуск | `deploy_remote.sh` (сборка → SSH → compose) | `dev_up.sh` (локально) |
| Данные | боевые | копия из дампа, можно ломать свободно |

Оба стека используют одни и те же образы, поэтому код в DEV и PROD идентичен.

## Миграции БД (Alembic)

Схема БД управляется миграциями. Источник истины — модели в `api/db/models.py`,
а не дампы: Alembic сравнивает их с реальной БД и генерирует разницу.

| Файл | Роль |
|---|---|
| `api/alembic.ini` | конфиг Alembic (URL БД не хранится — берётся из настроек) |
| `api/migrations/env.py` | окружение Alembic, `target_metadata = models.Base.metadata` |
| `api/migrations/versions/` | сами миграции |
| `api/migrate.py` | применяет миграции при старте контейнера |
| `api/entrypoint.sh` | entrypoint образа: миграции → `uvicorn` |
| `deployment/make_migration.sh` | генерация новой миграции по моделям |

### Как это работает при старте

Образ API запускается через `api/entrypoint.sh`, который сначала вызывает
`python migrate.py`, а затем `exec`-ом стартует `uvicorn`. Логика `migrate.py`:

1. Ждёт, пока БД начнёт принимать подключения (до 30 попыток по 2 с).
2. Берёт advisory-lock в PostgreSQL, чтобы несколько контейнеров не применили
   миграции одновременно.
3. Если БД **пустая** — `alembic upgrade head` создаёт схему с нуля.
4. Если в БД **есть таблицы, но нет `alembic_version`** (старая БД, засеянная
   из дампа) — ставит `stamp` на базовую ревизию, затем `upgrade head`.
   Так существующие данные не трогаются, а последующие миграции применяются поверх.
5. Если `alembic_version` уже есть — просто `alembic upgrade head`.

Отключить миграции при старте можно переменной `RUN_MIGRATIONS=0`
(например, если миграции применяет отдельный job).

### Создать новую миграцию

1. Измените модели в `api/db/models.py`.
2. Пересоберите образ и поднимите DEV (в образе должен быть `alembic`):

```bash
bash deployment/dev_up.sh --build
```

3. Сгенерируйте миграцию — она сравнит модели с DEV-БД:

```bash
bash deployment/make_migration.sh "add column foo"
```

4. Проверьте файл в `api/migrations/versions/` (autogenerate не всегда угадывает
   переименования и `NOT NULL` на заполненных таблицах) и закоммитьте его.
5. Примените: `bash deployment/dev_up.sh` — миграции выполнятся при старте API.

### Полезные команды

```bash
# текущая ревизия в DEV-БД
docker exec lang-helper-dev-db psql -U postgres -d language -c "select * from alembic_version;"

# история миграций
docker run --rm --network lang-helper-dev-net \
  -e DATABASE_HOST=db -e DATABASE_PORT=5432 -e DATABASE_USER=postgres \
  -e DATABASE_PASSWORD=123 -e DATABASE_NAME=language \
  --entrypoint alembic language-helper-api:latest history

# откатить одну миграцию
docker run --rm --network lang-helper-dev-net \
  -e DATABASE_HOST=db -e DATABASE_PORT=5432 -e DATABASE_USER=postgres \
  -e DATABASE_PASSWORD=123 -e DATABASE_NAME=language \
  --entrypoint alembic language-helper-api:latest downgrade -1
```

### Первый запуск на существующей БД

Для БД, созданной до появления Alembic (dev/prod из дампа), ничего делать не нужно:
`migrate.py` сам поставит baseline-ревизию при первом старте API. Проверить можно так:

```bash
docker exec lang-helper-dev-db psql -U postgres -d language -c "select * from alembic_version;"
```
