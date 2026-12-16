# PartNear

Find a needed spare part held by a nearby factory, dealer or repair shop in an industrial cluster, without anyone typing their stock into a new system first.

- Identify the part from text in English, Hindi or Marathi, a vernier reading, or a photo.
- Match by physical spec (not brand), with honest tiers: Exact, Equivalent, Close.
- Ask likely holders in blind waves; one tap to reply.
- Track the hand-off and record downtime saved.

Status: see `BUILD_STATUS.md`. Plan: `BUILD_PLAN.md`.

## Server
```bash
cd server
uv sync
uv run pytest
```
