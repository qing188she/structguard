# Remove Health Grade and Inspection Report Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Remove all structure-health-grade and inspection-report behavior while preserving monitoring records, trends, threshold alarms, alarm lifecycle, and configuration.

**Architecture:** Replace the health-oriented `build_report()` aggregation with a small `operational_stats()` query used only by the dashboard. Remove report routes and templates, then reshape the dashboard around three operational metrics and a full-width trend chart. Keep the migrated database schema intact so existing data and alarm history remain readable.

**Tech Stack:** Python 3, Flask, SQLite, Jinja2, vanilla JavaScript, ECharts, pytest.

## Global Constraints

- Do not delete or rebuild existing SQLite tables or columns.
- Preserve all monitoring records, metric configurations, and alarm events.
- Keep three-level threshold classification and alarm lifecycle behavior unchanged.
- `/report` and `/api/report` must return 404 without redirects.
- `/api/dashboard` must expose `stats`, `latest`, `alarms`, and `history`, with no health fields.
- Do not stage or commit `structguard_web/structguard.db`.

---

### Task 1: Remove Backend Health Aggregation and Report Routes

**Files:**
- Modify: `structguard_web/tests/test_app.py`
- Modify: `structguard_web/tests/test_database.py`
- Modify: `structguard_web/structguard/database.py`
- Modify: `structguard_web/structguard/routes.py`

**Interfaces:**
- Produces: `operational_stats(connection) -> dict` with `data_points`, `open_alarms`, `devices`, `online_devices`, and `online_rate`.
- Produces: `GET /api/dashboard` JSON containing `stats`, `latest`, `alarms`, and `history`.
- Removes: `build_report(connection)`, `GET /api/report`, and the `/report` page whitelist entry.

- [ ] **Step 1: Write failing route and dashboard-contract tests**

Update page coverage so only `/`, `/realtime`, `/history`, `/alarms`, and `/debug` return 200, then add:

```python
def test_removed_report_routes_return_404(client):
    assert client.get("/report").status_code == 404
    assert client.get("/api/report").status_code == 404


def test_dashboard_api_contains_only_operational_aggregates(client):
    client.post("/api/iotda/receive", json={"properties": {
        "point_id": "P-LIVE", "strain": 121.5, "cat1_state": 1,
    }})
    data = client.get("/api/dashboard").get_json()
    assert data["stats"]["data_points"] == 1
    assert data["stats"]["online_devices"] == 1
    assert "report" not in data
    assert not ({"health_grade", "health_score", "assessment_status", "advice"} & data["stats"].keys())
```

Replace the database report test with:

```python
def test_operational_stats_are_database_backed(tmp_path):
    connection = database(tmp_path)
    seed_database(connection)
    stats = operational_stats(connection)
    assert stats["data_points"] == 3
    assert stats["open_alarms"] == 2
```

- [ ] **Step 2: Run focused tests and verify RED**

Run:

```powershell
python -m pytest tests/test_app.py::test_removed_report_routes_return_404 tests/test_app.py::test_dashboard_api_contains_only_operational_aggregates tests/test_database.py::test_operational_stats_are_database_backed -q
```

Expected: failures because `/report` and `/api/report` still exist, dashboard returns `report`, and `operational_stats` is absent.

- [ ] **Step 3: Implement minimal backend removal**

In `database.py`, replace `build_report()` with:

```python
def operational_stats(connection):
    data_points = connection.execute("SELECT COUNT(*) FROM monitor_data").fetchone()[0]
    open_alarms = connection.execute(
        "SELECT COUNT(*) FROM alarm_event WHERE status='open'"
    ).fetchone()[0]
    devices = connection.execute("SELECT COUNT(*) FROM device_status").fetchone()[0]
    online = connection.execute(
        "SELECT COUNT(*) FROM device_status WHERE cat1_state=1"
    ).fetchone()[0]
    return {
        "data_points": data_points,
        "open_alarms": open_alarms,
        "devices": devices,
        "online_devices": online,
        "online_rate": round(online / devices * 100, 1) if devices else 0,
    }
```

In `routes.py`:

- import `operational_stats` instead of `build_report`;
- pass `stats=operational_stats(connection)` to `dashboard.html`;
- remove `report` from the page whitelist;
- return `stats=operational_stats(connection)` from `/api/dashboard`;
- delete the `/api/report` route.

- [ ] **Step 4: Run focused tests and verify GREEN**

Run the focused command from Step 2.

Expected: all three tests pass.

- [ ] **Step 5: Commit backend removal**

```powershell
git add structguard_web/structguard/database.py structguard_web/structguard/routes.py structguard_web/tests/test_app.py structguard_web/tests/test_database.py
git commit -m "refactor: remove health report backend"
```

---

### Task 2: Remove Health UI and Reflow the Dashboard

**Files:**
- Modify: `structguard_web/tests/test_frontend_contract.py`
- Modify: `structguard_web/templates/base.html`
- Modify: `structguard_web/templates/dashboard.html`
- Modify: `structguard_web/static/js/charts.js`
- Modify: `structguard_web/static/js/main.js`
- Modify: `structguard_web/static/css/style.css`

**Interfaces:**
- Consumes: `/api/dashboard` response with `stats`, `latest`, `alarms`, and `history`.
- Produces: dashboard hooks `data-dashboard-online-rate`, `data-dashboard-online-detail`, `data-dashboard-alarms`, `data-dashboard-records`, and `data-dashboard-updated`.

- [ ] **Step 1: Write failing frontend contract tests**

Replace health-hook assertions with:

```python
def test_dashboard_contains_only_operational_summary_hooks():
    template = (TEMPLATES / "dashboard.html").read_text(encoding="utf-8")
    for hook in (
        "data-dashboard-online-rate", "data-dashboard-online-detail",
        "data-dashboard-alarms", "data-dashboard-records", "data-dashboard-updated",
    ):
        assert hook in template
    for removed in (
        "data-dashboard-score", "data-dashboard-gauge", "data-dashboard-advice",
        "结构健康等级", "巡检建议", "JT/T 健康等级",
    ):
        assert removed not in template


def test_sidebar_and_scripts_do_not_reference_removed_report_module():
    base = (TEMPLATES / "base.html").read_text(encoding="utf-8")
    main = (STATIC_JS / "main.js").read_text(encoding="utf-8")
    charts = (STATIC_JS / "charts.js").read_text(encoding="utf-8")
    assert "巡检报告" not in base
    assert "'/report'" not in base
    assert "/api/report" not in main
    assert "data-report" not in main
    assert "health_" not in charts
```

Add a CSS contract:

```python
def test_dashboard_uses_full_width_trend_without_health_report_styles():
    css = (STATIC_CSS / "style.css").read_text(encoding="utf-8")
    assert ".dashboard-trend{grid-column:1/-1}" in css
    assert ".report-layout" not in css
    assert ".report-score" not in css
```

- [ ] **Step 2: Run frontend contract tests and verify RED**

Run:

```powershell
python -m pytest tests/test_frontend_contract.py -q
```

Expected: failures for remaining health hooks, report navigation, report JavaScript, and report CSS.

- [ ] **Step 3: Implement dashboard markup and script changes**

Change `dashboard.html` to three top cards:

```html
<section class="metrics metrics-three">
  <article><span>在线设备</span><strong data-dashboard-online-rate>{{ stats.online_rate }}%</strong><small data-dashboard-online-detail>{{ stats.online_devices }} / {{ stats.devices }} 个测点</small></article>
  <article><span>活动报警</span><strong class="risk" data-dashboard-alarms>{{ stats.open_alarms }}</strong><small>当前未恢复事件</small></article>
  <article><span>历史样本</span><strong data-dashboard-records>{{ stats.data_points }}</strong><small>SQLite 监测记录</small></article>
</section>
```

Make the trend panel full width with `class="panel chart-panel dashboard-trend"`; remove the entire health gauge panel. Keep the existing latest-state and recent-alarm panels.

In `charts.js`, replace `data.report.*` reads with `data.stats.*` and remove all health hook writes.

In `main.js`, remove the `data-report` startup check and delete `loadReport()`.

In `base.html`, delete the `/report` navigation entry.

In `style.css`:

```css
.metrics-three{grid-template-columns:repeat(3,1fr)}
.dashboard-trend{grid-column:1/-1}
```

Delete `.gauge`, `.advice`, `.report-layout`, `.report-score`, and their responsive/print selectors when they have no remaining consumers.

- [ ] **Step 4: Run frontend tests and verify GREEN**

Run:

```powershell
python -m pytest tests/test_frontend_contract.py tests/test_app.py -q
```

Expected: all frontend and route tests pass.

- [ ] **Step 5: Commit frontend removal**

```powershell
git add structguard_web/templates/base.html structguard_web/templates/dashboard.html structguard_web/static/js/charts.js structguard_web/static/js/main.js structguard_web/static/css/style.css structguard_web/tests/test_frontend_contract.py
git commit -m "refactor: remove health UI and reflow dashboard"
```

---

### Task 3: Delete Obsolete Report and Health-Only Tests

**Files:**
- Delete: `structguard_web/templates/report.html`
- Modify: `structguard_web/tests/test_standard_assessment.py`

**Interfaces:**
- Preserves: `classify_threshold`, alarm lifecycle, data-quality event, and alarm recovery tests.
- Removes: tests that import or assert `build_report`, health grades, health scores, assessment status, or expert review.

- [ ] **Step 1: Remove health-only test cases and imports**

Delete `build_report` from imports and delete these tests:

- `test_system_alarm_does_not_reduce_structural_health_grade`
- `test_level_three_component_alarm_produces_grade_four`
- `test_stale_structural_samples_return_insufficient_instead_of_high_score`

Keep threshold, lifecycle, and data-quality tests unchanged.

- [ ] **Step 2: Delete the obsolete report template**

Delete `structguard_web/templates/report.html` using `apply_patch`.

- [ ] **Step 3: Search for forbidden runtime references**

Run:

```powershell
rg -n "build_report|health_grade|health_score|assessment_status|expert_review_required|/api/report|巡检报告|data-report" structguard_web/structguard structguard_web/templates structguard_web/static structguard_web/tests
```

Expected: no runtime or test matches. IoTDA payload values where `event == "report"` are allowed and must not be changed.

- [ ] **Step 4: Run assessment and full tests**

```powershell
python -m pytest tests/test_standard_assessment.py -q
python -m pytest -q
```

Expected: all remaining tests pass.

- [ ] **Step 5: Commit cleanup**

```powershell
git add structguard_web/tests/test_standard_assessment.py structguard_web/templates/report.html
git commit -m "test: remove obsolete health assessment coverage"
```

---

### Task 4: Final Verification and Runtime Safety Check

**Files:**
- Runtime only: `structguard_web/structguard.db` (must remain unstaged)

**Interfaces:**
- Verifies all public routes, dashboard JSON, JavaScript syntax, Python imports, and SQLite integrity.

- [ ] **Step 1: Run full automated verification**

```powershell
python -m pytest -q
python -m compileall -q structguard
node --check static/js/main.js
node --check static/js/charts.js
```

Expected: zero test failures and zero syntax errors.

- [ ] **Step 2: Verify removed routes and dashboard response against the live database**

Use the Flask test client with `DATABASE` set to `E:\structguard\structguard_web\structguard.db` and assert:

```python
assert client.get("/report").status_code == 404
assert client.get("/api/report").status_code == 404
dashboard = client.get("/api/dashboard").get_json()
assert set(dashboard) == {"stats", "latest", "alarms", "history"}
```

- [ ] **Step 3: Verify database integrity and Git cleanliness**

Run `PRAGMA integrity_check`, expect `ok`. Run `git status --short`, expect only `M structguard_web/structguard.db`; confirm the database is not staged.

- [ ] **Step 4: Final review**

Check the final diff against every acceptance criterion in `docs/superpowers/specs/2026-07-17-remove-health-report-design.md`. Do not modify the historical Word guide.
