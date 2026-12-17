#!/bin/sh
# Local three-phone demo (simulator, Hindi/Marathi chat, photo and night routing).
# No logins: one operator drives every persona. Uses its own synthetic database in
# server/data/demo and binds to localhost only. The accounts service is ./run.sh.
cd "$(dirname "$0")"
export JODGATI_DEMO=1 JODGATI_DATA=data/demo APP_ORIGIN=
export DATABASE_URL="sqlite:///$(pwd)/server/data/demo/jodgati-sim.db"
exec ./run.sh
