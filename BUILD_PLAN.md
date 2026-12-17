# Yantrasetu build plan (16 to 19 Dec 2026)

Replaces the 13 Dec plan in `../partnear-research.md` section 11, which assumed work started Sunday. Requirement IDs (ID-2, BC-1...) refer to `../SRS.md`. Live status is in `BUILD_STATUS.md`.

**Hard deadline:** Sat 19 Dec, 5 PM. **Target submit:** Fri 18 Dec evening. **Feature freeze:** Fri 18 Dec, 2 PM.

## 1. Stack (decided)
| Part | Choice | Why |
|---|---|---|
| Server | Python 3.12, FastAPI, SQLAlchemy 2, SQLite (Postgres via `DATABASE_URL`), uv | OpenCV is mature in Python. One ORM for both DBs (NF-12) |
| Identification | Pure functions plus CSV tables with `source_refs` per row | Fully unit-testable (NF-9) |
| Chat | One channel-neutral conversation engine. Adapters: web chat simulator (offline, always works), Telegram (long polling, no public URL needed), WhatsApp later | Offline demo is never-cut. Telegram cannot run offline |
| Web | Vite + React + TypeScript, built and served by FastAPI | Team knows React. One process to run at the demo |
| Capture app | Expo (React Native), expo-camera + expo-sensors, run in Expo Go for the demo | No Android build SDK on this machine. APK via EAS or a local SDK on Friday |
| Vision LLM | Claude via the Anthropic SDK, with fixture mode keyed by input hash | Demo works with networking off (AD-4) |
| Measurement | OpenCV ArUco (P1) | Only if Thursday ends green |

## 2. Repo layout
```
app/
  BUILD_PLAN.md  BUILD_STATUS.md  README.md
  server/yantrasetu/
    ident/      normalise, bearings, seals, belts, engine, tables/*.csv
    intake/     chat line, Excel mapper, register photo
    core/       models, db, clock, matching, waves, requests, deals, events
    convo/      channel-neutral bot engine, i18n/{en,hi,mr}.json
    adapters/   telegram
    vision/     LLM client + fixtures
    measure/    ArUco card + measurement (P1)
    api/        FastAPI app and routes
    seed.py
  server/tests/  golden parser tests (VR-1), ranking/wave tests (VR-2), e2e (VR-4)
  web/           dashboard, chat simulator (3 phone panes), My stores, upload
  capture/       Expo app
```

## 3. Day plan (builder: Claude; field items: team)
### Wed 16: the heart
- M0. Repo, local git identity, uv project, lint, pytest. 
- M1. Part tables from published sources (DGBB 60xx/62xx/63xx cross-checked against 2 sources, oil seal sizes, classical V-belt sections). Normaliser (Devanagari digits, Hinglish and Roman Marathi trade words, brand words, quantities, urgency). Bearing, seal and belt parsers. Tier rules. **Golden tests, at least 80, 100% pass (VR-1).**
- M2. Data model (SRS 4.1), event log, simulated clock, seed script with synthetic names (DR-1).
- M3. Intake: chat line (ST-3), Excel/CSV mapper with preview and commit (ST-1), merge and units (ST-4, ST-5).

### Thu 17: the loop
- M4. Matching and ranking (MA-1 to MA-3), waves on the simulated clock (BC-1 to BC-4, BC-10), idempotent replies (BC-8, BC-9), request and deal state machines (RQ-*, DL-1 to DL-4, DL-6), unmet demand.
- M5. Conversation engine (en/hi/mr): need a part, confirm spec, holder reply, deal, hand-off, close; vernier route (ID-8, ID-9); add stock by chat.
- M6. Web chat simulator with 3 phone panes plus a clock control. REST API (SRS 5.2).
- M7. Telegram adapter on the same engine.

### Fri 18: the show
- M8. Dashboard (AN-1 to AN-4, AN-6), map (AN-5 if time). My stores (ST-7, ST-9).
- M9. Vision: marking read and register extraction through the canonical check (ID-10, ST-2), fixture mode (AD-4).
- M10. Capture app: modes, level bubble, high-res capture, offline outbox, review screen, My stores (CA-1, CA-2, CA-4, CA-6 to CA-8, CA-10).
- M11. End-to-end test (VR-4) online and offline. README with setup in under 10 min. Freeze at 2 PM, then fixes only.
- M12 (P1, only if M1 to M9 are green). ArUco card generator plus photo measurement (ID-11).

### Sat 19: buffer only. Submit before noon if not done Friday.

## 4. Team tasks (people, not code)
| Needed by | Task |
|---|---|
| Wed | Telegram bot token from BotFather. Anthropic API key in a local `.env` (never committed) |
| Thu | Native-speaker review of `hi.json` and `mr.json` (LO-4) |
| Thu | 2 or 3 calls to engineers and dealers. Ask for one register photo with written consent |
| Fri AM | Print the ArUco card, photograph 10 to 15 bearings (only if M12 starts) |
| Fri PM | Record the backup demo video. Pitch rehearsal |
| Fri PM | Check the submission platform requirements (repo link, video, APK?) |

## 5. Cut order (cut from the top when behind)
1. Photo measurement M12 (keep the vernier route).
2. Map on the dashboard.
3. Borrow ledger (keep Sell).
4. Telegram adapter (the web chat simulator carries the demo).
5. Capture app native build (keep Expo Go).

**Never cut:** golden parser tests, the human confirmation step, the offline demo mode, the blind broadcast.

## 6. Rules while building
- No brief wording in the repo, README or commits (confidentiality).
- Synthetic names only in seed data. No MPCB contact details anywhere.
- No secrets in the repo. `.env` is gitignored.
- Commits: local identity `dipankarchettri`, no AI attribution lines.
- Every commit updates `BUILD_STATUS.md`.
