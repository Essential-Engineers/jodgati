# Build status

Updated with every commit. IDs refer to the SRS (kept outside this repo). Plan: `BUILD_PLAN.md`.

Legend: DONE (verified), WIP, TODO, CUT.

| Milestone | Status | Verified by |
|---|---|---|
| M0 Repo, uv project, pytest | DONE | `uv run pytest` |
| M1 Identification engine (ID-1 to ID-9, ID-13), tables with sources | DONE | 142 golden tests pass (`server/tests/test_golden_ident.py`) |
| M2 Data model, event log, sim clock, seed | TODO | |
| M3 Intake: chat line, Excel mapper | TODO | |
| M4 Matching, ranking, waves, requests, deals | TODO | |
| M5 Conversation engine (en/hi/mr), vernier route | TODO | |
| M6 Web chat simulator + REST API | TODO | |
| M7 Telegram adapter | TODO | |
| M8 Dashboard, My stores | TODO | |
| M9 Vision (markings, register) + fixtures | TODO | |
| M10 Capture app (Expo) | TODO | |
| M11 E2E test, README | TODO | |
| M12 Photo measurement (P1) | TODO | |

## Requirement detail
| ID | Status | Notes |
|---|---|---|
| ID-1 normalise (Devanagari digits, Hinglish, Roman Marathi, brands, qty, urgency) | DONE | `partnear/ident/normalise.py` |
| ID-2 deep groove ball bearings 60/62/63/68/69, suffix families, clearance | DONE | 64-row table, 2 sources (`ident/tables/SOURCES.md`) |
| ID-3 oil seals | DONE | |
| ID-4 V-belts A/B/C | DONE | |
| ID-5 chain ISO/ANSI as CLOSE | DONE | |
| ID-6 never guess, ask a question | DONE | question codes: what_part, unknown_designation, bearing_or_seal, confirm_seal, ask_width, which_part |
| ID-7 tiers with reason codes | DONE | `partnear/ident/spec.py` |
| ID-8, ID-9 vernier snap | DONE (engine) | bot flow in M5 |
| ID-13 alias lookup | DONE (engine) | persistence in M2 |

## Open items
- 6208 width: igus 18 mm vs Bearingworks 15 mm. Using 18; verify against a manufacturer catalogue.
