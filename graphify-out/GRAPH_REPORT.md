# Graph Report - Jodgati (0a5b3ea)  (2026-12-17)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 807 nodes · 2437 edges · 31 communities (23 shown, 5 thin omitted)
- Extraction: 89% EXTRACTED · 11% INFERRED · 0% AMBIGUOUS · INFERRED: 261 edges (avg confidence: 0.95)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- Community 0
- Community 1
- Community 2
- Community 3
- Community 4
- Community 5
- Community 6
- Community 7
- Community 8
- Community 9
- Community 10
- Community 11
- Community 12
- Community 13
- Community 14
- Community 15
- Community 16
- Community 17
- Community 18
- Community 19
- Community 20
- Community 21
- Community 22
- Community 23
- Community 24
- Community 25
- Community 26
- Community 27

## God Nodes (most connected - your core abstractions)
1. `User` - 65 edges
2. `now()` - 50 edges
3. `Request` - 49 edges
4. `Member` - 47 edges
5. `Spec` - 43 edges
6. `db()` - 41 edges
7. `log()` - 34 edges
8. `identify()` - 34 edges
9. `Stock` - 32 edges
10. `Broadcast` - 32 edges

## Surprising Connections (you probably didn't know these)
- `_user_for_chat()` --uses--> `User`  [INFERRED]
  server/jodgati/adapters/telegram.py → server/jodgati/core/models.py
- `_pending()` --uses--> `Outbox`  [INFERRED]
  server/jodgati/adapters/telegram.py → server/jodgati/core/models.py
- `_pending()` --uses--> `User`  [INFERRED]
  server/jodgati/adapters/telegram.py → server/jodgati/core/models.py
- `_mark()` --uses--> `Outbox`  [INFERRED]
  server/jodgati/adapters/telegram.py → server/jodgati/core/models.py
- `describe()` --uses--> `Member`  [INFERRED]
  server/jodgati/api/accounts.py → server/jodgati/core/models.py

## Import Cycles
- None detected.

## Communities (31 total, 5 thin omitted)

### Community 0 - "Community 0"
Cohesion: 0.07
Nodes (104): Exception, _new_user(), _on_start(), Unknown chat: create a user with no member; the engine starts the join flow…, _active_request(), _aliases(), _ask_urgency_or_create(), _confirm() (+96 more)

### Community 1 - "Community 1"
Cohesion: 0.06
Nodes (101): exception_handler, patch, check_member(), check_user(), accept(), AcceptIn, admin_seed(), Approval (+93 more)

### Community 2 - "Community 2"
Cohesion: 0.06
Nodes (65): Enum, _learn_alias(), ID-13: store confirmed raw text -> spec only when the raw text did not parse on…, alias_key(), _blank(), _cand(), Candidate, identify() (+57 more)

### Community 3 - "Community 3"
Cohesion: 0.05
Nodes (67): App(), Screen, Setup(), find(), Stores(), styles, dependencies, expo (+59 more)

### Community 4 - "Community 4"
Cohesion: 0.07
Nodes (61): FastAPI, field_validator, Response, authorize(), The public web service only exposes account and marketplace operations., areas(), change_password(), ChangePassword (+53 more)

### Community 5 - "Community 5"
Cohesion: 0.09
Nodes (43): category_members(), drive_minutes(), find_matches(), freshness(), haversine_km(), is_open(), Match, datetime (+35 more)

### Community 6 - "Community 6"
Cohesion: 0.10
Nodes (32): _aliases(), _cell(), describe(), fix_review_item(), guess_mapping(), _header_score(), merge(), parse_chat() (+24 more)

### Community 7 - "Community 7"
Cohesion: 0.10
Nodes (30): DeclarativeBase, Random, _db(), _deliver_loop(), _inbound(), _mark(), _on_callback(), _on_photo() (+22 more)

### Community 8 - "Community 8"
Cohesion: 0.07
Nodes (28): @fontsource/ibm-plex-sans, @fontsource/ibm-plex-sans-condensed, @fontsource/ibm-plex-sans-devanagari, react-dom, @types/react-dom, vite, @vitejs/plugin-react, dependencies (+20 more)

### Community 9 - "Community 9"
Cohesion: 0.12
Nodes (20): Account(), Approvals(), Candidate, SupplierStatus(), App(), signedIn(), pages, Session (+12 more)

### Community 10 - "Community 10"
Cohesion: 0.10
Nodes (20): backgroundColor, backgroundImage, foregroundImage, monochromeImage, adaptiveIcon, package, predictiveBackGestureEnabled, expo (+12 more)

### Community 11 - "Community 11"
Cohesion: 0.22
Nodes (17): ndarray, bearing_table(), card_image(), _detector(), measure_image(), measure_photo(), Photo measurement on the Jodgati ArUco card (SRS ID-11, CA-5). Card: 180 x 180…, Printable card (300 dpi by default). Includes a 100 mm bar to check print scale. (+9 more)

### Community 12 - "Community 12"
Cohesion: 0.18
Nodes (16): simDay(), Demo(), advance(), jump(), loadReq(), loadStatic(), reset(), EVENT_TEXT (+8 more)

### Community 13 - "Community 13"
Cohesion: 0.24
Nodes (15): get(), simDate(), simTime(), Inbox(), Live(), action(), reset(), Offer() (+7 more)

### Community 14 - "Community 14"
Cohesion: 0.27
Nodes (14): set_clock(), advance(), ist(), next_sunday_night(), datetime, Simulated clock (SRS AD-3, BC-10). now() = real time + offset, optionally sped…, Change speed without a jump: fold elapsed sped-up time into the offset., Cluster local time (naive IST) for a naive-UTC instant. (+6 more)

### Community 15 - "Community 15"
Cohesion: 0.25
Nodes (15): post(), Pickup(), Reply(), reply(), Search(), measure(), run(), submit() (+7 more)

### Community 16 - "Community 16"
Cohesion: 0.21
Nodes (10): ApiError, failure(), patch(), postForm(), Item, LANGS, Persona, FAMILIES (+2 more)

### Community 17 - "Community 17"
Cohesion: 0.17
Nodes (11): 1. Stack (decided), 2. Repo layout, 3. Day plan (builder: Claude; field items: team), 4. Team tasks (people, not code), 5. Cut order (cut from the top when behind), 6. Rules while building, Fri 18: the show, Jodgati build plan (16 to 19 Dec 2026) (+3 more)

### Community 18 - "Community 18"
Cohesion: 0.18
Nodes (9): Build status, How to run (dev), Open items, Requirement detail, Development checks, First accounts and pickup, Jodgati, Maps and deployment (+1 more)

### Community 19 - "Community 19"
Cohesion: 0.47
Nodes (5): Dashboard(), FAMILY, pct(), rupees(), TYPE_LABEL

### Community 20 - "Community 20"
Cohesion: 0.40
Nodes (4): compilerOptions, strict, extends, expo/tsconfig.base

### Community 21 - "Community 21"
Cohesion: 0.60
Nodes (5): Phone(), load(), send(), sendPhoto(), switchLang()

### Community 22 - "Community 22"
Cohesion: 0.50
Nodes (3): dgbb.csv (single-row deep groove ball bearings, d x D x B in mm), Seals and belts, Table sources

## Knowledge Gaps
- **116 isolated node(s):** `Screen`, `styles`, `name`, `slug`, `version` (+111 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 229 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **5 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `User` connect `Community 0` to `Community 1`, `Community 4`, `Community 5`, `Community 7`?**
  _High betweenness centrality (0.034) - this node is a cross-community bridge._
- **Why does `identify()` connect `Community 2` to `Community 0`, `Community 1`, `Community 6`, `Community 7`?**
  _High betweenness centrality (0.024) - this node is a cross-community bridge._
- **Why does `Member` connect `Community 1` to `Community 0`, `Community 4`, `Community 5`, `Community 6`, `Community 7`?**
  _High betweenness centrality (0.023) - this node is a cross-community bridge._
- **Are the 50 inferred relationships involving `User` (e.g. with `_on_start()` and `_pending()`) actually correct?**
  _`User` has 50 INFERRED edges - model-reasoned connections that need verification._
- **Are the 31 inferred relationships involving `Request` (e.g. with `broadcast_reply()` and `dashboard_metrics()`) actually correct?**
  _`Request` has 31 INFERRED edges - model-reasoned connections that need verification._
- **Are the 32 inferred relationships involving `Member` (e.g. with `describe()` and `register()`) actually correct?**
  _`Member` has 32 INFERRED edges - model-reasoned connections that need verification._
- **Are the 23 inferred relationships involving `Spec` (e.g. with `dashboard_metrics()` and `_on_button()`) actually correct?**
  _`Spec` has 23 INFERRED edges - model-reasoned connections that need verification._