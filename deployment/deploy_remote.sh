#!/usr/bin/env bash
# Build images locally (WSL), ship them to the remote host and (re)start the stack.
#
# Usage: bash deployment/deploy_remote.sh
# Overridable via env: SSH_KEY, SSH_HOST, REMOTE_DIR, API_IMAGE, NGINX_IMAGE, MKCERT_BIN
set -euo pipefail

SSH_KEY="${SSH_KEY:-$HOME/.ssh/lang_helper_key}"
SSH_HOST="${SSH_HOST:-acidos@192.168.0.19}"
REMOTE_DIR="${REMOTE_DIR:-/home/acidos/lang-helper}"
API_IMAGE="${API_IMAGE:-language-helper-api:latest}"
NGINX_IMAGE="${NGINX_IMAGE:-lang-helper-nginx-vanilla:latest}"
BOT_IMAGE="${BOT_IMAGE:-language-helper-bot:latest}"
OPUS_IMAGE="${OPUS_IMAGE:-language-helper-opus:latest}"
MKCERT_BIN="${MKCERT_BIN:-/mnt/c/ProgramData/chocolatey/bin/mkcert.exe}"
CERT_HOSTS="${CERT_HOSTS:-192.168.0.19 localhost 127.0.0.1 ::1}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$PROJECT_ROOT"

SSH_OPTS=(-i "$SSH_KEY" -o StrictHostKeyChecking=no)

# --- TLS certificate (baked into the nginx image) ---
if [[ ! -f deployment/certs/server.pem || ! -f deployment/certs/server-key.pem ]]; then
  echo "==> Generating TLS certificate for: $CERT_HOSTS"
  mkdir -p deployment/certs
  if [[ -x "$MKCERT_BIN" ]]; then
    CERT_DIR_WIN="$(wslpath -w "$PROJECT_ROOT/deployment/certs")"
    "$MKCERT_BIN" \
      -cert-file "${CERT_DIR_WIN}\\server.pem" \
      -key-file "${CERT_DIR_WIN}\\server-key.pem" \
      $CERT_HOSTS
  else
    echo "    mkcert not found, falling back to a self-signed certificate"
    openssl req -x509 -newkey rsa:2048 -nodes -days 825 \
      -keyout deployment/certs/server-key.pem \
      -out deployment/certs/server.pem \
      -subj "/CN=192.168.0.19" \
      -addext "subjectAltName=IP:192.168.0.19,DNS:localhost,IP:127.0.0.1"
  fi
fi

echo "==> [1/8] Building API image ($API_IMAGE)"
docker build -f deployment/Dockerfile_api -t "$API_IMAGE" .

echo "==> [2/8] Building nginx/vanilla frontend image ($NGINX_IMAGE)"
docker build -f deployment/Dockerfile_nginx_vanilla -t "$NGINX_IMAGE" .

echo "==> [3/8] Building bot image ($BOT_IMAGE)"
docker build -f deployment/Dockerfile_bot -t "$BOT_IMAGE" .

echo "==> [4/8] Building opus-mt image ($OPUS_IMAGE)"
docker build -f translation_service/Dockerfile -t "$OPUS_IMAGE" .

echo "==> [5/8] Preparing remote directories"
ssh "${SSH_OPTS[@]}" "$SSH_HOST" "mkdir -p '$REMOTE_DIR/pgdata' '$REMOTE_DIR/pgsock'"

echo "==> [6/8] Transferring images"
docker save "$API_IMAGE" "$NGINX_IMAGE" "$BOT_IMAGE" "$OPUS_IMAGE" | gzip -1 | \
  ssh "${SSH_OPTS[@]}" "$SSH_HOST" "gunzip | docker load"

echo "==> [7/8] Transferring compose files"
scp "${SSH_OPTS[@]}" deployment/docker-compose.remote.yml "$SSH_HOST:$REMOTE_DIR/docker-compose.yml"
scp "${SSH_OPTS[@]}" deployment/.env.remote "$SSH_HOST:$REMOTE_DIR/.env"

echo "==> [8/8] Starting stack"
ssh "${SSH_OPTS[@]}" "$SSH_HOST" "cd '$REMOTE_DIR' && docker compose up -d"

echo "==> Done. Open https://192.168.0.19:8443"
