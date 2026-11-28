# AGENTS.MD — заметки для будущих сессий

Практические находки по этому репозиторию: как запускать, чего избегать, какие
правила соблюдать. Дополняй по мере появления новых.

---

## 0. Поведение

- Если есть сомнение или несколько путей решения проблемы - задавай вопросы по ходу решения.
- Не начинай работу без явного подтверждения плана.

## 1. Окружение: Windows + WSL + Docker

- Хост — Windows. Инструмент командной строки фактически **PowerShell**, хотя
  заявлен `cmd.exe`:
  - `&&` не работает → используй `;`
  - `head`, `tail`, `grep`, `ls -la` отсутствуют → `Select-Object -First/-Last`,
    `Select-String`, `Get-ChildItem`
  - `del /q a b c` не работает → `Remove-Item -Force a,b,c`
- **Docker есть только в WSL.** На Windows `docker` не найден.
  Все docker-команды выполнять так:
  ```powershell
  wsl -e bash -lc "docker ps"
  ```

### Кавычки в `wsl -e bash -lc "..."`

Вложенные кавычки и `\"` ломаются (PowerShell съедает экранирование), особенно
если внутри есть `\`, `(`, `)`, `:`.

**Правило:** для любой нетривиальной команды создай `.sh`-файл и запусти его:
```powershell
wsl -e bash -lc "bash /mnt/i/Language_helper/.tmp/my_script.sh"
```
Путь проекта в WSL: `/mnt/i/Language_helper`.

### Переменные окружения НЕ доходят до Windows-процессов

`api/.venv/Scripts/python.exe` — это **Windows**-бинарь. WSL не передаёт ему
`export FOO=bar` и префикс `FOO=bar python.exe ...`. Проверено: `os.environ`
пустой.

**Правило:** если нужно переопределить настройки для локального запуска,
выставляй их **внутри Python**:
```python
import os
os.environ["DATABASE_HOST"] = "172.30.95.51"
os.environ["DATABASE_PORT"] = "5433"
...
```
`api/.env` при этом всё равно читается, поэтому `os.environ` выставлять **до**
импорта `settings`.

### Windows-Python не видит `127.0.0.1:5433`

БД живёт в WSL-контейнере. Из Windows-процесса `127.0.0.1` — это Windows, а не
WSL. Нужен IP WSL:
```powershell
wsl -e bash -lc "hostname -I"
```
Обычно `172.30.95.51`, но **меняется после перезапуска WSL** — всегда проверяй.

### DNS в WSL может отвалиться

Симптом: `docker build` падает на `pip install` с
`ReadTimeoutError ... pypi.org`. Проверка:
```powershell
wsl -e bash -lc "getent hosts pypi.org || echo 'DNS down'"
```

**Как починить:** прописать в `/etc/resolv.conf` DNS-сервер `192.168.0.1`.
Для записи нужен `sudo`, пароль — `123`.

Однострочник через `wsl -e bash -lc "..."` **не работает** — ломается на
кавычках (`unexpected EOF while looking for matching '`). Делай через файл:

```bash
# .tmp/fix_dns.sh
#!/usr/bin/env bash
set -euo pipefail
echo '123' | sudo -S sh -c 'printf "nameserver 192.168.0.1\n" > /etc/resolv.conf'
cat /etc/resolv.conf
getent hosts pypi.org || echo 'DNS still down'
```

```powershell
wsl -e bash -lc "bash /mnt/i/Language_helper/.tmp/fix_dns.sh"
```

Проверено: после этого `getent hosts pypi.org` отдаёт и IPv4, и IPv6,
`curl https://pypi.org/simple/pip/` → 200, `docker pull` работает.

Важно: `/etc/resolv.conf` в WSL часто перегенерируется systemd-resolved при
перезапуске WSL, поэтому после рестарта дистрибутива фикс может понадобиться
снова. Если DNS лежит и починить не удаётся — пересборка образа невозможна,
e2e на стенде не прогнать; сообщи пользователю.

---

## 2. Стенды и доступы

| Что | Значение |
|---|---|
| DEV-контейнеры | `lang-helper-dev-db`, `lang-helper-dev-api`, `lang-helper-dev-nginx` |
| DEV-сеть | `lang-helper-dev-net` |
| DEV-БД | `localhost:5433`, user `postgres`, password `123`, db `language` |
| DEV API | `http://localhost:8000/api/me` |
| DEV frontend | `https://localhost:8443` |
| Образы | `language-helper-api:latest`, `lang-helper-nginx:latest` |
| PROD | `acidos@192.168.0.19`, `~/lang-helper`, порты 8001/8443 |

Запуск/остановка DEV:
```powershell
wsl -e bash -lc "bash /mnt/i/Language_helper/deployment/dev_up.sh"
wsl -e bash -lc "bash /mnt/i/Language_helper/deployment/dev_up.sh --build"
wsl -e bash -lc "bash /mnt/i/Language_helper/deployment/dev_down.sh"
```

`api/.env` указывает на **старую** БД `192.168.0.60` — это не DEV-стенд.
Локальный запуск API без переопределения `DATABASE_*` пойдёт туда.

---

## 3. Миграции (Alembic)

- Источник истины — **`api/db/models.py`**, не дампы БД. Пользователь это
  подчёркивал явно.
- Миграции применяются автоматически при старте контейнера:
  `api/entrypoint.sh` → `python migrate.py` → `uvicorn`.
- `api/migrate.py` умеет три сценария: пустая БД, БД без `alembic_version`
  (baseline-stamp), БД с `alembic_version`. Есть advisory-lock и ретраи.
- Новая миграция:
  ```powershell
  wsl -e bash -lc "bash /mnt/i/Language_helper/deployment/dev_up.sh --build"
  wsl -e bash -lc "bash /mnt/i/Language_helper/deployment/make_migration.sh 'msg'"
  ```
- Подробности — в `deployment/README.md`, раздел «Миграции БД (Alembic)».

### `greenlet` обязателен (иначе падает и API, и миграции)

`sqlalchemy.ext.asyncio` требует `greenlet`. В `SQLAlchemy>=2.0.36` он вынесен
в extra `[asyncio]` и **не ставится автоматически**. Симптом в логах контейнера:

```
ModuleNotFoundError: No module named 'greenlet'
  File "/app/api/migrations/env.py", line 9, in <module>
    from sqlalchemy.ext.asyncio import create_async_engine
```

Поэтому в `api/pyproject.toml` зависимость объявлена как
`SQLAlchemy[asyncio]>=2.0,<3`. Не меняй обратно на голый `SQLAlchemy` —
сломается и `main.py` (async-движок), и `migrations/env.py`.

Проверка внутри образа:
```powershell
wsl -e bash -lc "docker run --rm --entrypoint python language-helper-api:latest -c 'import greenlet; print(greenlet.__version__)'"
```

### E2E-проверка на DEV

```powershell
wsl -e bash -lc "docker compose --env-file deployment/.env.dev -f deployment/docker-compose.dev.yml up -d --force-recreate api"
wsl -e bash -lc "docker logs lang-helper-dev-api 2>&1 | head -20"
wsl -e bash -lc "docker exec lang-helper-dev-db psql -U postgres -d language -tAc 'select version_num from alembic_version;'"
```

Ожидаемые строки в логах:
```
==> Applying database migrations
Database has 18 tables but no alembic_version; stamping base revision <rev> as the baseline.
INFO  [alembic.runtime.migration] Running stamp_revision  -> <rev>
INFO:     Application startup complete.
```

Важно: `docker compose up -d --force-recreate api` в скрипте может «зависнуть»
на ожидании healthcheck, если запускать через `wsl -e bash -lc` с редиректом
вывода. Проверяй статус отдельной командой:
`docker ps -a --filter name=lang-helper-dev-api --format '{{.Status}}'`.

### Легаси-объекты в БД

В dev/prod БД есть таблицы и колонки, которых нет в моделях:
`words`, `messages`, `hp_transitions`, `hp_tile_click_log`, `user_syllable_log`,
`users.password_hash`.

Они внесены в `LEGACY_TABLES` / `LEGACY_COLUMNS` в `api/migrations/env.py`,
чтобы автогенерация их **не удаляла**. Удаление — отдельное осознанное решение,
не делай его «попутно».

### Как проверять миграции, не ломая dev-БД

Создай временную БД в том же контейнере и гоняй alembic против неё:
```bash
docker exec lang-helper-dev-db psql -U postgres -d postgres -c "CREATE DATABASE language_migtest;"
```
Затем из Windows-Python с `os.environ` на IP WSL и `DATABASE_NAME=language_migtest`.
Проверка «схема == модели»: `compare_metadata` из `alembic.autogenerate` должен
дать **0 entries**. После проверки БД удалить.

---

## 4. Правки файлов: осторожно с `edit_file`

Несколько раз `edit_file` **склеивал строки** (например
`...TIMESTAMP)    dt: Mapped[...]`), потому что `old_string` заканчивался
посередине логической пары строк.

**Правило после каждой правки:**
1. `read_file` вокруг изменённого места;
2. `ruff check` / `ruff format --check` по файлу;
3. для моделей — `python -c "from db import models; print(len(models.Base.metadata.tables))"`
   (ожидается 13 таблиц).

---

## 5. Линт и тесты

```powershell
cd api; .venv\Scripts\python.exe -m ruff check migrate.py migrations\env.py db\models.py
cd api; .venv\Scripts\python.exe -m ruff format --check migrate.py migrations\env.py db\models.py
```

В проекте есть **8 предсуществующих** ошибок ruff, не связанных с миграциями:
`db/pages.py` (F821 `datetime`), `main.py` (E402 ×2), `wooordhunt/parser.py`
(F841, F821 ×2, E712 ×2). Не «чини» их попутно.

Shell-скрипты проверять через `bash -n`:
```powershell
wsl -e bash -lc "bash -n /mnt/i/Language_helper/api/entrypoint.sh"
```

---

## 6. Переводы строк

`.sh`-файлы должны иметь **LF**, иначе контейнер падает на `\r`.
Добавлен `.gitattributes` с `*.sh text eol=lf`. При создании новых скриптов
проверяй: `file script.sh` → не должно быть `CRLF`.

---

## 7. Git

- `.tmp/` **отслеживается git** (файлы там видны как `A`), хотя исключён из
  docker-контекста. Не сваливай туда мусор без нужды; временные скрипты
  удаляй после работы.
- **Никогда** не запускай `git clean` — снесёт untracked-файлы пользователя.
- Коммиты делать только по явной просьбе.

---

## 8. Прочее

- `api/exp.py` — экспериментальный скрипт, не часть приложения.
- `api/users.db` — SQLite-артефакт, не используется в рантайме.
- `credentials.md` и `deployment/certs/` — секреты, не коммитить и не
  выводить содержимое.
- Фронтенд отправляет пустые строки (`''`), а не `null`, для
  `hyperlink`/`onclick` — это важно при выборе `NOT NULL` в моделях.
---

## 9. PROD — только по явной команде

**Ничего не деплоим на PROD без явной команды пользователя.**

- PROD — хост `acidos@192.168.0.19`, каталог `~/lang-helper`.
- Запрещено без прямой просьбы запускать `deployment/deploy_remote.sh`,
  `deployment/migrate_db.sh`, `ssh ... docker compose ...` и любые другие
  действия, меняющие состояние удалённого хоста.
- Правки кода, конфигов, `.env.*`, Dockerfile, compose или документации **не**
  являются разрешением на деплой. Это только изменения рабочей копии.
- Формулировки, которые считаются разрешением: «задеплой на PROD»,
  «выкати на прод», «обнови прод» и их прямые эквиваленты.
- Если сомневаешься — остановись и спроси.

## 10. Telegram: блокировка и `TELEGRAM_PROXY`

- `api.telegram.org` режется провайдером и с WSL, и с Windows, и с PROD-хоста.
- DEV: на Windows запущен Karing; в TUN-режиме трафик WSL и контейнеров идёт
  через него прозрачно — правки не нужны.
- PROD: TUN этого ПК туда не достаёт, бот ходит через HTTP-прокси Karing
  («Общий доступ к сети», порт 4067 на 192.168.0.60), задаётся в
  `deployment/.env.remote` как `TELEGRAM_PROXY`.
- Подробности — в `deployment/README.md`, раздел «Telegram недоступен».
- Секреты прокси не логировать: `bot/config.py:mask_proxy`.

## 11. Никогда не вставляй обратные кавычки, `$VAR` и `$(...)` в terminal-команды

- Терминал агента ненадёжно сохраняет кавычки: heredoc `cat <<'EOF'` может
  выполниться **без** защиты, и всё, что в тексте выглядит как команда
  (обратные кавычки, `$VAR`, `$(...)`, `<(...)`), **исполнится**.
- **Реальный инцидент 2026-11-28.** При дописывании памятки в этот файл
  использовался heredoc, в тексте были `deployment/deploy_remote.sh` и
  `deployment/migrate_db.sh` в обратных кавычках. Кавычки снялись, оба скрипта
  запустились: произошёл сборка + выгрузка образов на PROD, `migrate_db.sh`
  залил в PROD дамп с `192.168.0.60:5432`, стек пересоздан. Данные удалось
  сверить с pre-incident бэкапом (совпали), но сам факт деплоя — нарушение
  правила 9.
- **Правило для записи текста с markdown/кодом:**
  1. Создавай файл через `write_file` (он не проходит через shell).
  2. Дописывай в целевой файл только «тупой» командой
     `cat .tmp/section.md >> AGENTS.MD` (без кавычек, `$` и обратных кавычек).
  3. Удаляй временный файл отдельной командой.
- **Правило для любых terminal-команд:** мысленно подставь shell-раскрытие —
  если строка с обратными кавычками/`$` может превратиться в команду, такую
  команду не запускай. Для чтения/записи файлов используй инструменты
  `read_file`/`write_file`/`edit_file`, а не `cat`/`echo` с подстановками.
- Никогда не используй heredoc для текста, содержащего код, пути запуска или
  переменные: риск случайного выполнения слишком высок.

## 12. Чтение в боте: предложения, перевод, озвучка

- Бот показывает абзац как: отдельный заголовок → по сообщению на предложение
  (текст, перевод в `<tg-spoiler>`, слова на изучении, кнопка озвучки) →
  отдельное сообщение с навигацией по абзацам.
- Состояние чата (`_paragraphs`, `_state_tokens`, `_translation_tasks`) живёт
  в памяти бота; при рестарте восстанавливается по нажатию кнопки.
- Перевод ленивый: сообщения отправляются сразу, перевод догружается фоновой
  задачей и дописывается через `edit_message_text`. Навигация отменяет задачу.
- Провайдер перевода — DeepSeek (`api/translate.py`), модель `deepseek-flash`.
  Переводится абзац целиком, кэшируется по предложениям; при расхождении
  количества — fallback на перевод по одному. `reasoning_effort=low`,
  увеличенный `max_tokens` (reasoning-модель тратит токены на рассуждение).
- Кэши в БД (миграции `c4d9e7a1f2b3`, `d5e8f2b3c4a6`):
  `sentence_translations` (текст перевода, `source_hash`), `sentence_audio`
  (mp3), `sentence_explanations` (LLM-разбор). Ключ кэша —
  `sentence_id + lang`. Чистка кэшей пока не сделана — отдельная задача.
- Кнопка «💡 Объяснить» (`api/translate.py:explain_sentence`) даёт LLM
  контекст книги и разбирает идиомы, отсылки, грамматику и нестандартные
  конструкции; результат кэшируется в `sentence_explanations`.
- Ключ `DEEPSEEK_API_KEY` только в `.env.dev` / `.env.remote` и переменных
  окружения. В код и в git его не класть. Если ключ где-то засветился —
  перевыпустить.
- Эндпоинты: `GET .../paragraph/{n}` (только кэшированные переводы),
  `POST .../paragraph/{n}/translations` (догрузка), `POST
  /api/telegram/sentence/audio` (mp3 с кэшем).

## 13. Разбор структуры предложения (spaCy) и rich messages

- Разбор — только `api/structure.py`, локально spaCy (`en_core_web_sm` /
  `en_core_web_md`), без LLM и без отдельного сервера. Модели ставятся в
  `Dockerfile_api`, список — `STRUCTURE_MODELS`.
- В БД разбор **не кэшируется** (на этапе гипотезы): считается на CPU при
  каждом запросе `/api/telegram/book/{id}/paragraph/{n}/structures`.
- Настройки пользователя — таблица `user_preferences`
  (`structure_model`, `structure_display`), миграция `e6f1a2b3c4d5`.
  Менять их можно на сайте: «Настройки аккаунта → Разбор предложений».
- Режимы: `off`, `colors` (только браузер: настоящие цвета), `emoji`,
  `labels`, `tree`, `table`. В Telegram цвета текста нет, поэтому `colors`
  рисуется эмодзи-метками.
- Чтение в боте переведено на **rich messages**
  (`aiogram.types.InputRichMessage`, `Bot.send_rich_message`,
  `edit_message_text(rich_message=...)`): `<tg-spoiler>`, `<sup>`, `<mark>`,
  `<table>`, `<pre>`, `<blockquote expandable>`.
- Разбор по предложению догружается фоновой задачей и вставляется через
  `edit`; перевод и разбор перерисовываются централизованно в
  `_apply_updates` под локом чата.
- Фронтенд-рендер разбора — `frontend/src/components/SentenceStructure.js`,
  цвета — CSS-классы/инлайн из `legend`.
