# Web and mobile architecture

Both clients call the same FastAPI application. The TypeScript client in `shared/` uses `/api/v1` and exposes the shared farm contract. Next.js proxies same-origin requests. Expo calls a device-reachable API origin with a bearer credential. Request validation, expense totals, permissions, profitability calculations and Sarvam calls stay in FastAPI.

## Sessions and operations

SQLite schema version 2 adds mobile pairing and session tables without replacing existing farm records. Web browsers retain their existing workspace when opening the upgraded session. The web profile creates an opaque, single-use pairing code that expires after five minutes. The exchange consumes the code in a write transaction and creates a 30-day mobile session. Only token digests are stored in SQLite. Expo stores the bearer token in the platform's secure storage and revokes it when the device is unlinked. The two credentials resolve to the same private workspace.

API v1 errors include status, detail and a request ID. Validation responses omit input values. Structured request logs record method, route template, status and elapsed time. They exclude bodies, session credentials and user-provided route values. Use Uvicorn's `--no-access-log` to emit only the app's structured request logs.

This app uses a browser workspace and device pairing. Account recovery, password login, and remote device administration are outside this implementation. The native app currently supports pairing, farm summaries, language preference, and basic expense entry. Advanced management and voice workflows remain available on the web.

## PostgreSQL production plan

The current implementation runs SQLite. Before switching providers, introduce a database adapter for repository queries and use PostgreSQL migrations with equivalent foreign keys, unique constraints and indexes. Translate SQLite-specific placeholders, transaction controls, date checks, collation and generated IDs. Keep integer paise as PostgreSQL `BIGINT`, convert dates and timestamps to native types, and preserve existing IDs and token digests during transfer. Use row-level locking or equivalent transactional constraints for concurrent payment and action confirmations. Validate a dump and restore against the same repository and API test suite before production cutover. PostgreSQL is not yet implemented or tested.
