#!/bin/sh
set -eu
umask 077
cd "$(dirname "$0")"
if [ ! -f server/static/index.html ] || [ -n "$(find web/src web/public web/index.html web/vite.config.ts web/package-lock.json -newer server/static/index.html | head -1)" ]; then
  (cd web && { test -x node_modules/.bin/vite || npm ci; } && npm run build)
fi
cd server
if [ ! -x .venv/bin/python ]; then
  uv sync --frozen
fi
exec .venv/bin/python -m uvicorn jodgati.api.main:app --host 127.0.0.1 --no-proxy-headers --port "${PORT:-8765}"
