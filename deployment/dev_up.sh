#!/usr/bin/env bash
# One-command local DEV stack for Language Helper (WSL).
#
#   bash deployment/dev_up.sh              # start; build images if missing, seed DB if empty
#   bash deployment/dev_up.sh --build      # force rebuild of images
#   bash deployment/dev_up.sh --reseed     # re-import the latest dump (drops existing objects)
#   bash deployment/dev_up.sh --dump FILE  # seed from a specific dump file
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$PROJECT_ROOT"

COMPOSE_FILE="deployment/docker-compose.dev.yml"
ENV_FILE="deployment/.env.dev"
API_IMAGE="language-helper-api:latest"
NGINX_IMAGE="lang-helper-nginx:latest"
NGINX_VANILLA_IMAGE="lang-helper-nginx-vanilla:latest"
BOT_IMAGE="language-helper-bot:latest"
DEFAULT_DUMP_DIR="/mnt/c/Users/Acidos/Backups/LanguageHelper"

BUILD=0
RESEED=0
DUMP_FILE=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --build)  BUILD=1; shift ;;
    --reseed) RESEED=1; shift ;;
    --dump)   DUMP_FILE="${2:-}"; shift 2 ;;
    -h|--help) sed -n '2,7p' "$0"; exit 0 ;;
    *) echo "Unknown option: $1" >&2; exit 1 ;;
  esac
done

if ! command -v docker >/dev/null 2>&1; then
  echo "ERROR: docker not found. Run this inside WSL." >&2
  exit 1
fi

# WSL2 stops the distro when no processes are left, which also stops the Docker
# daemon and takes the whole stack down. Keep one lightweight process alive so
# the stack survives between commands.
if ! pgrep -f "sleep 100000" >/dev/null 2>&1; then
  nohup sleep 100000 >/dev/null 2>&1 &
fi

if ! docker info >/dev/null 2>&1; then
  echo "==> Docker daemon is not running; starting it"
  if ! sudo -n systemctl start docker 2>/dev/null; then
    echo "ERROR: Docker daemon is not running. Start it with: sudo systemctl start docker" >&2
    exit 1
  fi
fi

# shellcheck disable=SC1090
set -a; source "$ENV_FILE"; set +a

compose() { docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" "$@"; }

if [[ "$BUILD" == "1" ]] || ! docker image inspect "$API_IMAGE" >/dev/null 2>&1; then
  echo "==> Building API image ($API_IMAGE)"
  docker build -f deployment/Dockerfile_api -t "$API_IMAGE" .
fi
if [[ "$BUILD" == "1" ]] || ! docker image inspect "$NGINX_IMAGE" >/dev/null 2>&1; then
  echo "==> Building nginx/frontend image ($NGINX_IMAGE)"
  docker build -f deployment/Dockerfile_nginx -t "$NGINX_IMAGE" .
fi
if [[ "$BUILD" == "1" ]] || ! docker image inspect "$NGINX_VANILLA_IMAGE" >/dev/null 2>&1; then
  echo "==> Building nginx/vanilla frontend image ($NGINX_VANILLA_IMAGE)"
  docker build -f deployment/Dockerfile_nginx_vanilla -t "$NGINX_VANILLA_IMAGE" .
fi
if [[ "$BUILD" == "1" ]] || ! docker image inspect "$BOT_IMAGE" >/dev/null 2>&1; then
  echo "==> Building bot image ($BOT_IMAGE)"
  docker build -f deployment/Dockerfile_bot -t "$BOT_IMAGE" .
fi

echo "==> Starting database"
compose up -d db

echo "==> Waiting for database"
ready=0
for _ in $(seq 1 60); do
  if compose exec -T db pg_isready -U "$DB_USER" -h 127.0.0.1 -d "$DB_NAME" >/dev/null 2>&1; then
    ready=1; break
  fi
  sleep 1
done
if [[ "$ready" != "1" ]]; then
  echo "ERROR: database did not become ready" >&2
  compose logs --tail=30 db >&2 || true
  exit 1
fi

TABLE_COUNT="$(compose exec -T db psql -U "$DB_USER" -d "$DB_NAME" -tAc \
  "select count(*) from information_schema.tables where table_schema='public';" | tr -d '[:space:]')"

if [[ "$RESEED" == "1" || "$TABLE_COUNT" == "0" ]]; then
  if [[ -z "$DUMP_FILE" ]]; then
    DUMP_FILE="$(ls -1t "$DEFAULT_DUMP_DIR"/*.dump 2>/dev/null | head -1 || true)"
  fi
  if [[ -z "$DUMP_FILE" || ! -f "$DUMP_FILE" ]]; then
    if [[ "$RESEED" == "1" ]]; then
      echo "ERROR: no dump found in $DEFAULT_DUMP_DIR" >&2
      echo "       Create one with deployment/backup_db.ps1, or pass --dump <path>." >&2
      exit 1
    fi
    echo "==> No dump found; the schema will be created by migrations on API start"
  else
    echo "==> Seeding database from: $DUMP_FILE"
    set +e
    if [[ "$RESEED" == "1" ]]; then
      compose exec -T db pg_restore -U "$DB_USER" -d "$DB_NAME" \
        --no-owner --no-privileges --clean --if-exists < "$DUMP_FILE"
    else
      compose exec -T db pg_restore -U "$DB_USER" -d "$DB_NAME" \
        --no-owner --no-privileges < "$DUMP_FILE"
    fi
    rc=$?
    set -e
    if [[ "$rc" -ne 0 ]]; then
      echo "WARN: pg_restore exited with $rc (warnings are common; review output above)" >&2
    fi
    echo "==> Seed finished"
  fi
else
  echo "==> Database already populated ($TABLE_COUNT tables); skipping seed"
fi

echo "==> Starting api, bot and frontend"
compose up -d api bot frontend frontend-react

echo
echo "==> DEV stack is up:"
echo "    Frontend (vanilla): https://localhost:${DEV_FRONTEND_PORT}"
echo "    Frontend (React legacy): https://localhost:${DEV_FRONTEND_REACT_PORT:-8444}"
echo "    API:      http://localhost:${DEV_API_PORT}/api/me"
echo "    DB:       localhost:${DEV_DB_PORT} (user ${DB_USER}, db ${DB_NAME})"
echo "    Bot:      @${TELEGRAM_BOT_USERNAME} (long polling)"
