# Jodgati

Jodgati connects businesses in the Nagpur industrial cluster. Create an account, list stock privately, request a replacement part and arrange pickup once a supplier confirms availability.

## Live demo

**https://dede-semeiologic-supermodestly.ngrok-free.dev**

On the first visit, ngrok shows a warning page. Choose **Visit Site**. The sign-in page lists the demo accounts and their shared password. Choose an account to fill the form. All businesses and stock are synthetic.

1. Sign in as `buyer@example.org`. In **Find a part**, enter `6205-2RS1 C3`, turn on **Line stopped** and confirm.
2. In a private window, sign in as `dealer@example.org`. Open **Supplier inbox** and reply.
3. As the buyer, reserve the offer. The pickup address and a six-digit code appear. The dealer verifies the code to complete the pickup.

`reviewer@example.org` opens **Review** for approvals and the dashboard. The Capture phone app in `capture/` reads part markings from photos and registers stock. It runs in Expo Go and is shown in the demo video. It is not hosted publicly.

## Finding a replacement

Choose the same part type in **Find a part** and **Inventory**. For spreadsheets or auto-detection, enter the full marking in the Part column and put the piece count in Qty.

| Part | Example marking |
| --- | --- |
| Metric fasteners | `Nut M8`, `Bolt M10 x 40 hex 8.8`, `Screw M6x20 socket`, `Washer M8 flat`, `Stud M12x80` |
| Bearing or oil seal | `6205-2RS1 C3`, `35x52x7 TC NBR` |
| V-belt or roller chain | `B-42`, `08B-1` |
| Other factory spares | `OEM Siemens 3RT2016-1BB41` |

For other spares, select **Other / OEM** and enter the manufacturer and full catalogue number. The app adds the OEM prefix. Fastener matching keeps the supplied pitch, length, style and grade. Confirm fit and material against the machine specification before pickup.

## Run locally

Use Python 3.12 with uv and Node 22. From this checkout run `./run.sh` and visit [Jodgati](http://127.0.0.1:8765/). Set `PORT` to change the port. The first build needs access to the package registries.

The default SQLite database is `server/data/jodgati-accounts.db`. Existing rehearsal databases are separate. There is no default login, presenter access, automatic sample stock or reset endpoint. The test suite creates an isolated temporary database. Keep private data and credentials out of Git.

## Emergency sharing between factories

1. A factory can request and supply parts from the same account. To supply, submit pickup details under **Account**, get approval through **Review** and list stock under **Inventory**. Set **Keep for us** to protect your own production reserve. Available pieces equal the total minus that reserve and outstanding pickups.
2. When production stops, turn on **Line stopped** under **Find a part** and confirm the request. Only eligible businesses with matching stock can offer a spare. Once the last search wave finishes, new stock entries and approvals can still trigger an alert before the deadline.
3. Keep Jodgati open. The inbox badge and browser tab show pending requests and pickups. A banner links to the inbox from other pages. Emergency requests appear first. Alerts refresh every three seconds while the page is active.
4. Choose **Share spare** to offer an emergency transfer or **Offer for sale** for a sale. Both sides agree terms directly. Sharing uses the same reservation and pickup code as a sale. Collection deducts stock once. There is no automatic loan or return tracking.

## First accounts and pickup

1. Register with a work email, business details and a passphrase of at least 15 characters. Save the recovery code in a password manager. A password reset consumes that code and signs out all existing sessions. The app does not send verification or recovery emails.
2. In **Inventory**, enter the part marking and total on hand. CSV and XLSX files support a preview and column mapping. Saving sets each total, including existing reservations.
3. In **Account**, submit a pickup address, phone and preparation time. Have the operator grant reviewer access to a separate, independently verified account. From `server/` run the following command with the reviewer's real email.

   ```sh
   .venv/bin/python -m jodgati.manage grant-reviewer reviewer@example.org
   ```

   This ends that user's sessions. Sign in again and open **Review**. Confirm the business and contact details independently before approval. The only active reviewer can use **Review → Approve my factory** to confirm their own factory’s pickup details. The audit log records self-approval. With multiple reviewers, a different reviewer must approve the factory. Use `revoke-reviewer` to remove reviewer access. Registration alone does not establish identity.
4. In a separate browser profile, a buyer can request that marking and confirm the search. The supplier responds in **Supplier inbox**. When the buyer reserves, pickup contact details become visible. Travel estimates use approximate area centres. Confirm the price, location and exact part directly.
5. The default hold is two hours. Show the six-digit code at pickup. The supplier verifies it to deduct stock. Codes expire after 15 minutes or five failed attempts. Buyers can regenerate a code after 15 seconds. Confirm receipt and close the request or mark the line restarted.

## Record the demo

`./record-demo.sh` builds the web app, creates fresh rehearsal data in its own folder (`server/data/rehearsal-<time>/`), starts a private server on port 8766 and records the buyer and a dealer side by side with captions, from request to "Line restarted". The video lands in `recordings/` (about 90 seconds, 1920x1080). It needs ffmpeg and a Playwright Chromium (`cd web && npx playwright install chromium` once, if none is cached).

To present live instead, run `JODGATI_DATA=server/data/rehearsal server/.venv/bin/python -m jodgati.manage seed-rehearsal` from the repo root, start the server with the same `JODGATI_DATA`, and sign in with the logins it prints (`buyer@example.org`, `dealer@example.org`, `storekeeper@example.org`, `reviewer@example.org`, and `newmember@example.org`, which is waiting for review). It refuses to write to the accounts database or to a folder that already has accounts.

## Three-phone demo

`./run-demo.sh` starts the conversation demo on [port 8765](http://127.0.0.1:8765/): three chat phones (requester in Hindi, neighbour store keeper in Marathi, dealer in English), the search radar, a simulated clock (skip time, Sunday 22:00 routing) and reset. There are no logins, so it only runs on localhost, in its own synthetic database (`server/data/demo/jodgati-sim.db`), and refuses the accounts folder or a public `APP_ORIGIN`. With `TELEGRAM_BOT_TOKEN` in `server/.env`, real phones can join a persona. Only exact markings reach nearby stock (for example `6205-2RS1 C3 x2 urgent`); a bare `6205` goes to repair shops only.

## Capture phone app

`capture/` is the Android photo app (Expo): read a part's markings, measure a bearing on the printed card, or photograph a store register to add stock. On the accounts service, sign in with the same email and passphrase as the website. The app keeps a 12 hour session token and asks again when it ends; queued photos are kept. Against `./run-demo.sh` it lists the demo personas instead. The server only accepts localhost, so connect the phone by USB and run `adb reverse tcp:8765 tcp:8765`, then use `http://127.0.0.1:8765` as the server address. Start the app with `cd capture && npx expo start`. Each kind of photo is limited to 30 per user per 10 minutes.

## Data sources

- **Cluster mix:** the share of sectors in each industrial area comes from the public [MPCB hazardous-waste inventory for Nagpur](https://www.mpcb.gov.in/sites/default/files/inventory-2021/Nagpur.pdf) (257 entries; 83 in Hingna, 43 in Butibori). `server/scripts/mpcb_cluster.py` reduces it to area, sector, scale and category counts in `server/jodgati/data/nagpur_cluster_mix.csv`. Unit names and contact details are never stored. It covers only units that report hazardous waste, so it is a subset of the cluster.
- **Area centres and base map:** Hingna and Butibori use the MIDC estate outlines in OpenStreetMap; the network map is stitched from standard OpenStreetMap tiles (data (c) OpenStreetMap contributors, ODbL).
- **Bearing sizes:** ISO 15 dimensions cross-checked against two catalogues, listed in `server/jodgati/ident/tables/SOURCES.md`.
- **Rehearsal businesses and stock are synthetic.** Names are type and area labels, emails use `example.org`, and phone numbers start `+91 0`, which no Indian mobile number does. Real stock goes in only from businesses that register themselves.

## Maps and deployment

- The network map needs no key or map service. It is a static OpenStreetMap picture (`web/public/nagpur-map.png`, credited on screen) built once with `cd server && uv run --with pillow python scripts/osm_basemap.py`; markers are drawn in the browser at the public area centres. Rebuild it only if `server/jodgati/core/areas.py` changes. Area links open OpenStreetMap; the pickup link after a reservation opens Google Maps and sends that address to Google.
- Run one application worker. For Docker use `docker compose up --build` with current Docker Compose. It binds to loopback and uses its own persistent `accounts` volume. Run reviewer commands with `docker compose exec jodgati .venv/bin/python -m jodgati.manage grant-reviewer EMAIL`.
- Before internet exposure put the service behind a trusted HTTPS reverse proxy. Set `APP_ORIGIN=https://your-domain` and preserve the original Host header. Cap request size at 6 MB, apply per-client rate limits at the edge, and configure monitoring and backups. The default launcher ignores forwarded headers, so proxied clients share the application's IP limits. Keep the backend private. Back up the database consistently and preserve `pickup.key` or set a stable secret of at least 32 random bytes via `SECRET_KEY`. Rehearse restoring both before launch.
- Sessions last 12 hours. The current scope is one operator per business account, manual supplier verification and browser-based notifications. Confirm mail ownership, onboarding policy, backup recovery and browser workflows before opening registration publicly. Photo replay, simulated time and Telegram are excluded from the accounts workflow.

## Development checks

From `web/`, run `npm ci && npm run build`. For local UI changes run `npm run dev` alongside the API. From `server/`, run `uv run --frozen pytest` and `uv run ruff check .`. Account and map regression tests live in `tests/test_accounts.py` and use a mock Maps response. Earlier prototype milestones are archived in [BUILD_STATUS.md](BUILD_STATUS.md).

## License

MIT, see [LICENSE](LICENSE). Dependencies keep their own licenses (python-telegram-bot LGPL-3.0, OpenCV Apache-2.0, IBM Plex fonts SIL OFL 1.1).
