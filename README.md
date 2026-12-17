# Jodgati

Jodgati connects businesses in the Nagpur industrial cluster. Create an account, list stock privately, request a bearing and arrange pickup once a supplier confirms availability.

## Run locally

Use Python 3.12 with uv and Node 22. From this checkout run `./run.sh` and visit [Jodgati](http://127.0.0.1:8765/). Set `PORT` to change the port. The first build needs access to the package registries. The old `run-demo.sh` shortcut starts the same accounts service.

The default SQLite database is `server/data/jodgati-accounts.db`. Existing rehearsal databases are separate. There is no default login, presenter access, automatic sample stock or reset endpoint. The test suite creates an isolated temporary database. Keep private data and credentials out of Git.

## First accounts and pickup

1. Register with a work email, business details and a passphrase of at least 15 characters. Save the recovery code in a password manager. A password reset consumes that code and signs out all existing sessions. The app does not send verification or recovery emails.
2. In **Inventory**, enter a full marking such as `6205-2RS1 C3` and the total on hand. CSV and XLSX files support a preview and column mapping. Saving sets each total, including existing reservations. Only matching, complete bearing designations are eligible for requests.
3. In **Account**, submit a pickup address, phone and preparation time. Have the operator grant reviewer access to a separate, independently verified account. From `server/` run the following command with the reviewer's real email.

   ```sh
   .venv/bin/python -m jodgati.manage grant-reviewer reviewer@example.org
   ```

   This ends that user's sessions. Sign in again and open **Review**. Confirm the business and contact details independently before approval. Reviewers cannot approve themselves. Use `revoke-reviewer` to remove reviewer access. Registration alone does not establish identity.
4. In a separate browser profile, a buyer can request that marking and confirm the search. The supplier responds in **Supplier inbox**. When the buyer reserves, pickup contact details become visible. Travel estimates use approximate area centres. Confirm the price, location and exact part directly.
5. The default hold is two hours. Show the six-digit code at pickup. The supplier verifies it to deduct stock. Codes expire after 15 minutes or five failed attempts. Buyers can regenerate a code after 15 seconds. Confirm receipt and close the request or mark the line restarted.

## Maps and deployment

- Set `GOOGLE_MAPS_API_KEY` in `server/.env` or the service environment. Keep this file private. Enable [Maps Static API](https://developers.google.com/maps/documentation/maps-static/start) and billing, restrict the key to this API and the server's outbound IP, and configure quotas. Restart after changes. The signed-in network map uses area centres only. If unavailable, area counts and Google Maps links still work. Opening a pickup link sends the chosen address to Google.
- Run one application worker. For Docker use `docker compose up --build` with current Docker Compose. It binds to loopback and uses its own persistent `accounts` volume. Run reviewer commands with `docker compose exec jodgati .venv/bin/python -m jodgati.manage grant-reviewer EMAIL`.
- Before internet exposure put the service behind a trusted HTTPS reverse proxy. Set `APP_ORIGIN=https://your-domain` and preserve the original Host header. Cap request size at 6 MB, apply per-client rate limits at the edge, and configure monitoring and backups. The default launcher ignores forwarded headers, so proxied clients share the application's IP limits. Keep the backend private. Back up the database consistently and preserve `pickup.key` or set a stable secret of at least 32 random bytes via `SECRET_KEY`. Rehearse restoring both before launch.
- Sessions last 12 hours. The current scope is one operator per business account, manual supplier verification and browser-based notifications. Confirm mail ownership, onboarding policy, live Maps billing, backup recovery and browser workflows before opening registration publicly. Photo replay, simulated time and Telegram are excluded from the accounts workflow.

## Development checks

From `web/`, run `npm ci && npm run build`. For local UI changes run `npm run dev` alongside the API. From `server/`, run `uv run --frozen pytest` and `uv run ruff check .`. Account and map regression tests live in `tests/test_accounts.py` and use a mock Maps response. Earlier prototype milestones are archived in [BUILD_STATUS.md](BUILD_STATUS.md).
