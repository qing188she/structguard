# StructGuard Preview Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a runnable Flask and SQLite structural monitoring preview with six pages, six JSON APIs, seeded history, alarm generation, and verified responsive presentation.

**Architecture:** A Flask application factory owns HTTP routing while focused modules handle SQLite access, payload normalization, alarm evaluation, and mock generation. Jinja templates provide stable first paint and small native JavaScript modules progressively refresh API-backed charts and panels.

**Tech Stack:** Python 3.13, Flask, SQLite, pytest, Jinja2, HTML5, CSS3, native JavaScript, ECharts CDN, Lucide CDN

## Global Constraints

- Project lives under `structguard_web/`.
- Six routes and six APIs must match the approved specification exactly.
- Initial database seed contains approximately 72 records and is idempotent.
- Theme is dark navy with one cyan brand accent; risk colors are semantic only.
- History ranges are exactly `1h`, `6h`, and `24h`.
- Production code follows test-first red, green, refactor cycles.

---

### Task 1: Core data pipeline

**Files:**
- Create: `structguard_web/requirements.txt`
- Create: `structguard_web/structguard/__init__.py`
- Create: `structguard_web/structguard/database.py`
- Create: `structguard_web/structguard/ingest.py`
- Create: `structguard_web/structguard/alarms.py`
- Test: `structguard_web/tests/test_ingest.py`

**Interfaces:**
- Produces: `parse_iotda(payload: dict) -> dict`, `evaluate_alarms(record: dict) -> list[dict]`, `init_database(path)`, `ingest_payload(connection, payload) -> dict`.
- Database rows expose `id`, `point_id`, `recorded_at`, `strain`, `displacement`, `temperature`, `vibration_peak`, `risk_level`, `ack_ms`, `cache_len`, `cat1_state`, and `raw_json`.

- [ ] Write parameterized tests proving the three payload shapes normalize identically and raw JSON survives.
- [ ] Run `python -m pytest tests/test_ingest.py -v`; expect import failure because modules do not exist.
- [ ] Implement schema, parsing, coercion, device upsert, five alarm rules, and transactional ingestion.
- [ ] Run the same test; expect all ingestion tests to pass.
- [ ] Refactor only after the green run and rerun the file.

### Task 2: Seed data and reporting queries

**Files:**
- Create: `structguard_web/structguard/mock_data.py`
- Extend: `structguard_web/structguard/database.py`
- Test: `structguard_web/tests/test_database.py`

**Interfaces:**
- Consumes: `ingest_payload(connection, payload)`.
- Produces: `seed_database(connection, count=72)`, `latest_records(connection)`, `history_records(connection, field, range_name, point_id=None)`, `alarm_summary(connection, status=None)`, `build_report(connection)`.

- [ ] Write tests for an idempotent 72-row seed, time-window filtering, per-point latest rows, alarm filtering, and report values changing when database rows change.
- [ ] Run `python -m pytest tests/test_database.py -v`; expect missing function failures.
- [ ] Implement deterministic realistic seed generation and parameterized SQL queries with an allowed-field whitelist.
- [ ] Run the database tests; expect pass, then run all current tests.

### Task 3: Flask pages and JSON APIs

**Files:**
- Create: `structguard_web/app.py`
- Extend: `structguard_web/structguard/__init__.py`
- Create: `structguard_web/structguard/routes.py`
- Create: `structguard_web/templates/base.html`
- Create: `structguard_web/templates/dashboard.html`
- Create: `structguard_web/templates/realtime.html`
- Create: `structguard_web/templates/history.html`
- Create: `structguard_web/templates/alarms.html`
- Create: `structguard_web/templates/report.html`
- Create: `structguard_web/templates/debug.html`
- Test: `structguard_web/tests/conftest.py`
- Test: `structguard_web/tests/test_app.py`

**Interfaces:**
- Produces: `create_app(test_config=None) -> Flask` and the approved six page and six API routes.
- API errors always return `{\"error\": str}` with 400 or 500 status.

- [ ] Write Flask-client tests for all pages, API success paths, invalid JSON, invalid range/field, mock insertion, and database-backed report output.
- [ ] Run `python -m pytest tests/test_app.py -v`; expect route failures.
- [ ] Implement application factory, database lifecycle, route handlers, and minimal semantic templates.
- [ ] Run route tests and then the complete suite; expect pass.

### Task 4: Product visual system and interactions

**Files:**
- Create: `structguard_web/static/css/style.css`
- Create: `structguard_web/static/js/main.js`
- Create: `structguard_web/static/js/charts.js`
- Create: `structguard_web/static/js/realtime.js`
- Modify: all files under `structguard_web/templates/`
- Create: `structguard_web/static/img/README.md`

**Interfaces:**
- Consumes: API response shapes from Task 3.
- Produces: responsive navigation, accessible state panels, range filters, live refresh, ECharts visualizations, debug submission feedback, loading/empty/error states.

- [ ] Add markup smoke assertions for landmark structure, page-specific hooks, script loading, and accessible labels; run to observe failures.
- [ ] Implement shared shell and all page compositions with a 1680px maximum content width and responsive sidebar.
- [ ] Implement shared API helpers, chart lifecycle, 15-second realtime refresh, range switching, and reduced-motion handling.
- [ ] Run all automated tests and inspect templates for missing hooks.

### Task 5: Documentation and end-to-end verification

**Files:**
- Create: `structguard_web/README.md`
- Create at runtime: `structguard_web/structguard.db`
- Modify: `structguard_web/requirements.txt`

**Interfaces:**
- Final commands: `python -m pip install -r requirements.txt`, `python -m pytest -q`, `python app.py`.

- [ ] Document installation, startup, tests, API examples, database reset, and debug-mode behavior.
- [ ] Install dependencies and run the complete test suite; record the exact result.
- [ ] Start the real server and check six pages plus six APIs over HTTP.
- [ ] Inspect desktop and narrow layouts in the in-app browser, including console and network errors.
- [ ] Fix discovered issues by adding a failing regression test first, then rerun automated and visual checks.

## Plan self-review

- All approved pages, APIs, database tables, alarm rules, history ranges, seeding, reporting, responsive behavior, error states, documentation, and visual verification map to a task.
- Function names and response responsibilities are consistent across tasks.
- No deferred implementation placeholders remain.
- Git commits are omitted because Git is unavailable in this environment.
