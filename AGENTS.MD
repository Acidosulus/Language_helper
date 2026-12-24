# AGENTS.MD — заметки для будущих сессий

Практические находки по этому репозиторию: как запускать, чего избегать, какие
правила соблюдать. Дополняй по мере появления новых.

---

## 0. Поведение

- Если есть сомнение или несколько путей решения проблемы - задавай вопросы по ходу решения.
- Не начинай работу без явного подтверждения плана.
- **Изменения автоматически применяются на DEV-стенд.** После правок API,
  бота, фронтенда или миграций не жди отдельной команды «задеплой дев»:
  сразу пересобирай и перезапускай стенд
  (`wsl -e bash -lc "bash /mnt/i/Language_helper/deployment/dev_up.sh --build"`),
  проверяй статус контейнеров и применение миграций. Если менялся только
  исходный код без зависимостей/миграций — достаточно пересоздать нужный
  контейнер (`docker compose ... up -d --force-recreate api|frontend ...`).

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
| DEV frontend (vanilla, основной) | `https://localhost:8443` |
| DEV frontend (React, легаси) | `https://localhost:8444` |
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

### Push (команда как у PyCharm)

PyCharm пушит без ошибок такой командой:

    git -c credential.helper= -c core.quotepath=false -c log.showSignature=false push --progress --porcelain origin refs/heads/master:master

Почему это работает и чем лучше голого `git push`:

- `-c credential.helper=` — отключает credential helper (Git Credential
  Manager и т.п.). В неинтерактивной сессии агента он может зависнуть на
  запросе логина/пароля или открыть GUI. Креды берутся из remote URL/SSH-ключа.
- Явный refspec `refs/heads/master:master` — без неоднозначности и без
  попытки авто-настройки upstream (`push.default`).
- `core.quotepath=false` — не экранировать не-ASCII пути (кириллица).
- `log.showSignature=false` — не проверять подписи коммитов (может тормозить).
- `--porcelain` — стабильный машиночитаемый вывод.

**Правило:** когда пользователь просит запушить, использовать именно эту
форму, добавляя `GIT_TERMINAL_PROMPT=0` перед `git`, чтобы не зависнуть на
интерактивном запросе (пример):

    GIT_TERMINAL_PROMPT=0 git -c credential.helper= -c core.quotepath=false -c log.showSignature=false push --progress --porcelain origin refs/heads/master:master

Если ветка не `master` — подставить её имя в refspec.
Никогда не пушить без явной просьбы пользователя.

**Рабочий способ из WSL на этой машине (проверено 2026-11-29).** Из
WSL-SSH ключ GitHub недоступен: `C:\Users\Acidos\.ssh\id_rsa` защищён
passphrase, агента с ним нет — `git push` из WSL и Windows-`ssh` падают с
`Permission denied (publickey)`. Зато у Windows Git Credential Manager
сохранена GitHub-учётка (HTTPS). Поэтому пуш делаем **Windows-git по HTTPS**
(remote остаётся SSH, URL передаём разово):

    GIT_TERMINAL_PROMPT=0 "/mnt/c/Program Files/Git/cmd/git.exe" -C "I:\\Language_helper" \
      push --progress --porcelain https://github.com/Acidosulus/Language_helper.git \
      refs/heads/master:refs/heads/master

GCM подставляет токен без интерактивного запроса. Путь `I:\\Language_helper` —
Windows-представление текущего репозитория.

Альтернативы, если HTTPS/GCM недоступны:

1. Попросить пользователя запушить из PyCharm (он кэширует passphrase).
2. Поднять в WSL `ssh-agent` и один раз `ssh-add` ключа (с вводом passphrase).
3. Завести в GitHub отдельный ключ без passphrase / деплой-ключ для WSL.

Не пытайся вставлять passphrase в команды и не копировать приватный ключ
в открытые места.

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
  (`structure_model`, `structure_display`, `structure_chunks`), миграции
  `e6f1a2b3c4d5` и `a2b3c4d5e6f7`. Менять их можно на сайте:
  «Настройки аккаунта → Разбор предложений».
- Режимы (`api/structure.py:DISPLAY_MODES`): `off`, `colors`, `emoji`,
  `labels`, `marks`, `qtree`, `tree`, `table`, `table_full`.
  У каждого есть флаг `web` (доступность на сайте) в `DISPLAY_MODES`.
  На сайте `colors` — CSS-цвета в тексте. В Telegram `colors` отправляется
  HTML-виджетом (`sendWidget`): настоящие цвета, но сообщение нельзя
  редактировать, поэтому перевод и разбор догружаются **до** отправки;
  при превышении лимита gzip 4096 байт или ошибке — fallback на `emoji`
  в rich-сообщении.
- **«Смысловые группы» (`chunks`) — отдельная галочка, а не режим.** Раньше
  были режимом `chunks`; теперь это независимая опция `structure_chunks`,
  работает параллельно с любым способом отображения (в т.ч. с `off`).
  Скобки **встраиваются в само предложение**, а не дублируют его отдельной
  строкой: `formatting._render_segments` собирает единую сетку границ ролей
  (`groups`) и чанков (`chunk_spans`), рисуя одну строку с разметкой ролей и
  `[...]` вокруг смысловых групп. API отдаёт `structure_chunks` в
  `/paragraph`, `chunks`+`chunk_spans` в `/structures`.
  Миграция `a2b3c4d5e6f7` переносит старый `display='chunks'` в галочку.
- **У Telegram тоже два селектора**, как в браузере: `structure_display`
  (только строчные `web_inline`-режимы, рисует предложение) и
  `structure_analysis` (только `web_analysis`-режимы: qtree/tree/table/
  table_full; добавляет пояснение **под переводом**). Миграция
  `d5e6f7a8b9c0` переносит старый выбор qtree/tree/table/table_full из
  `structure_display` в `structure_analysis`. Бот: `build_sentence_html(...)
  display, chunks, analysis`; порядок блоков — предложение → перевод →
  пояснение → слова. Переводы фраз для `table_full` подтягиваются по
  `analysis`. `/paragraph` отдаёт `structure_analysis`, `/structures` —
  `analysis`.
- **Легенда-расшифровка ролей убрана для `emoji` и `marks`** (в боте и в
  превью сайта): пользователь должен сам различать роли. Легенда осталась
  только для настоящих цветов (`colors`, виджет) — там она часть вывода.
- **`qtree` начинается с самого текста предложения**, затем идёт дерево:
  полезно и прочитать, и разобрать. То же в `tree`.
- **`marks` — акценты без цвета** (работает и в Telegram, и в браузере).
  Соответствие роль → теги в `api/structure.py:ROLE_DEFS[*]["accent"]`:
  `subject=mark`, `predicate=u`, `object=mark+u`, `adverbial=i`,
  `clause=mark+i`. API отдаёт это в `groups[].accent`; бот рендерит
  `formatting._wrap_accent`, браузер — классы `.structure-accent-*`
  (`App.css`).
- **`math` (LaTeX `\textcolor`) попробовали и убрали**: в Web-клиенте цвет
  появлялся, но терялись все пробелы; в остальных клиентах — без цвета.
  Режим удалён из `DISPLAY_MODES`, `formatting` и фронтенда.
- **Смысловые группы (chunks / qtree / table_full)** — без LLM-грамматики,
  только spaCy. `api/structure.py` строит клаузы и фразы:
  `_core_span` (поддерево без `punct`/`advmod`), `_clause_node`,
  `_build_phrase_tree`, `_build_chunks`, `_render_phrase_tree`,
  `_flatten_phrases`. Ключевое правило — **группы крупные, смысловые**
  (`[to give them confidence]` одним чанком), а не пословно. Пунктуация
  снаружи, союзы отдельной строкой (`<br>`). `cc` берётся не с первого
  конъюнкта, а через `_cc_before(head)` + sentinel `_AUTO_CC`, иначе `but`
  дублировался во вложенной клаузе. Вложенные клауза-ноды отдают в chunks
  `subtree_start/subtree_end`, а не длину текста.
  `parse_sentence()` возвращает `chunks`, `phrase_tree`, `phrases`.
  - `chunks` — текст в квадратных скобках по группам (`_chunks_block`).
  - `qtree` — текстовое дерево с ролевыми вопросами в `<pre>`
    (`_phrase_tree_block`, словари `_DEP_QUESTIONS`, `_PREP_QUESTIONS`,
    `_CC_QUESTIONS`, роли `_PHRASE_ROLE_RU`).
  - `table_full` — таблица «Слово / Роль / Вопрос / Перевод», **строки —
    фразы, не токены** (`_phrase_table_block`). Перевод фраз — через LLM
    (DeepSeek), см. ниже. Рендер: `SentenceStructure.js` (chunks/qtree/
    table_full), подписи режимов в `AccountSettings.js`.
- **Кэш переводов фраз — `phrase_translations`** (миграция
  `f1a2b3c4d5e6`, `down_revision=e6f1a2b3c4d5`). PK
  `(sentence_id, lang, phrase_hash)`; `api/db/translations.py`:
  `phrase_hash`, `get_cached_phrase_translations`,
  `save_phrase_translations` (upsert). Перевод — `api/translate.py`:
  `translate_phrases` + `_PHRASE_SYSTEM_PROMPT`, ответ JSON
  `{"translations": [...]}`, длина сверяется (`TranslationError` прочь).
  `api/main.py:_attach_phrase_translations` вызывается **только** для
  `display == "table_full"`: из кэша, недостающие — одним запросом на
  предложение, затем сохранение. Эндпоинт `/structures` на
  `get_db_autocommit`.
  **Миграция `f1a2b3c4d5e6` применена только на DEV; на PROD — нет.**
- **Сборка фронта — только в Docker** (`Dockerfile_nginx`, node:18);
  локальный `npm run build` на хосте падает из-за битого
  `node_modules/react-dom` (`react-dom-client.production.js`). Поэтому UI
  проверяется после `docker build -f deployment/Dockerfile_nginx` и
  пересоздания контейнера `frontend`.
- **Браузерный ридер (`BookReader.js`) использует тот же разбор, но со
  своими настройками.** На странице `/settings` два независимых блока:
  «Telegram (бот)» и «Браузер (сайт)». В браузере **два селектора**:
  - «Способ отображения» — как рисуется предложение (`web_structure_display`,
    только `web_inline`-режимы: off/colors/emoji/labels/marks; подписи
    «Цвета», «Метки», «Акценты»);
  - «Дополнительное пояснение» — что показывать в окне перевода
    (`web_structure_analysis`, только `web_analysis`-режимы: off/qtree/tree/
    table/table_full). Не влияет на текст в ридере.
  Плюс галочка `web_structure_chunks`. Миграции `b3c4d5e6f7a8`
  (`web_structure_display`, `web_structure_chunks`) и `c4d5e6f7a8b9`
  (`web_structure_analysis`). Telegram — `structure_display` /
  `structure_chunks`. Модель spaCy общая. Флаги `web_inline`/`web_analysis`
  отдаются в `displays[]`.
  Экрана чтения контролов нет: ридер берёт браузерные настройки с сервера
  (по умолчанию `display=off`). Структуры на видимое окно —
  `POST /api/book/paragraph/structures` (body `id_book`, `id_paragraph`;
  возвращает `display`, `analysis`, `chunks`, `structures`; при
  `analysis == table_full` сервер дополняет переводы фраз).
  Перевод предложения по клику — `POST /api/book/sentence/translation`
  (`id_sentence`, кэш `sentence_translations` + DeepSeek).
  В тексте рисуется только строчная часть (`SentenceStructure view="inline"`),
  в т.ч. настоящие цвета (`colors`). Кнопка «Разбор предложения» (📖)
  **удалена**. Попап перевода (🌐) идёт в порядке: английское предложение
  в разметке (`view="text"`), ниже перевод, затем — если включено —
  пояснение по второму селектору (`view="analysis"` с
  `display=web_analysis`) в блоке `.reader-modal-analysis`.
  LLM-объяснение — кнопка 🧠 (нижняя панель): `renderExplanation`
  разбирает плоский текст и рисует заголовки (строки, оканчивающиеся на `:`)
  зелёными (`.llm-heading-line`, `#7ee787`) и по центру; списки — как `<ul>`
  (метка перед первым `:` тоже зелёная); текст — по левому краю; английские
  слова красятся `.llm-en`, прочее (русский) — `.llm-ru`.
  `SentenceStructure` prop `view`: `all` (превью настроек), `inline`, `text`,
  `analysis`.
  LLM-разбор идёт через `POST /api/book/sentence/explain` (session auth):
  контекст книги, кэш `sentence_explanations`, модель DeepSeek
  (`explain_sentence`, `DEEPSEEK_MODEL=deepseek-flash`). Старый
  `/api/llm/analyze` на Mistral больше не используется ридером.
- **Telegram отключил виджеты в production (с 13.11.2026).** `sendWidget`
  отвечает `INPUT_MEDIA_WIDGET_NOT_ALLOWED` обычным ботам даже в личном чате;
  Premium не помогает, заявок на доступ нет
  ([tdlib/telegram-bot-api#947](https://github.com/tdlib/telegram-bot-api/issues/947),
  комментарий контрибьютора Bot API от 13.11.2026: «general bots aren't allowed
  to use widgets even in private chats»; 24.11.2026: «Currently, it is
  impossible to enable widgets in production»). Поэтому в боте виджеты
  выключены по умолчанию: `TELEGRAM_WIDGETS` (default `0`, см.
  `bot/config.py:load_config`), а `colors` в боте автоматически понижается до
  `emoji` (`handlers._effective_display`). На сайте `colors` работает как
  раньше. Если Telegram вернёт фичу — поставить `TELEGRAM_WIDGETS=1`.
- **Rich messages отклоняются сервером за:** > 32 768 UTF-8 символов; > 500
  блоков (считая вложенные, элементы списков, строки таблиц, блоки цитат и
  details); > 16 уровней вложенности; > 50 медиа; > 20 колонок в таблице;
  невалидный HTML (неэкранированные `<`, `>`, `&` вне тегов); разметку в
  ячейках таблицы кроме inline; пустой `InputRichMessage` или сразу несколько
  из `html`/`markdown`/`blocks`. В production `sendRichMessage` продолжает
  работать (в отличие от виджетов).
- **Запасной путь и диагностика.** `handlers._send_rich` при отказе rich
  отправляет plain-text версию (`formatting.build_sentence_plain` /
  `build_explanation_plain`), такие предложения попадают в `state.plain` и не
  редактируются. Отказы логируются на `WARNING` с `html_len` и `gzip_len`
  (`_send_rich`, `_send_widget`, `_edit_rich`) — раньше `_edit_rich` писал на
  `debug`, и в production причину 400 было не видно.
- Чтение в боте переведено на **rich messages**
  (`aiogram.types.InputRichMessage`, `Bot.send_rich_message`,
  `edit_message_text(rich_message=...)`): `<tg-spoiler>`, `<sup>`, `<mark>`,
  `<table>`, `<pre>`, `<blockquote expandable>`.
- Разбор по предложению догружается фоновой задачей и вставляется через
  `edit`; перевод и разбор перерисовываются централизованно в
  `_apply_updates` под локом чата.
- Фронтенд-рендер разбора — `frontend/src/components/SentenceStructure.js`,
  цвета — CSS-классы/инлайн из `legend`.

## 14. Журнал операций, статистика и хранилище

- Таблица `user_usage_log` (миграция `e6f7a8b9c0d1`): `user_id`, `kind`,
  `provider`, `model`, `duration_ms`, `input_tokens`, `output_tokens`,
  `reasoning_tokens`, `created_at`; индекс `(user_id, created_at)`.
- `kind`: `structure` (spaCy), `translation`, `phrase_translation`,
  `explanation`. Пишется через `api/db/usage.py:record` из эндпоинтов
  с `get_db_autocommit`; журнал не должен ломать запрос (try/except).
- Токены берутся из `usage` ответа DeepSeek в `api/translate.py`:
  `_chat` возвращает `(content, TokenUsage)`; `TokenUsage` суммируется
  при fallback-переводах по одному. `duration_ms` меряется в эндпоинте
  через `time.perf_counter()` (только реальные LLM-вызовы; для разбора —
  всегда).
- Статистика: `GET /api/account/usage?days=N` → `overall`, `by_kind`,
  `by_model`, `daily`. Хранилище: `GET /api/account/storage` — оценка по
  `pg_column_size(t)` (для аудио — `octet_length(content)`, иначе TOAST
  скрыл бы объём), без индексов. Оба на `get_current_user`.
- Фронт: вкладки «Настройки / Статистика / Хранилище» в
  `AccountSettings.js`, компоненты `UsageStats.js` и `StorageStats.js`
  (таблицы + простые CSS-графики).
- **Белые поля по бокам:** `bootstrap.css` грузится после `App.css` и
  перекрывает `body`; в `index.css` фон задан с `!important`
  (`background-color:#121212!important`).
- **Таблицы в тёмной теме:** `.structure-table` и `.usage-table` имеют
  тёмные ячейки с черезстрочной раскраской (`.nth-child(odd/even)`,
  тёмный фон разной насыщенности) и светлый текст; превью разбора
  (`.structure-preview`) — тёмная карточка как в окне перевода.
- **Настройки разбора сгруппированы**: `.settings-group` для Telegram,
  браузера и модели; в каждой группе свой блок примера (`StructurePreview`).
- **`web_click_select`** (миграция `f7a8b9c0d1e2`) — галочка браузера
  «выделять предложение по клику». Ридер применяет выделение только если
  она включена; значение отдаётся в `/structures` как `click_select`.
- **Диалоги в стиле русской типографики** — галочка браузера
  `web_russian_dialogues` (миграция `q8d9e0f1a2b3`). Когда включена,
  `/api/book/paragraph` и `/api/book/paragraph/structures` прогоняют
  предложения через `api/dialogue_typography.py:to_russian_dialogue`:
  `"Hello," said John.` → `— Hello, — said John.` (английские кавычки
  прямой речи заменяются тире, реплика автора отделяется тире; кавычки
  вне диалогов не трогаются). Разбор spaCy строится уже по
  преобразованному тексту, поэтому смещения групп совпадают с текстом.
  Ридер получает флаг в `/structures` как `russian_dialogues` и переносит
  реплики на новую строку (`\n` перед предложением, начинающимся с `—`).
  В настройках — чекбокс в блоке «Браузер (сайт)».
- **Дерево разбора (`tree`) — только русские подписи** (`_token_role_label`,
  `ROLE_DEFS[*].label` / `DEP_LABELS_RU`), без английских `nsubj`/`mark`.
  `parse_sentence` дополнительно отдаёт `tree_rows` — строки из сегментов
  `{text, role, color}`; сайт раскрашивает слова в дереве по ролям
  (`SentenceStructure.renderTree`), Telegram — плоский `tree` в `<pre>`.
- **Цвета в статистике:** точки в «По типу операции» и «По модели» — из одной
  палитры по `kind`; во вкладке «Хранилище» таблица и гистограмма используют
  одну палитру по категории. Окно перевода закрывается по Esc.
- **Настройки чтения (поля / размер текста)** — только в браузере, хранятся
  в `localStorage` (`readerContentWidth`, `readerFontSize`), поэтому свои на
  каждом устройстве. Кнопки `−/+` стоят **в том же ряду, что и навигация
  по страницам**. Первая группа («Поля») меняет `max-width` элемента
  `<main>` (600–2400 px, шаг 80): больше полей — уже блок, меньше — шире
  (это именно внешние поля от края экрана, а не padding контейнера).
  Значение `<main>` восстанавливается при выходе из ридера.
  Вторая группа («Текст») задаёт `font-size` предложения, окна перевода и
  панели LLM. Кнопки 🔊/🌐/🧠 после предложения масштабируются вместе с текстом
  (inline `fontSize` = выбранный размер, `line-height: 1.5`), чтобы по ним
  можно было попасть пальцем. Чтобы масштаб работал, размеры внутри этих
  блоков — в `em` (`.structure-*`, `.reader-modal-translation`, `.llm-*`),
  а `rem` не использовать.
- **`table_full` в браузере переводит фразы лениво:**
  `/book/paragraph/structures` больше **не** подтягивает переводы фраз
  (отдаёт `phrases` без `translation`). При открытии окна перевода ридер
  отправляет `POST /api/book/sentence/phrase-translations` `{id_sentence,
  phrases}` для одного предложения (кэш + выбранная модель перевода + запись
  `phrase_translation` в usage) и подмешивает ответ в таблицу. В боте по-прежнему
  `_attach_phrase_translations` для всего абзаца (сообщение неизменяемо).
  Пока идёт ленивый перевод фраз, в окне показывается «Перевод фраз…»;
  пустой ответ не кешируется в состоянии, чтобы был повтор при следующем
  открытии. Скобки смысловых групп в браузере — серые
  (`.structure-bracket`, `#8a8f98`), не в цвет роли.
- **Эффекты чтения и подчёркивание по клику** (миграции `h9c0d1e2f3a4` и
  `i0d1e2f3a4b5`, `web_reading_effects`, `web_click_underline` и шесть
  параметров `web_sparkle_*`/`web_hover_*`) — галочки и ползунки в блоке
  «Браузер (сайт)». Значения отдаются в `/structures` как `reading_effects`,
  `click_underline`, `sparkle_count`, `sparkle_interval`, `sparkle_duration`,
  `sparkle_brightness`, `hover_duration`, `hover_brightness` (PUT
  `/settings/structure` клампит диапазоны). Эффекты включают искры на
  случайных словах (`.reader-sparkle`, количество/пауза/длительность из
  настроек; слова внутри паузы разнесены по случайным слотам, поэтому
  не вспыхивают одновременно, а пауза цикла дрожит ±20 %) и плавную
  подсветку слова при
  наведении (`.reading-area.reading-effects .reading-word:hover`).
  Параметры применяются через CSS-переменные на `<html>`:
  `--sparkle-a1/--sparkle-a2`, `--sparkle-duration`,
  `--hover-a1/--hover-a2`, `--hover-duration`; уважается
  `prefers-reduced-motion`. При включённом `click_underline` клик по
  предложению переключает класс `.sentence-clicked`
  (`text-decoration: underline wavy #7ee787`); подчёркнуто может быть
  **только одно предложение** — состояние `underlinedId` (клик по другому
  переносит подчёркивание, повторный клик снимает его). Такая же подсветка
  слов при наведении работает и в окне перевода предложения (`.reader-modal
  .reading-word`), независимо от галочки эффектов. В этой же карточке
  подсвечиваются **слова на изучении** (`study-word`, жёлтый `#fff3cd`):
  `SentenceStructure` принимает `studyMap`, а неструктурированный текст
  рисуется через `renderSentence(..., { glow: true })`.
- Слова оборачиваются в `<span class="reading-word">` только когда эффекты
  включены (кроме окна перевода, где они нужны для подсветки).
- **Озвучка по клику** (миграция `j1e2f3a4b5c6`, `web_click_tts`,
  `web_popup_word_tts`) — две галочки в блоке «Браузер (сайт)»; отдаются в
  `/structures` как `click_tts` и `popup_word_tts`. При `click_tts` клик по
  предложению в ридере вызывает `playSentenceTTS`, а кнопка 🔊 после
  предложения скрывается). При `popup_word_tts` клик по слову
  (`.reading-word`/`.study-word`) в карточке перевода озвучивает всё
  предложение (`handlePopupWordClick`, `stopPropagation` чтобы окно не
  закрылось), а кнопка 🔊 в шапке карточки скрывается.
- **Журналы переходов и поиска** (миграция `o6e7f8a9b0c1`): таблицы
  `tile_click_log` (`tile_id`, `tile_name`, `url`, `created_at`) и
  `search_query_log` (`engine`, `query`, `created_at`), снимки названия/ссылки
  переживают удаление плитки. Запись — `POST /api/activity/tile-click` и
  `POST /api/activity/search` (при выключенном флаге `log_tile_clicks` /
  `log_search_queries` в `user_preferences` возвращают `recorded: false`).
  Ванильный фронт шлёт их с `keepalive` из `home.js` (клик по плитке) и
  `search-bar.js` (поиск). Чтение/очистка — `GET/DELETE /api/account/click-log`
  и `/api/account/search-log` (фильтр `q`, сортировка, гистограмма; для поиска
  ещё фильтр `engine`). Вкладки «Лог переходов» и «Лог запросов» — компонент
  `activity-log.js`, настройки — группа «Журналы активности (сайт)».

## 15. Перевод: DeepSeek и локальный OPUS-MT

- Настройка `user_preferences.translation_model` (миграция `g8b9c0d1e2f3`),
  значения `deepseek` | `opus`, **общая для бота и сайта**. Выбирается на
  `/settings` в блоке «Перевод». По умолчанию `deepseek`.
- Маршрутизация в `api/translate.py`: `translate_sentences(...)` и
  `translate_phrases(...)` принимают `backend`. При `opus` — HTTP-вызов
  локального сервиса (`settings.OPUS_MT_URL`, по умолчанию
  `http://opus-mt:8000`) через `_translate_opus`; токенов нет (usage нули),
  provider `opus`, model `opus-mt-en-ru`. Объяснение всегда DeepSeek.
  Все эндпоинты переводов (веб и Telegram, включая фразы) читают prefs и
  передают backend.
- **Сервис** — `translation_service/`: FastAPI + CTranslate2 (int8) +
  `Helsinki-NLP/opus-mt-en-ru`. Dockerfile в два этапа: на `build`
  ставится torch (CPU), запускается `ct2-transformers-converter` с
  `--copy_files source.spm target.spm`; в runtime — только ctranslate2,
  sentencepiece, модель. CPU, без GPU.
- **Критично:** Marian требует `</s>` в конце исходных токенов. Без него
  модель не останавливается и выдаёт дегенеративные повторы. В `app.py`:
  `src.encode(text, out_type=str) + ["</s>"]`, затем `translate_batch`,
  декодировать `target.spm`.
- Compose: сервис `opus-mt` (образ `language-helper-opus:latest`) в
  dev/remote; у api `OPUS_MT_URL` и `depends_on: opus-mt` (service_started).
  `deploy_remote.sh` собирает и отправляет 4 образа (api, nginx, bot, opus).
- Сборка OPUS-образа долгая (torch + конвертация модели), но слои
  кешируются: при изменении только `app.py` пересборка ~20 с.

## 16. Фронтенд: ванильный — основной, React — легаси

- **Основной фронтенд — `frontend-vanilla/`**: чистый JS (ES-модули) + HTML +
  CSS, без React, jQuery, Redux, Bootstrap и CSS-in-JS. Свой мини-роутер
  (`js/core/router.js`), DOM-хелпер (`js/core/dom.js`), общий API-слой
  (`js/core/api.js`) и auth-store (`js/core/auth.js`). Вся статика раздаётся
  nginx, Node-сборка не нужна.
- **`frontend/` — легаси React**: исходники и старый образ остаются для
  сравнения в DEV, но **на PROD не деплоятся**.
- **PROD**: `deployment/docker-compose.remote.yml` содержит один сервис
  `frontend` (образ `lang-helper-nginx-vanilla:latest`, контейнер
  `lang-helper-nginx`, порт `8443`), который собирается из
  `deployment/Dockerfile_nginx_vanilla` с конфигом
  `deployment/nginx.container.vanilla.conf` (внутри слушает `8444`).
  Тег `lang-helper-nginx:latest` закреплён за легаси React в DEV и на PROD
  не деплоится.
- **`deployment/deploy_remote.sh`** всегда собирает и отправляет именно
  ванильный образ (`Dockerfile_nginx_vanilla`), старый `Dockerfile_nginx` не
  используется.
- **DEV**: основной `frontend` — тоже ванильный (`lang-helper-nginx-vanilla`,
  `https://localhost:8443`); старый React поднимается отдельным сервисом
  `frontend-react` (`https://localhost:8444`).
- Ванильный образ: `deployment/Dockerfile_nginx_vanilla`, тег в DEV
  `lang-helper-nginx-vanilla:latest`; статические файлы копируются как есть
  (`frontend-vanilla/` → `/usr/share/nginx/html/`).
