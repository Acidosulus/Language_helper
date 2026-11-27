#!/usr/bin/env bash
# Container entrypoint: apply migrations, then start the given command.
#
# Set RUN_MIGRATIONS=0 to skip migrations (e.g. when they are applied by a
# separate release job).
set -euo pipefail

if [[ "${RUN_MIGRATIONS:-1}" == "1" ]]; then
  echo "==> Applying database migrations"
  python migrate.py
else
  echo "==> Skipping database migrations (RUN_MIGRATIONS=${RUN_MIGRATIONS})"
fi

exec "$@"
