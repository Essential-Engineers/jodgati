#!/bin/sh
# Record the demo video: fresh synthetic rehearsal data, buyer and dealer side by side.
# Output: recordings/jodgati-demo-<time>.mp4. Needs ffmpeg. Does not touch the accounts database.
set -eu
cd "$(dirname "$0")"
ROOT=$(pwd)
STAMP=$(date +%Y%m%d-%H%M%S)
DATA="$ROOT/server/data/rehearsal-$STAMP"
PORT="${PORT:-8766}"
mkdir -p "$DATA" recordings
(cd web && { test -x node_modules/.bin/vite || npm ci; } && npm run build >/dev/null)
cd server
test -x .venv/bin/python || uv sync --frozen
JODGATI_DATA="$DATA" .venv/bin/python -m jodgati.manage seed-rehearsal
JODGATI_DATA="$DATA" .venv/bin/python -m uvicorn jodgati.api.main:app --host 127.0.0.1 --port "$PORT" --log-level warning &
SERVER=$!
trap 'kill $SERVER 2>/dev/null || true' EXIT INT TERM
i=0; until curl -sf "http://127.0.0.1:$PORT/api/health" >/dev/null; do i=$((i+1)); [ $i -gt 40 ] && exit 1; sleep 0.5; done
cd "$ROOT/web"
node scripts/record-demo.mjs "$DATA/rehearsal-logins.txt" "$ROOT/recordings/jodgati-demo-$STAMP.mp4" "http://127.0.0.1:$PORT"
echo "Rehearsal data kept in $DATA (sign in with the logins in rehearsal-logins.txt)."
