#!/usr/bin/env bash
# Generate a new Alembic migration by diffing the models against the DEV database.
#
#   bash deployment/make_migration.sh "add column foo"
#
# Autogenerate runs inside a throwaway container built from the API image and
# attached to the DEV network, so it talks to the DEV database (service `db`).
# The generated file is written straight into api/migrations/versions on the host.
#
# Requires: the DEV stack is up (bash deployment/dev_up.sh) and the API image is
# rebuilt (bash deployment/dev_up.sh --build) so it contains alembic.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$PROJECT_ROOT"

ENV_FILE="deployment/.env.dev"
API_IMAGE="language-helper-api:latest"
NETWORK="lang-helper-dev-net"

MESSAGE="${1:-}"
if [[ -z "$MESSAGE" ]]; then
  echo "Usage: bash deployment/make_migration.sh \"migration message\"" >&2
  exit 1
fi

# shellcheck disable=SC1090
set -a; source "$ENV_FILE"; set +a

if ! docker network inspect "$NETWORK" >/dev/null 2>&1; then
  echo "ERROR: network $NETWORK not found. Start the DEV stack first:" >&2
  echo "       bash deployment/dev_up.sh" >&2
  exit 1
fi

echo "==> Generating migration: $MESSAGE"
docker run --rm \
  --network "$NETWORK" \
  --user "$(id -u):$(id -g)" \
  -e DATABASE_HOST=db \
  -e DATABASE_PORT=5432 \
  -e DATABASE_USER="$DB_USER" \
  -e DATABASE_PASSWORD="$DB_PASSWORD" \
  -e DATABASE_NAME="$DB_NAME" \
  -v "$PROJECT_ROOT/api/migrations:/app/api/migrations" \
  --entrypoint alembic \
  "$API_IMAGE" \
  revision --autogenerate -m "$MESSAGE"

echo
echo "==> Review the generated file in api/migrations/versions/ before committing."
echo "    Apply it with: bash deployment/dev_up.sh   (migrations run on API start)"
