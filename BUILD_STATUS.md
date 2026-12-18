# Build status

For the current accounts service and its limitations, see [README.md](README.md). The historical milestones below describe the earlier prototype.

17 Dec: `manage.py seed-rehearsal` (synthetic approved businesses through the real accounts path, cluster mix from MPCB data) and `record-demo.sh` (automatic captioned side-by-side recording). OSM centres for Hingna and Butibori.
17 Dec: three-phone demo back behind `JODGATI_DEMO=1` (`./run-demo.sh`): no logins, localhost only, separate `jodgati-sim.db`. Seed phone numbers changed to undialable `+91 00000 ...`.
17 Dec: network map moved from Google Static Maps to a static OpenStreetMap picture with browser-drawn markers (`scripts/osm_basemap.py`). No key, no runtime map calls.
17 Dec: dashboard redesigned (square sheet, muted palette validated for colour blindness): weekly outcomes chart with hover and table view, fill rate by family, greyscale OSM map of members per area, area table, unmet demand, empty states and plurals.
18 Dec: Capture app fixed for the accounts service (it got 401 then 403). It signs in with email and passphrase and sends the session as a bearer token. Markings, measure and register-photo routes now run in the accounts app, bound to the signed-in user, with role checks and a rate limit. An expired session keeps queued photos. The "Ask nearby" chat hand-off shows only in the demo.
18 Dec: vision calls can go through OpenRouter (`OPENROUTER_API_KEY`, model `anthropic/claude-opus-5.5`, fallback `anthropic/claude-sonnet-5.5`); the Anthropic route is unchanged. Live reads still need `AI_MODE=live`.

Updated with every commit. IDs refer to the SRS (kept outside this repo). Plan: `BUILD_PLAN.md`.

Legend: DONE (verified), WIP, TODO, CUT.

| Milestone | Status | Verified by |
|---|---|---|
| M0 Repo, uv project, pytest | DONE | `uv run pytest` |
| M1 Identification engine (ID-1 to ID-9, ID-13), tables with sources | DONE | 142 golden tests pass (`server/tests/test_golden_ident.py`) |
| M2 Data model, event log, sim clock, seed | DONE | `seed.py`: 18 synthetic members, 418 stock lines, 28 history requests |
| M3 Intake: chat line, Excel/CSV mapper, merge, units, review queue | DONE | `tests/test_intake.py`, `test_stock_by_chat` |
| M4 Matching, ranking, waves, requests, deals, hand-off | DONE | `tests/test_flow.py` (full journey, waves on clock, idempotency) |
| M5 Conversation engine (en/hi/mr), vernier route | DONE | 165 string keys; Hindi/Marathi need native review (LO-4) |
| M6 Web chat simulator + REST API | DONE | 3-phone live demo with request radar, timeline and hand-off tracks; checked by headless screenshots |
| M7 Telegram adapter | WIP | written on python-telegram-bot 22.8 long polling; imports verified; needs a BotFather token for a live test. Link a phone with `/start u<user_id>` |
| M8 Dashboard, My stores | DONE (web) | dashboard (AN-1 to AN-6, member map), My stores with upload preview, review queue, confirm all |
| M9 Vision (markings, register) + fixtures | DONE | `tests/test_vision.py`; Claude `claude-opus-5-5` with server-side refusal fallback, effort low, JSON schema output; live calls need ANTHROPIC_API_KEY, otherwise fixtures only |
| M10 Capture app (Expo SDK 58) | DONE (not yet on a device) | typecheck clean, Android bundle exports, expo-doctor 20/20. Modes, level bubble, level-gated shutter, auto-capture, offline outbox, review, My stores, en/hi/mr |
| M11 E2E test, README | DONE (server + web) | full journey driven through the live API and checked by screenshots; device and live Telegram not yet tested |
| M12 Photo measurement (P1) | DONE (synthetic) | `tests/test_measure.py` on rendered photos: ArUco homography, bore and OD fit, height correction, retake reasons. Real-bearing accuracy (VR-3) not measured yet |

## Requirement detail
| ID | Status | Notes |
|---|---|---|
| ID-1 normalise (Devanagari digits, Hinglish, Roman Marathi, brands, qty, urgency) | DONE | `jodgati/ident/normalise.py` |
| ID-2 deep groove ball bearings 60/62/63/68/69, suffix families, clearance | DONE | 64-row table, 2 sources (`ident/tables/SOURCES.md`) |
| ID-3 oil seals | DONE | |
| ID-4 V-belts A/B/C | DONE | |
| ID-5 chain ISO/ANSI as CLOSE | DONE | |
| ID-6 never guess, ask a question | DONE | question codes: what_part, unknown_designation, bearing_or_seal, confirm_seal, ask_width, which_part |
| ID-7 tiers with reason codes | DONE | `jodgati/ident/spec.py` |
| ID-8, ID-9 vernier snap | DONE (engine) | bot flow in M5 |
| ID-13 alias lookup | DONE (engine) | persistence in M2 |

| MA-1 to MA-3 matching, ranking, dealers by category | DONE | `core/matching.py` |
| BC-1 to BC-5, BC-8 to BC-10 waves, blind alerts, idempotent replies | DONE | `core/flow.py` |
| BC-6 nights and Sundays: open/24x7 members first, off-hours note | DONE | `test_sunday_night_asks_24x7_plants_first`; demo button 'Sunday 22:00' |
| RQ-1 to RQ-6 request lifecycle, Rs saved | DONE | Rs saved counts line-down requests only |
| DL-1 to DL-4, DL-6 reveal, sell/borrow, parallel hand-off, acceptance log | DONE | |
| ST-1 to ST-6 intake | DONE (server) | upload UI in M8 |
| ON-1, ON-7 language pick, terms | DONE | |
| ON-2 join by chat (name, type, area) | DONE | new Telegram chats start here automatically |
| ON-3 association vouch | DONE | dashboard 'Verify member'; trust 0.5 to 0.8 |
| AD-1, AD-3 seed, simulated clock | DONE | AD-2 reset = re-run seed |

| AN-1 to AN-6 dashboard | DONE | AN-5 map is an offline SVG, no tiles |
| ST-7, ST-9 My stores (web) | DONE | stale lines shown as "may have" |

| ID-10 marking read through the canonical check | DONE | model only transcribes; engine decides |
| ST-2 register photo to rows, review queue | DONE | |
| AD-4 fixture mode | DONE | live responses are recorded to `vision/fixtures/`; demo photos in `demo/` are synthetic |

| CA-1 to CA-4, CA-6 to CA-8, CA-10 | DONE (code) | VR-6 device test pending |
| CA-9 APK | TODO | `npx eas-cli@latest build -p android --profile preview` needs an Expo account; no local Android SDK on this laptop |

## How to run (dev)
- Server: `cd server && uv run uvicorn jodgati.api.main:app --port 8765` (port 8000 is taken on the build laptop)
- Web dev: `cd web && npm install && npm run dev` (proxies /api to 8765), or `npm run build` to serve from the server at http://localhost:8765

## Open items
- Run the Capture app in Expo Go on a real Android phone over USB (`adb reverse tcp:8765 tcp:8765`, server address `http://127.0.0.1:8765`). Not yet done on a device.
- APK: an http server address needs cleartext traffic allowed in a release build (expo-build-properties); Expo Go is fine as is.
- VR-3: print `demo/measuring-card.png` at actual size (check the 100 mm bar), photograph 10 to 15 real bearings from about 30 cm, 3 shots each, and record mean/max ID and OD error. Quote only those numbers.
- Replace `demo/demo-register.jpg` with a real register photo (written consent), then run it once online to record a fixture.
- Hindi and Marathi strings: generated from `server/scripts/gen_i18n.py`; need native-speaker review.
- 6208 width: igus 18 mm vs Bearingworks 15 mm. Using 18; verify against a manufacturer catalogue.
