#!/usr/bin/env bash
# Copy data from the existing PostgreSQL (source) into the containerised DB on the remote host.
#
# Run AFTER deployment/deploy_remote.sh (the `db` container must be up).
# Usage: bash deployment/migrate_db.sh
set -euo pipefail

SSH_KEY="${SSH_KEY:-$HOME/.ssh/lang_helper_key}"
SSH_HOST="${SSH_HOST:-acidos@192.168.0.19}"
REMOTE_DIR="${REMOTE_DIR:-/home/acidos/lang-helper}"

SRC_HOST="${SRC_HOST:-192.168.0.60}"
SRC_PORT="${SRC_PORT:-5432}"
SRC_USER="${SRC_USER:-postgres}"
SRC_PASSWORD="${SRC_PASSWORD:-123}"
SRC_DB="${SRC_DB:-language}"

DST_USER="${DST_USER:-postgres}"
DST_DB="${DST_DB:-language}"

SSH_OPTS=(-i "$SSH_KEY" -o StrictHostKeyChecking=no)

echo "==> Dumping '$SRC_DB' from $SRC_HOST and restoring into the 'db' container"
ssh "${SSH_OPTS[@]}" "$SSH_HOST" bash -s <<EOS
set -euo pipefail
cd '$REMOTE_DIR'
docker run --rm -e PGPASSWORD='$SRC_PASSWORD' postgres:18-alpine \
  pg_dump -h '$SRC_HOST' -p '$SRC_PORT' -U '$SRC_USER' -d '$SRC_DB' \
  --no-owner --no-privileges --clean --if-exists \
  | docker compose exec -T db psql -U '$DST_USER' -d '$DST_DB' -v ON_ERROR_STOP=1 -q
EOS

echo "==> Verifying row counts"
ssh "${SSH_OPTS[@]}" "$SSH_HOST" "cd '$REMOTE_DIR' && docker compose exec -T db psql -U '$DST_USER' -d '$DST_DB' -tAc \"select 'users', count(*) from users union all select 'syllables', count(*) from syllables union all select 'books', count(*) from books union all select 'phrases', count(*) from phrases;\""
