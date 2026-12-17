# Jodgati

When a machine stops for a missing spare part, the part is often sitting on a shelf a few kilometres away, in another factory's store, a dealer's back room or a repair shop. Jodgati finds it.

- **Identify the part** from what the engineer has: a typed number in English, Hindi or Marathi (`6205 2rs c3 urgent`, `६२०५ बेयरिंग ४ नग`), a vernier reading, a photo of the markings, or a photo on the measuring card.
- **Match by physical spec, not brand.** `6205LLU` and `6205-2RS1` are the same part. `6205DDUCM` is an honest *Equivalent* (NSK CM is treated as C3, verify). Contact vs non-contact seals are a *Close substitute*. Nothing is ever substituted without a person accepting it.
- **Ask likely holders in blind waves.** Exact holders within 15 km first, then equivalents, dealers and further away, then repair shops. One tap to reply. The requester's name is shared only after someone says yes.
- **Hand off in parallel.** Pickup, release approval and the delivery challan start at the same moment.
- **Learn.** Every reply refreshes stock. Requests nobody could fill go to an unmet-demand ledger, the case for a shared spares pool.

Stock comes from whatever the factory already has: an Excel sheet in any layout, a photo of the paper register, or a chat line like `6205 x4, B42 x2`. Rows that can't be read safely go to a review queue, never into stock.

## What's in the repo
| Folder | What |
|---|---|
| `server/` | Python FastAPI server: identification engine, matching, waves, deals, intake, chat engine (en/hi/mr), vision, photo measurement, REST API, Telegram adapter |
| `web/` | React web app: 3-phone live demo with request radar, cluster dashboard, My stores |
| `capture/` | Expo (React Native) Capture app: rule-enforced photos for measure / markings / register, offline outbox, My stores |
| `demo/` | Printable measuring card and synthetic demo photos |

Status and plan: `BUILD_STATUS.md`, `BUILD_PLAN.md`.

## Run it (about 5 minutes)
Needs Python 3.12 with [uv](https://docs.astral.sh/uv/) and Node 22.

```bash
cd server
uv sync
uv run pytest                      # 169 tests, including 142 golden identification cases
cd ../web && npm install && npm run build && cd ../server
uv run uvicorn jodgati.api.main:app --host 0.0.0.0 --port 8765
```
Open http://localhost:8765. The first start seeds a synthetic cluster (18 members, about 418 stock lines). "Reset demo data" re-seeds.

Everything works offline: the web chat simulator stands in for WhatsApp/Telegram, fonts are bundled, and photo reads replay from recorded fixtures.

### Optional
- **Secrets** go in `server/.env` (gitignored): `TELEGRAM_BOT_TOKEN=...`, `ANTHROPIC_API_KEY=...`.
- **Telegram:** with the token set, the bot starts with the server. On each phone, open the bot and send `/start u1` (requester), `/start u2` (neighbour), `/start u4` (dealer).
- **Live photo reading:** needs `ANTHROPIC_API_KEY` (model `claude-opus-5-5`, override with `JODGATI_VISION_MODEL`). Each new photo read is recorded to `server/jodgati/vision/fixtures/` so it replays offline later.
- **Capture app:** `cd capture && npm install && npx expo start`, scan the QR code with Expo Go on an Android phone on the same Wi-Fi, and enter the laptop's address (`http://<laptop-ip>:8765`).
- **Measuring card:** print `demo/measuring-card.png` at actual size and check the bar is 100 mm.

## Demo script
1. First phone (Hindi): `6205 2rs c3 urgent` → confirm → quantity. Round 1 asks the one exact holder within 15 km.
2. Second phone (Marathi): "नाही" (don't have). Round 2 goes out at once: a dealer with NSK `6205DDUCM` sees it marked *Equivalent: NSK CM treated as C3, verify*.
3. Third phone: "Have equivalent" → "Borrow and replace". The requester sees the offer with the reason, and accepts. Pickup, approval and challan start together.
4. Approve, picked up, received, "Line restarted". The requester sees time to part and downtime saved.
5. My stores: upload `demo/demo-register.jpg` as a register photo. Rows parse; "Grease 1 kg" and "6204 zz, 1 set" land in review.
6. Cluster dashboard: median time to first yes, Rs saved, and the parts nobody nearby had.
7. Nights and Sundays: press "Sunday 22:00" and send a request. Plants that run 24x7 are asked first; closed holders get it with an "outside your hours" note.

"Reset demo data" always starts the cluster clock at 11:00 on a working day, so the script behaves the same at any real hour.

All companies, people and stock in the demo are synthetic.

## License
MIT, see [LICENSE](LICENSE). Copyright (c) 2026 Essential Engineers.

Dependencies keep their own licenses: python-telegram-bot is LGPL-3.0 (used as an unmodified library), OpenCV is Apache-2.0, and the IBM Plex fonts installed from npm are under the SIL Open Font License 1.1. The bearing size table in `server/jodgati/ident/tables/` lists its public sources in `SOURCES.md`.
