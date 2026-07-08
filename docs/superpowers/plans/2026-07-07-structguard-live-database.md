# StructGuard Live Database Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Preserve the existing SQLite data, migrate and top it up to at least 150 records, accept idempotent Huawei IoTDA notifications, and refresh every database-backed page every five seconds.

**Architecture:** Focused migration and ingestion functions extend the current Flask/SQLite modules without replacing the application. SQLite runs in WAL mode with per-request connections and transactional writes; browser pages consume JSON APIs on guarded five-second polling loops.

**Tech Stack:** Python 3.13, Flask 3.1, SQLite, pytest, Jinja2, native JavaScript, ECharts

## Global Constraints

- Existing records and business values must be preserved.
- `monitor_data` must contain at least 150 rows after initialization.
- Polling interval is exactly 5000 milliseconds.
- IoTDA success and duplicate notifications return HTTP 200.
- Public ingestion uses an optional `X-API-Key` controlled by `STRUCTGUARD_INGEST_API_KEY`.
- Git commands are omitted because Git is unavailable in this environment.

---

### Task 1: SQLite migration and concurrent connection policy

**Files:**
- Modify: `structguard_web/structguard/database.py`
- Test: `structguard_web/tests/test_database.py`

**Interfaces:**
- Produces: `migrate_database(connection) -> None`, enhanced `connect_database(path) -> sqlite3.Connection`, and `backup_database(path) -> Path`.
- Adds `source`, `request_id`, `service_id`, `received_at` to `monitor_data` plus a unique partial index on non-null `request_id`.

- [ ] Write tests that build the legacy schema, insert a row, migrate it, and assert all business fields remain unchanged while metadata columns and indexes exist.
- [ ] Write tests asserting `journal_mode=wal`, `foreign_keys=1`, and `busy_timeout=5000`.
- [ ] Run the focused tests and observe missing migration behavior.
- [ ] Implement transactional migration, metadata backfill, index creation, connection pragmas, and SQLite backup API usage.
- [ ] Run database tests and the existing suite.

### Task 2: Preserve and top up to 150 realistic records

**Files:**
- Modify: `structguard_web/structguard/mock_data.py`
- Modify: `structguard_web/structguard/__init__.py`
- Test: `structguard_web/tests/test_database.py`

**Interfaces:**
- Produces: `seed_database(connection, target_count=150) -> int` returning rows added.
- Consumes: `ingest_payload(..., source='seed')` from Task 3; until Task 3 lands, pass seed metadata through the compatible payload contract.

- [ ] Test 79 existing rows become exactly 150, a second call adds zero, and 151 existing rows remain 151.
- [ ] Test generated rows cover `P-01` through `P-06` and include normal and alarm-producing states.
- [ ] Run focused tests and observe the old fixed-count behavior fail.
- [ ] Implement difference-only deterministic generation over the latest 24 hours and change application initialization target to 150.
- [ ] Run seed and full database tests.

### Task 3: IoTDA envelope, metadata, deduplication, and API key

**Files:**
- Modify: `structguard_web/structguard/ingest.py`
- Modify: `structguard_web/structguard/routes.py`
- Modify: `structguard_web/structguard/__init__.py`
- Test: `structguard_web/tests/test_ingest.py`
- Test: `structguard_web/tests/test_app.py`

**Interfaces:**
- Produces: `normalize_iotda(payload) -> {'record', 'request_id', 'service_id'}`, `ingest_payload(connection, payload, source='adapter') -> dict` with `duplicate` boolean.
- `/api/iotda/receive` returns 200 and `/api/mock/push` remains 201.

- [ ] Test a Huawei `device.property/report` envelope maps device ID, properties, service ID, event time, request ID, and raw JSON.
- [ ] Test two notifications with the same request ID produce one monitor row and one set of alarms.
- [ ] Test optional API key rejection/acceptance and 200 success status.
- [ ] Run tests and observe envelope/status/auth failures.
- [ ] Implement envelope validation, metadata persistence, duplicate lookup, atomic transaction/rollback, API key comparison, and SQLite busy response handling.
- [ ] Run ingestion, API, and complete test suites.

### Task 4: Dashboard aggregation and guarded five-second polling

**Files:**
- Modify: `structguard_web/structguard/routes.py`
- Modify: `structguard_web/templates/dashboard.html`
- Modify: `structguard_web/templates/realtime.html`
- Modify: `structguard_web/templates/history.html`
- Modify: `structguard_web/templates/alarms.html`
- Modify: `structguard_web/templates/report.html`
- Modify: `structguard_web/static/js/main.js`
- Modify: `structguard_web/static/js/charts.js`
- Modify: `structguard_web/static/js/realtime.js`
- Test: `structguard_web/tests/test_app.py`
- Create: `structguard_web/tests/test_frontend_contract.py`

**Interfaces:**
- Produces: `GET /api/dashboard` with `report`, `latest`, `alarms`, and `history`.
- All page polling uses `POLL_INTERVAL_MS = 5000`, one in-flight request maximum, timestamp/error state, and cleanup on unload.

- [ ] Test dashboard JSON is database-backed and contains all four sections.
- [ ] Test frontend source declares 5000 milliseconds, contains guarded request state, and no 15000-millisecond interval remains.
- [ ] Run tests and observe route and polling failures.
- [ ] Implement dashboard aggregation and page-specific guarded pollers that update existing DOM/chart instances.
- [ ] Run API, frontend contract, and complete suites.

### Task 5: Upgrade real database, documentation, and final verification

**Files:**
- Create: `structguard_web/docs/DATABASE_GUIDE.md`
- Modify: `structguard_web/docs/PROJECT_HANDOVER_MANUAL.md`
- Modify: `structguard_web/docs/USER_AND_IOTDA_GUIDE.md`
- Modify: `structguard_web/README.md`
- Modify at runtime: `structguard_web/structguard.db`
- Create at runtime: `structguard_web/backups/structguard-<timestamp>.db`

**Interfaces:**
- Database guide documents schema, backup/restore, safe editing, API writes, Huawei rule configuration, verification, and troubleshooting.

- [ ] Stop or identify any stale local Flask server before altering the real database.
- [ ] Use SQLite backup API to preserve the current database, then run migration and top-up initialization.
- [ ] Verify existing row IDs and values remain, count is at least 150, metadata columns/indexes exist, and six points have data.
- [ ] Write the database guide and update cross-links in existing manuals.
- [ ] Run the complete tests, Python compile check, real HTTP IoTDA envelope/duplicate check, and database integrity check.
- [ ] Verify the five-second update path against a running server and report any browser-control limitation honestly.

## Plan self-review

- Every approved requirement maps to one task.
- Function signatures and metadata names are consistent across tasks.
- Backup precedes real-database migration.
- The plan preserves existing data and does not use destructive reset operations.
- No implementation placeholders remain.
