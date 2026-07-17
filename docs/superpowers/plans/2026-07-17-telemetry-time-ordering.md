# Telemetry Time Ordering Fix Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Canonicalize telemetry timestamps, repair existing compact timestamps, and make latest/history/device-state behavior follow sampling time rather than arrival order.

**Architecture:** Add a focused timestamp utility shared by ingestion and database migration. Keep the existing schema, but compare timestamps through SQLite `julianday()` and guard device-state upserts against late samples. Apply the idempotent migration to the live database only after an online backup passes integrity checks.

**Tech Stack:** Python 3, Flask, SQLite, pytest, vanilla JavaScript/ECharts frontend contract.

## Global Constraints

- Preserve all telemetry rows and raw IoTDA JSON.
- Keep existing API response shapes, frontend appearance, and five-second polling unchanged.
- Store every newly accepted timestamp as extended UTC ISO 8601.
- Preserve unparseable historical values instead of guessing.
- Do not stage or commit `structguard_web/structguard.db`.
- Back up and integrity-check the live database before migrating it.

---

## File Structure

- Create `structguard_web/structguard/time_utils.py`: pure parsing and UTC canonicalization with no Flask or database dependencies.
- Modify `structguard_web/structguard/ingest.py`: use the shared canonicalizer and conditionally update device state.
- Modify `structguard_web/structguard/database.py`: migrate stored timestamps and query by chronological values.
- Modify `structguard_web/tests/test_ingest.py`: ingestion timestamp regression tests.
- Modify `structguard_web/tests/test_database.py`: migration, ordering, and state regression tests.

### Task 1: Canonicalize timestamps during ingestion

**Files:**
- Create: `structguard_web/structguard/time_utils.py`
- Modify: `structguard_web/structguard/ingest.py`
- Test: `structguard_web/tests/test_ingest.py`

**Interfaces:**
- Produces: `canonical_timestamp(value) -> str | None`, returning extended UTC ISO 8601 or `None` for missing/invalid input.
- Consumes: existing `_timestamp(*values) -> str` in `ingest.py`.

- [ ] **Step 1: Write failing compact and offset timestamp tests**

```python
def test_compact_huawei_time_is_canonical_utc_iso():
    parsed = parse_iotda({"properties": {
        "point_id": "P-01", "recorded_at": "20260709T123426Z",
    }})
    assert parsed["recorded_at"] == "2026-07-09T12:34:26+00:00"


def test_offset_time_is_converted_to_utc():
    parsed = parse_iotda({"properties": {
        "point_id": "P-01", "recorded_at": "2026-07-09T20:34:26+08:00",
    }})
    assert parsed["recorded_at"] == "2026-07-09T12:34:26+00:00"
```

- [ ] **Step 2: Run the tests and verify RED**

Run: `python -m pytest tests/test_ingest.py::test_compact_huawei_time_is_canonical_utc_iso tests/test_ingest.py::test_offset_time_is_converted_to_utc -q`

Expected: both tests fail because `_timestamp` returns the input strings unchanged.

- [ ] **Step 3: Add the pure canonicalizer and use it in ingestion**

```python
# structguard/time_utils.py
from datetime import datetime, timezone


def canonical_timestamp(value):
    if not value or value == "string":
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).isoformat()
```

```python
# structguard/ingest.py
from .time_utils import canonical_timestamp


def _timestamp(*values):
    for value in values:
        normalized = canonical_timestamp(value)
        if normalized:
            return normalized
    return datetime.now(timezone.utc).isoformat()
```

- [ ] **Step 4: Run ingestion tests and verify GREEN**

Run: `python -m pytest tests/test_ingest.py -q`

Expected: all ingestion tests pass, including canonical timestamp expectations.

- [ ] **Step 5: Commit Task 1**

```powershell
git add -- structguard_web/structguard/time_utils.py structguard_web/structguard/ingest.py structguard_web/tests/test_ingest.py
git commit -m "fix: canonicalize telemetry timestamps"
```

### Task 2: Migrate existing stored timestamps

**Files:**
- Modify: `structguard_web/structguard/database.py`
- Test: `structguard_web/tests/test_database.py`

**Interfaces:**
- Consumes: `canonical_timestamp(value) -> str | None` from Task 1.
- Produces: `_normalize_stored_timestamps(connection) -> int`, returning the number of updated field values; `migrate_database(connection)` remains the public migration entrypoint.

- [ ] **Step 1: Write a failing three-table idempotent migration test**

```python
def test_migration_normalizes_compact_times_across_related_tables(tmp_path):
    connection = database(tmp_path)
    with connection:
        cursor = connection.execute("""INSERT INTO monitor_data
            (point_id, recorded_at, raw_json, received_at)
            VALUES ('COMPACT-01', '20260709T123426Z', '{}', '2026-07-09T12:34:27+00:00')""")
        connection.execute("""INSERT INTO alarm_event
            (monitor_id, point_id, alarm_type, severity, message, occurred_at)
            VALUES (?, 'COMPACT-01', 'structure_risk', 'critical', 'risk', '20260709T123426Z')""",
            (cursor.lastrowid,))
        connection.execute("""INSERT INTO device_status
            (point_id, last_seen) VALUES ('COMPACT-01', '20260709T123426Z')""")

    migrate_database(connection)
    first = (
        connection.execute("SELECT recorded_at FROM monitor_data").fetchone()[0],
        connection.execute("SELECT occurred_at FROM alarm_event").fetchone()[0],
        connection.execute("SELECT last_seen FROM device_status").fetchone()[0],
    )
    migrate_database(connection)
    second = (
        connection.execute("SELECT recorded_at FROM monitor_data").fetchone()[0],
        connection.execute("SELECT occurred_at FROM alarm_event").fetchone()[0],
        connection.execute("SELECT last_seen FROM device_status").fetchone()[0],
    )
    assert first == second == ("2026-07-09T12:34:26+00:00",) * 3
```

- [ ] **Step 2: Run the migration test and verify RED**

Run: `python -m pytest tests/test_database.py::test_migration_normalizes_compact_times_across_related_tables -q`

Expected: failure showing compact strings remain unchanged.

- [ ] **Step 3: Implement idempotent stored timestamp normalization**

```python
from .time_utils import canonical_timestamp


def _normalize_stored_timestamps(connection):
    existing_tables = {row[0] for row in connection.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    )}
    updated = 0
    for table, column in (
        ("monitor_data", "recorded_at"),
        ("alarm_event", "occurred_at"),
        ("device_status", "last_seen"),
    ):
        if table not in existing_tables:
            continue
        changes = []
        for rowid, value in connection.execute(f"SELECT rowid, {column} FROM {table}"):
            normalized = canonical_timestamp(value)
            if normalized and normalized != value:
                changes.append((normalized, rowid))
        connection.executemany(
            f"UPDATE {table} SET {column} = ? WHERE rowid = ?", changes
        )
        updated += len(changes)
    return updated
```

Call `_normalize_stored_timestamps(connection)` inside the existing `with connection:` block in `migrate_database`, after schema-column additions and before creating the unique index.

- [ ] **Step 4: Run database tests and verify GREEN**

Run: `python -m pytest tests/test_database.py -q`

Expected: all database tests pass, including the legacy schema test where related tables may not exist.

- [ ] **Step 5: Commit Task 2**

```powershell
git add -- structguard_web/structguard/database.py structguard_web/tests/test_database.py
git commit -m "fix: migrate compact stored timestamps"
```

### Task 3: Use sampling time for latest, history, and device state

**Files:**
- Modify: `structguard_web/structguard/database.py`
- Modify: `structguard_web/structguard/ingest.py`
- Test: `structguard_web/tests/test_database.py`
- Test: `structguard_web/tests/test_ingest.py`

**Interfaces:**
- Consumes: canonical UTC `recorded_at` values from Task 1 and migrated historical values from Task 2.
- Produces: unchanged `latest_records(connection)` and `history_records(connection, field, range_name, point_id=None)` response shapes; guarded device-status conflict updates.

- [ ] **Step 1: Write separate failing tests for latest selection, chronological history, and state rollback**

```python
def test_latest_records_uses_sampling_time_not_arrival_id(tmp_path):
    connection = database(tmp_path)
    ingest_payload(connection, {"properties": {
        "point_id": "ORDER-01", "recorded_at": "2026-07-17T08:00:00Z", "strain": 200,
    }})
    ingest_payload(connection, {"properties": {
        "point_id": "ORDER-01", "recorded_at": "2026-07-17T07:00:00Z", "strain": 100,
    }})
    assert latest_records(connection)[0]["strain"] == 200


def test_history_orders_timezone_offsets_by_actual_instant(tmp_path):
    connection = database(tmp_path)
    now = datetime.now(timezone.utc)
    older = (now - timedelta(minutes=30)).astimezone(timezone(timedelta(hours=8)))
    newer = now - timedelta(minutes=15)
    with connection:
        for stamp, strain in ((older.isoformat(), 1), (newer.isoformat(), 2)):
            connection.execute("""INSERT INTO monitor_data
                (point_id, recorded_at, strain, raw_json, received_at)
                VALUES ('TZ-01', ?, ?, '{}', ?)""", (stamp, strain, stamp))
    assert [row["strain"] for row in history_records(connection, "strain", "1h", "TZ-01")] == [1, 2]
```

```python
def test_late_sample_does_not_roll_back_device_status(tmp_path):
    db_path = tmp_path / "late.db"
    init_database(db_path)
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    ingest_payload(connection, {"properties": {
        "point_id": "LATE-01", "recorded_at": "2026-07-17T08:00:00Z",
        "cat1_state": 1, "ack_ms": 100,
    }})
    ingest_payload(connection, {"properties": {
        "point_id": "LATE-01", "recorded_at": "2026-07-17T07:00:00Z",
        "cat1_state": 0, "ack_ms": 900,
    }})
    device = connection.execute("SELECT * FROM device_status WHERE point_id='LATE-01'").fetchone()
    assert (device["cat1_state"], device["ack_ms"], device["last_seen"]) == (
        1, 100, "2026-07-17T08:00:00+00:00",
    )
```

- [ ] **Step 2: Run the three tests and verify RED**

Run: `python -m pytest tests/test_database.py::test_latest_records_uses_sampling_time_not_arrival_id tests/test_database.py::test_history_orders_timezone_offsets_by_actual_instant tests/test_ingest.py::test_late_sample_does_not_roll_back_device_status -q`

Expected: latest and device-state assertions select the late old record; history order is reversed by textual sorting.

- [ ] **Step 3: Implement chronological queries**

```python
def latest_records(connection):
    return _rows(connection.execute("""
        SELECT m.* FROM monitor_data m
        WHERE m.id = (
          SELECT candidate.id FROM monitor_data candidate
          WHERE candidate.point_id = m.point_id
          ORDER BY julianday(candidate.recorded_at) IS NULL,
                   julianday(candidate.recorded_at) DESC, candidate.id DESC
          LIMIT 1
        )
        ORDER BY m.point_id
    """))
```

Build `history_records` with `WHERE julianday(recorded_at) >= julianday(?)` and finish it with `ORDER BY julianday(recorded_at), id`.

- [ ] **Step 4: Guard the device-status upsert**

Append this predicate to the existing `ON CONFLICT(point_id) DO UPDATE` clause:

```sql
WHERE julianday(device_status.last_seen) IS NULL
   OR julianday(excluded.last_seen) >= julianday(device_status.last_seen)
```

- [ ] **Step 5: Run targeted and full tests and verify GREEN**

Run: `python -m pytest tests/test_database.py tests/test_ingest.py -q`

Expected: all database and ingestion tests pass.

Run: `python -m pytest -q`

Expected: the full suite passes with zero failures.

- [ ] **Step 6: Commit Task 3**

```powershell
git add -- structguard_web/structguard/database.py structguard_web/structguard/ingest.py structguard_web/tests/test_database.py structguard_web/tests/test_ingest.py
git commit -m "fix: order telemetry by sampling time"
```

### Task 4: Back up, migrate, and verify the live database

**Files:**
- Modify at runtime only: `structguard_web/structguard.db` (never stage or commit)
- Create at runtime only: `structguard_web/backups/structguard-<timestamp>.db` (Git-ignored)

**Interfaces:**
- Consumes: `backup_database(path)` and `init_database(path)` from `structguard.database`.
- Produces: a verified backup path and an idempotently migrated live database.

- [ ] **Step 1: Create and integrity-check an online backup**

Run from `structguard_web`:

```powershell
python -c "from structguard.database import backup_database; print(backup_database('structguard.db'))"
```

Then open the emitted backup read-only and run `PRAGMA integrity_check`; expected output is `ok`.

- [ ] **Step 2: Run the idempotent migration on the live database**

```powershell
python -c "from structguard.database import init_database; init_database('structguard.db')"
```

Expected: exit code 0. Run it a second time; expected: exit code 0 with no further changes to canonical timestamps.

- [ ] **Step 3: Verify repaired records and chronological endpoints against a copied database**

Query IDs 388 and 389 and assert their `recorded_at` values contain hyphenated ISO dates and `+00:00`. Check related alarm and device status values. Create a test Flask app pointed at a temporary copy of the migrated database, request `/api/latest` and `/api/history`, and assert both return HTTP 200 with no compact timestamp at the history tail.

- [ ] **Step 4: Run final verification**

Run: `python -m pytest -q`

Expected: zero failures.

Run: `python -m compileall -q structguard scripts app.py`

Expected: exit code 0 and no output.

Run: `git diff --check` and `git status --short`.

Expected: no whitespace errors; `structguard_web/structguard.db` remains modified and unstaged, with no unintended files.
