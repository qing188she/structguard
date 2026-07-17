# Standards-Based Health Assessment and Alarm Lifecycle Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace heuristic scoring and duplicate per-sample alarms with configurable three-level thresholds, lifecycle-managed alarms, and JT/T 1037-2022-aligned four-level health assessment.

**Architecture:** Extend SQLite with per-point metric configuration and alarm lifecycle fields. Keep threshold classification pure in `alarms.py`, persist state transitions in `alarm_lifecycle.py`, and isolate grade calculation in `health.py`. Preserve existing ingest/API shapes while adding optional quality, RMS vibration, handling, and configuration fields.

**Tech Stack:** Python 3, Flask, SQLite, pytest, vanilla JavaScript, Jinja2, python-docx, LibreOffice/Poppler render QA.

## Global Constraints

- JT/T 1037-2022 grades I-IV are primary; 100/85/60/30 are explicitly project display mappings.
- Initial thresholds are `demo`, never represented as professionally approved engineering limits.
- `vibration_peak` does not participate in standards-based vibration alarms; only optional `vibration_rms_10min` may do so.
- System operations and data-quality alarms never reduce structural health.
- Preserve IoTDA compatibility, raw JSON, all historical monitor rows, and legacy alarm audit records.
- Back up and integrity-check `structguard_web/structguard.db` before live migration; never commit it.
- Do not add external runtime dependencies to the web application.

---

### Task 1: Schema, data quality, and demo metric configuration

**Files:**
- Modify: `structguard_web/structguard/database.py`
- Modify: `structguard_web/structguard/ingest.py`
- Create: `structguard_web/structguard/metric_config.py`
- Test: `structguard_web/tests/test_database.py`
- Test: `structguard_web/tests/test_ingest.py`

**Interfaces:**
- Produces: `ensure_demo_metric_configs(connection, record) -> None` and `metric_configs(connection, point_id=None) -> list[dict]`.
- Produces record keys `vibration_rms_10min`, `data_status`, and `quality_issues`.
- Existing ingest routes and nullable sparse payload behavior remain valid.

- [ ] **Step 1: Write failing schema and quality tests**

```python
def test_schema_supports_metric_configuration_and_quality(tmp_path):
    connection = database(tmp_path)
    monitor_columns = {row[1] for row in connection.execute("PRAGMA table_info(monitor_data)")}
    config_columns = {row[1] for row in connection.execute("PRAGMA table_info(monitor_metric_config)")}
    assert {"vibration_rms_10min", "data_status", "quality_issues"} <= monitor_columns
    assert {"point_id", "metric", "evaluation_scope", "affects_health",
            "level1_upper", "level2_upper", "level3_upper",
            "config_status", "inspection_advice"} <= config_columns


def test_invalid_numeric_input_is_flagged_and_not_saved_as_nan(tmp_path):
    connection = database(tmp_path)
    result = ingest_payload(connection, {"properties": {
        "point_id": "QUALITY-01", "strain": "not-a-number",
        "displacement": float("nan"),
    }})
    assert result["record"]["data_status"] == "invalid"
    assert "strain" in result["record"]["quality_issues"]
    assert "displacement" in result["record"]["quality_issues"]
    row = connection.execute("SELECT strain, displacement FROM monitor_data").fetchone()
    assert tuple(row) == (None, None)


def test_ingest_creates_only_observed_demo_configs(tmp_path):
    connection = database(tmp_path)
    ingest_payload(connection, {"properties": {
        "point_id": "CONFIG-01", "strain": 120, "risk_level": 0,
    }})
    rows = connection.execute("""SELECT metric, config_status
        FROM monitor_metric_config WHERE point_id='CONFIG-01' ORDER BY metric""").fetchall()
    assert [tuple(row) for row in rows] == [("risk_level", "demo"), ("strain", "demo")]
```

- [ ] **Step 2: Run the tests and verify RED**

Run: `python -m pytest tests/test_database.py::test_schema_supports_metric_configuration_and_quality tests/test_ingest.py::test_invalid_numeric_input_is_flagged_and_not_saved_as_nan tests/test_ingest.py::test_ingest_creates_only_observed_demo_configs -q`

Expected: failures for missing table/columns and missing quality/config behavior.

- [ ] **Step 3: Add schema and idempotent migrations**

Add `vibration_rms_10min REAL`, `data_status TEXT NOT NULL DEFAULT 'valid'`, and `quality_issues TEXT NOT NULL DEFAULT ''` to `monitor_data` and its migration additions. Add:

```sql
CREATE TABLE IF NOT EXISTS monitor_metric_config (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    point_id TEXT NOT NULL,
    metric TEXT NOT NULL,
    bridge_type TEXT NOT NULL DEFAULT 'generic',
    monitor_category TEXT NOT NULL,
    component_id TEXT NOT NULL,
    evaluation_scope TEXT NOT NULL,
    affects_health INTEGER NOT NULL DEFAULT 0,
    critical_overall INTEGER NOT NULL DEFAULT 0,
    level1_lower REAL, level1_upper REAL,
    level2_lower REAL, level2_upper REAL,
    level3_lower REAL, level3_upper REAL,
    enabled INTEGER NOT NULL DEFAULT 1,
    config_status TEXT NOT NULL DEFAULT 'demo',
    threshold_basis TEXT NOT NULL DEFAULT '',
    inspection_advice TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL,
    UNIQUE(point_id, metric)
);
```

- [ ] **Step 4: Implement observed-field demo configuration**

`metric_config.py` defines immutable templates and inserts only metrics present in a record. Use these explicit demo rules:

```python
DEMO_CONFIGS = {
    "risk_level": dict(monitor_category="analysis_result", evaluation_scope="component",
        affects_health=1, level1_upper=1, level2_upper=2, level3_upper=3,
        threshold_basis="上游分析等级演示映射", inspection_advice="复核高风险测点"),
    "strain": dict(monitor_category="structural_response", evaluation_scope="component",
        affects_health=1, level1_upper=150, level2_upper=180,
        threshold_basis="演示历史最大值/设计不利值", inspection_advice="检查测点附近构件裂缝"),
    "displacement": dict(monitor_category="structural_response", evaluation_scope="overall",
        affects_health=1, level2_upper=4, level3_upper=5,
        threshold_basis="演示设计限值5 mm的0.8/1.0倍", inspection_advice="提示进行全桥检查"),
    "temperature": dict(monitor_category="action", evaluation_scope="system",
        affects_health=0, level1_lower=-20, level1_upper=60,
        threshold_basis="演示温度范围，需按测点部位复核", inspection_advice="进行构件使用性检查"),
    "vibration_rms_10min": dict(monitor_category="structural_response", evaluation_scope="overall",
        affects_health=1, level1_upper=31.5, level2_upper=50,
        threshold_basis="JT/T 1037-2022表9，单位cm/s²", inspection_advice="分析原因并检查减振设施"),
}
```

- [ ] **Step 5: Implement finite-number quality tracking**

Change `_number` to return `(number, issue)` internally, reject non-finite floats with `math.isfinite`, collect field names that were present but invalid, and save `data_status="invalid"` plus comma-separated issues. Missing optional fields remain valid.

- [ ] **Step 6: Run Task 1 tests and commit**

Run: `python -m pytest tests/test_database.py tests/test_ingest.py -q`

Expected: all database and ingest tests pass.

Commit: `git commit -m "feat: add metric configuration and data quality"`

### Task 2: Pure three-level threshold classification

**Files:**
- Modify: `structguard_web/structguard/alarms.py`
- Create: `structguard_web/tests/test_alarm_rules.py`

**Interfaces:**
- Produces: `classify_threshold(value, config) -> int`, returning 0-3.
- Produces: `evaluate_alarm_candidates(record, configs) -> tuple[list[dict], set[str]]`.
- Candidates include metric, type, level, severity, scope, health flag, message, value, and advice.

- [ ] **Step 1: Write failing threshold tests**

```python
@pytest.mark.parametrize("value, expected", [(9, 0), (10, 1), (20, 2), (30, 3), (-10, 1), (-20, 2)])
def test_three_level_upper_and_lower_thresholds(value, expected):
    config = {"level1_lower": -10, "level1_upper": 10,
              "level2_lower": -20, "level2_upper": 20,
              "level3_lower": None, "level3_upper": 30}
    assert classify_threshold(value, config) == expected


def test_risk_level_is_direct_upstream_level():
    config = {"metric": "risk_level", "enabled": 1}
    assert [classify_threshold(value, config) for value in (0, 1, 2, 3, 9)] == [0, 1, 2, 3, 3]


def test_peak_vibration_never_becomes_structural_candidate():
    candidates, evaluated = evaluate_alarm_candidates(
        {"point_id": "P-01", "vibration_peak": 9.9}, []
    )
    assert candidates == []
    assert "vibration_peak" not in evaluated
```

- [ ] **Step 2: Verify RED**

Run: `python -m pytest tests/test_alarm_rules.py -q`

Expected: import failures because the new functions do not exist.

- [ ] **Step 3: Implement classification and system candidates**

Use highest-level-first inclusive comparisons. Map levels with:

```python
LEVEL_META = {
    1: ("notice", "超限一级"),
    2: ("warning", "超限二级"),
    3: ("critical", "超限三级"),
}
```

Keep system candidates for `ack_ms > 1000`, `cache_len > 0`, and `cat1_state == 0`, with `evaluation_scope="system"` and `affects_health=0`. Invalid records evaluate no structural metrics.

- [ ] **Step 4: Verify GREEN and commit**

Run: `python -m pytest tests/test_alarm_rules.py tests/test_ingest.py -q`

Expected: all pass.

Commit: `git commit -m "feat: classify three-level threshold alarms"`

### Task 3: Alarm lifecycle, recovery, handling, and legacy migration

**Files:**
- Modify: `structguard_web/structguard/database.py`
- Modify: `structguard_web/structguard/ingest.py`
- Create: `structguard_web/structguard/alarm_lifecycle.py`
- Create: `structguard_web/tests/test_alarm_lifecycle.py`
- Modify: `structguard_web/tests/test_database.py`

**Interfaces:**
- Produces: `sync_alarm_lifecycle(connection, monitor_id, record, candidates, evaluated_metrics) -> list[dict]`.
- Produces: `handle_alarm(connection, alarm_id, action, handled_at=None) -> dict`.
- Produces: `rebuild_current_alarm_state(connection) -> int`.

- [ ] **Step 1: Write failing lifecycle tests**

Add tests that ingest the same configured over-limit metric twice and assert one open row with `occurrences=2`; ingest a higher level and assert the same ID escalates; ingest three normal values and assert `status='closed'`, `ended_at` is set; ingest a fourth over-limit value and assert a new open row. Add handling tests for non-empty action and rejection of blank action.

Core assertion:

```python
rows = connection.execute("SELECT * FROM alarm_event WHERE point_id='LIFE-01' ORDER BY id").fetchall()
assert len(rows) == 2
assert (rows[0]["status"], rows[0]["occurrences"], rows[0]["max_level"]) == ("closed", 3, 3)
assert rows[1]["status"] == "open"
```

- [ ] **Step 2: Verify RED**

Run: `python -m pytest tests/test_alarm_lifecycle.py -q`

Expected: failures for missing lifecycle columns/functions and duplicate open rows.

- [ ] **Step 3: Add lifecycle columns and partial unique index**

Migrate `alarm_event` with metric, level, max_level, category, evaluation_scope, affects_health, current/peak value, started/last-seen/ended timestamps, occurrences, recovery_count, handling status/action/time, advice, threshold basis, and legacy flag. Add:

```sql
CREATE UNIQUE INDEX IF NOT EXISTS uq_active_alarm
ON alarm_event(point_id, metric, alarm_type) WHERE status='open';
```

When lifecycle columns are first added, mark all pre-existing rows `status='closed'`, `legacy=1`, `ended_at=occurred_at`, and preserve their original text/value.

- [ ] **Step 4: Implement lifecycle synchronization**

Open candidates insert one row. Active candidates update in place, immediately escalate level, keep `max_level`, and reset recovery count. Evaluated normal metrics increment recovery count and close at 3. Missing metrics do not count as recovery samples.

- [ ] **Step 5: Rebuild state from latest records**

After migration and demo-config seeding, read each point's sampling-time latest row, evaluate it once, and synchronize current state. Repeated rebuild calls must not create duplicate open events.

- [ ] **Step 6: Verify GREEN and commit**

Run: `python -m pytest tests/test_alarm_lifecycle.py tests/test_database.py tests/test_ingest.py -q`

Expected: all pass.

Commit: `git commit -m "feat: add alarm lifecycle and legacy migration"`

### Task 4: Four-level health assessment

**Files:**
- Create: `structguard_web/structguard/health.py`
- Modify: `structguard_web/structguard/database.py`
- Create: `structguard_web/tests/test_health.py`
- Modify: `structguard_web/tests/test_database.py`

**Interfaces:**
- Produces: `assess_health(connection, now=None, stale_minutes=15) -> dict`.
- `build_report` returns existing fields plus `health_grade`, `health_label`, `assessment_status`, `assessment_time`, `component_health`, and `rationale`.

- [ ] **Step 1: Write failing Table 11 tests**

Use small database fixtures to assert:

```python
assert assess_case(component_levels=[], overall_levels=[])["grade"] == "Ⅰ"
assert assess_case(component_levels=[1], overall_levels=[])["grade"] == "Ⅱ"
assert assess_case(component_levels=[2], overall_levels=[])["grade"] == "Ⅲ"
assert assess_case(component_levels=[3], overall_levels=[])["grade"] == "Ⅳ"
assert assess_case(component_levels=[], overall_levels=[2])["grade"] == "Ⅱ"
assert assess_case(component_levels=[], overall_levels=[2, 2])["grade"] == "Ⅲ"
assert assess_case(component_levels=[], overall_levels=[3])["grade"] == "Ⅲ"
assert assess_case(component_levels=[], overall_levels=[3, 3])["grade"] == "Ⅳ"
```

Also assert critical-overall level 2 yields III, system alarms do not change grade, and no fresh configured structural data yields `assessment_status="insufficient_data"`, `grade=None`, `score=None`.

- [ ] **Step 2: Verify RED**

Run: `python -m pytest tests/test_health.py -q`

Expected: import failure for missing health module.

- [ ] **Step 3: Implement component and overall grading**

Use display mapping `{"Ⅰ": 100, "Ⅱ": 85, "Ⅲ": 60, "Ⅳ": 30}` only after a valid grade is determined. Group active health-affecting component alarms by `component_id`, calculate each component from its maximum level, calculate overall rules from active overall alarms, and choose the worse of overall and component grades.

Freshness checks use the latest configured metric's `recorded_at`; stale or missing required values populate `gaps` and return insufficient data. III/IV advice must require expert review.

- [ ] **Step 4: Replace heuristic build_report scoring**

Remove average historical risk and historical open-count penalties. Count only current open alarms for dashboard metrics and merge `assess_health` output into the report.

- [ ] **Step 5: Verify GREEN and commit**

Run: `python -m pytest tests/test_health.py tests/test_database.py -q`

Expected: all pass.

Commit: `git commit -m "feat: assess four-level bridge health"`

### Task 5: API, alarm center, and health UI

**Files:**
- Modify: `structguard_web/structguard/routes.py`
- Modify: `structguard_web/structguard/database.py`
- Modify: `structguard_web/templates/dashboard.html`
- Modify: `structguard_web/templates/alarms.html`
- Modify: `structguard_web/static/js/charts.js`
- Modify: `structguard_web/static/js/main.js`
- Modify: `structguard_web/static/css/style.css`
- Modify: `structguard_web/tests/test_app.py`
- Modify: `structguard_web/tests/test_frontend_contract.py`

**Interfaces:**
- Adds `POST /api/alarms/<int:alarm_id>/handle` with JSON `{ "action": "..." }`.
- Adds `GET /api/config/metrics` and `PUT /api/config/metrics/<point_id>/<metric>`.
- Keeps current `/api/alarms`, `/api/report`, and `/api/dashboard` paths.

- [ ] **Step 1: Write failing API and frontend contract tests**

Test that handling records action and returns 200, blank action returns 400, missing alarm returns 404, config listing exposes demo status, and updating thresholds validates level ordering. Frontend contracts must require hooks for grade, label, assessment status, level/category/start/end/occurrences/handling/advice columns, and a handling button.

- [ ] **Step 2: Verify RED**

Run: `python -m pytest tests/test_app.py tests/test_frontend_contract.py -q`

Expected: missing routes/hooks fail.

- [ ] **Step 3: Implement routes and query filters**

Alarm filters support `active`, `recovered`, `processed`, and `legacy`. Config PUT accepts only known fields, numeric thresholds or null, `demo|approved`, and validates each level's lower/upper ordering before one transactional update.

- [ ] **Step 4: Update UI**

Dashboard emphasizes grade and label, with score marked “展示分”; insufficient data shows `--` and gap guidance. Alarm center shows standardized level, category, current value, start/end, occurrences, active state, handling state, and advice. A “记录处理” button prompts for a non-empty measure, calls the handling endpoint, then refreshes.

Add an HTML-escape helper before interpolating API strings into `innerHTML`.

- [ ] **Step 5: Verify GREEN, run full web tests, and commit**

Run: `python -m pytest tests/test_app.py tests/test_frontend_contract.py -q`

Run: `python -m pytest -q`

Expected: all tests pass.

Commit: `git commit -m "feat: expose health grades and alarm handling"`

### Task 6: Backup and migrate the live database

**Files:**
- Runtime only: `structguard_web/structguard.db`
- Runtime only: `structguard_web/backups/structguard-<timestamp>.db`

- [ ] **Step 1: Create a SQLite online backup and verify `PRAGMA integrity_check=ok`**

- [ ] **Step 2: Run the idempotent migration twice**

Expected: old open alarms become closed legacy records, no duplicate active alarm exists, configs are seeded from latest observed fields, and the second run changes no lifecycle counts.

- [ ] **Step 3: Verify live report and alarm APIs using a Flask test client**

Assert HTTP 200, health result contains grade/status, active alarm uniqueness holds, and system alarms have `affects_health=0`.

### Task 7: Create the implementable Word guide

**Files:**
- Create: `structguard_web/docs/StructGuard健康度评估与报警闭环实施说明.docx`
- Create temporarily: `tmp/docs/standard-health-alarm/` builder and render outputs; remove after QA.

- [ ] **Step 1: Read document creation references**

Read `tasks/create_edit.md`, `tasks/verify_render.md`, `references/design_presets.md`, and `references/header_templates.md`. Select `compact_reference_guide` and an appropriate restrained technical-report header.

- [ ] **Step 2: Build the DOCX with bundled Python**

Include: executive summary, clause mapping, compliance boundary, data model, demo threshold table, configuration API examples, lifecycle sequence, health decision table, migration SOP, operations checklist, tests, and formal-deployment sign-off checklist. Use real Word heading/list styles, explicit table geometry, page numbers, headers/footers, and source notes.

- [ ] **Step 3: Render to PNG and PDF for QA**

Run bundled `render_docx.py` with `--emit_pdf`. Inspect every page at 100% for clipping, table overflow, broken Chinese glyphs, spacing, headers, and page numbers. Fix and rerender until clean.

- [ ] **Step 4: Run structural/a11y audits and remove QA intermediates**

Run heading, table geometry, and accessibility audits. Preserve only the final DOCX in the repository.

- [ ] **Step 5: Commit the guide**

Commit: `git commit -m "docs: add health and alarm implementation guide"`

### Task 8: Final review and verification

**Files:** all changed source, tests, and final DOCX.

- [ ] **Step 1: Run fresh verification**

Run: `python -m pytest -q`

Run: `python -m compileall -q structguard scripts app.py` with a writable temporary pycache prefix.

Run: `git diff --check` and verify only `structguard.db` remains modified and unstaged in the main workspace.

- [ ] **Step 2: Review requirements line by line**

Confirm each design acceptance criterion is supported by a test, database assertion, API response, UI hook, or rendered document page.

- [ ] **Step 3: Complete the development branch**

Use `finishing-a-development-branch`; merge locally after user-approved verification, rerun all tests on `main`, then clean the owned worktree and branch.
