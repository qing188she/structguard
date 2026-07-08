# StructGuard Live Simulator and Refresh Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make every dashboard value and timestamp update from the database every five seconds, and provide an independent IoTDA-compatible continuous simulator.

**Architecture:** Stable data hooks and shared local-time helpers keep browser updates explicit and timezone-correct. A standard-library Python process generates Huawei-style notifications and writes exclusively through the existing ingestion API.

**Tech Stack:** Python 3.13 standard library, Flask, pytest, native JavaScript, ECharts

## Global Constraints

- Poll interval remains exactly 5000 milliseconds.
- Database timestamps remain UTC; browsers display local time.
- Simulator never opens SQLite directly.
- Simulator defaults to six points and one cycle every five seconds.
- `Ctrl+C` stops the simulator cleanly.

---

### Task 1: Complete dashboard updates and local-time formatting

**Files:**
- Modify: `structguard_web/templates/dashboard.html`
- Modify: `structguard_web/static/js/main.js`
- Modify: `structguard_web/static/js/charts.js`
- Modify: `structguard_web/static/css/refinements.css`
- Test: `structguard_web/tests/test_frontend_contract.py`

**Interfaces:**
- Produces: `formatLocalDateTime(value)` and `formatLocalTime(value)` browser helpers.
- Dashboard hooks cover score, online counts, alarm count, record count, gauge, advice, lists, chart, and update status.

- [ ] Add failing source-contract tests for every dashboard hook, local-time helpers, no raw timestamp slicing, and full report-field updates.
- [ ] Run the focused test and confirm failures reflect missing hooks/helpers.
- [ ] Add semantic template hooks, safe time helpers, and complete dashboard rendering.
- [ ] Run frontend and full tests, then run JavaScript syntax checks.

### Task 2: Independent IoTDA API simulator

**Files:**
- Create: `structguard_web/scripts/__init__.py`
- Create: `structguard_web/scripts/live_simulator.py`
- Create: `structguard_web/tests/test_live_simulator.py`

**Interfaces:**
- Produces: `build_notification(point_id, cycle, rng, now=None) -> dict`, `send_notification(url, payload, api_key=None, timeout=10) -> dict`, `run_cycle(...) -> list[dict]`, and `main(argv=None) -> int`.

- [ ] Add failing tests for Huawei envelope shape, unique request IDs, UTC event time, six-point cycle, optional API Key header, and one-cycle exit.
- [ ] Run focused tests and confirm module import failure.
- [ ] Implement deterministic changing telemetry, standard-library HTTP POST, resilient cycle loop, arguments, console output, and `KeyboardInterrupt` shutdown.
- [ ] Run simulator and full test suites.

### Task 3: Documentation and end-to-end verification

**Files:**
- Modify: `structguard_web/README.md`
- Modify: `structguard_web/docs/DATABASE_GUIDE.md`
- Modify: `structguard_web/docs/USER_AND_IOTDA_GUIDE.md`

**Interfaces:**
- Documents two-terminal startup, `--once`, `--interval`, `--url`, `--api-key`, `--points`, `--seed`, observation, and `Ctrl+C` shutdown.

- [ ] Document exact PowerShell start and stop commands.
- [ ] Start a temporary Flask server and run the simulator once against it.
- [ ] Verify database count increases by six, point timestamps are current UTC, and dashboard API returns the new values.
- [ ] Run full pytest, Python compile, JavaScript syntax, and HTTP page/API checks.

## Plan self-review

- Root causes, all pages, time conversion, simulator behavior, failure recovery, documentation, and verification are covered.
- Simulator interfaces are consistent across implementation and tests.
- No direct database write path is introduced.
- No deferred placeholders remain.
