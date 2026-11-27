#!/usr/bin/env bash
# Stop the local DEV stack.
#
#   bash deployment/dev_down.sh          # stop containers (data volume kept)
#   bash deployment/dev_down.sh --wipe   # stop and delete the dev data volume
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$PROJECT_ROOT"

COMPOSE_FILE="deployment/docker-compose.dev.yml"
ENV_FILE="deployment/.env.dev"

WIPE=0
if [[ "${1:-}" == "--wipe" ]]; then
  WIPE=1
fi

docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" down

if [[ "$WIPE" == "1" ]]; then
  echo "==> Removing dev data volume (lang-helper-dev-pgdata)"
  docker volume rm lang-helper-dev-pgdata 2>/dev/null || true
fi
