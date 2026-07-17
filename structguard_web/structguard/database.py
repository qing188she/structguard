"""SQLite schema and connection helpers."""

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .time_utils import canonical_timestamp


SCHEMA = """
CREATE TABLE IF NOT EXISTS monitor_data (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    point_id TEXT NOT NULL,
    recorded_at TEXT NOT NULL,
    strain REAL,
    displacement REAL,
    temperature REAL,
    vibration_peak REAL,
    vibration_rms_10min REAL,
    risk_level INTEGER,
    ack_ms INTEGER,
    cache_len INTEGER,
    cat1_state INTEGER,
    raw_json TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'legacy',
    request_id TEXT,
    service_id TEXT,
    received_at TEXT NOT NULL DEFAULT ''
    ,data_status TEXT NOT NULL DEFAULT 'valid'
    ,quality_issues TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS monitor_metric_config (
    point_id TEXT NOT NULL,
    metric TEXT NOT NULL,
    bridge_type TEXT NOT NULL DEFAULT 'generic',
    monitor_category TEXT NOT NULL,
    component_id TEXT NOT NULL,
    evaluation_scope TEXT NOT NULL,
    affects_health INTEGER NOT NULL DEFAULT 0,
    critical_overall INTEGER NOT NULL DEFAULT 0,
    level1_lower REAL,
    level1_upper REAL,
    level2_lower REAL,
    level2_upper REAL,
    level3_lower REAL,
    level3_upper REAL,
    enabled INTEGER NOT NULL DEFAULT 1,
    config_status TEXT NOT NULL DEFAULT 'demo',
    threshold_basis TEXT NOT NULL DEFAULT '',
    inspection_advice TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL,
    PRIMARY KEY(point_id, metric)
);
CREATE TABLE IF NOT EXISTS alarm_event (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    monitor_id INTEGER NOT NULL,
    point_id TEXT NOT NULL,
    alarm_type TEXT NOT NULL,
    severity TEXT NOT NULL,
    message TEXT NOT NULL,
    value REAL,
    occurred_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',
    FOREIGN KEY(monitor_id) REFERENCES monitor_data(id)
);
CREATE TABLE IF NOT EXISTS device_status (
    point_id TEXT PRIMARY KEY,
    cat1_state INTEGER,
    ack_ms INTEGER,
    cache_len INTEGER,
    last_seen TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_monitor_time ON monitor_data(recorded_at);
CREATE INDEX IF NOT EXISTS idx_monitor_point_time ON monitor_data(point_id, recorded_at);
CREATE INDEX IF NOT EXISTS idx_alarm_time ON alarm_event(occurred_at);
"""


def connect_database(path) -> sqlite3.Connection:
    connection = sqlite3.connect(Path(path), timeout=5)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")
    connection.execute("PRAGMA synchronous = NORMAL")
    connection.execute("PRAGMA busy_timeout = 5000")
    return connection


def _normalize_stored_timestamps(connection) -> int:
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


def migrate_database(connection) -> None:
    columns = {row[1] for row in connection.execute("PRAGMA table_info(monitor_data)")}
    additions = {
        "vibration_rms_10min": "REAL",
        "source": "TEXT NOT NULL DEFAULT 'legacy'",
        "request_id": "TEXT",
        "service_id": "TEXT",
        "received_at": "TEXT NOT NULL DEFAULT ''",
        "data_status": "TEXT NOT NULL DEFAULT 'valid'",
        "quality_issues": "TEXT NOT NULL DEFAULT ''",
    }
    with connection:
        for name, definition in additions.items():
            if name not in columns:
                connection.execute(f"ALTER TABLE monitor_data ADD COLUMN {name} {definition}")
        _normalize_stored_timestamps(connection)
        connection.execute(
            "UPDATE monitor_data SET received_at = recorded_at WHERE received_at = ''"
        )
        connection.execute("""CREATE UNIQUE INDEX IF NOT EXISTS uq_monitor_request_id
            ON monitor_data(request_id) WHERE request_id IS NOT NULL""")


def init_database(path) -> None:
    connection = connect_database(path)
    try:
        connection.executescript(SCHEMA)
        migrate_database(connection)
        connection.commit()
    finally:
        connection.close()


def backup_database(path, backup_dir=None) -> Path:
    source_path = Path(path)
    target_dir = Path(backup_dir) if backup_dir else source_path.parent / "backups"
    target_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    destination = target_dir / f"{source_path.stem}-{stamp}.db"
    source = connect_database(source_path)
    target = sqlite3.connect(destination)
    try:
        source.backup(target)
    finally:
        target.close()
        source.close()
    return destination


ALLOWED_HISTORY_FIELDS = {"strain", "displacement", "temperature", "vibration_peak", "risk_level", "ack_ms"}
RANGE_HOURS = {"1h": 1, "6h": 6, "24h": 24}


def _rows(cursor):
    return [dict(row) for row in cursor.fetchall()]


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


def history_records(connection, field, range_name, point_id=None):
    if field not in ALLOWED_HISTORY_FIELDS:
        raise ValueError("invalid history field")
    if range_name not in RANGE_HOURS:
        raise ValueError("invalid history range")
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=RANGE_HOURS[range_name])).isoformat()
    sql = f"""SELECT id, point_id, recorded_at, {field} AS value
        FROM monitor_data WHERE julianday(recorded_at) >= julianday(?)"""
    params = [cutoff]
    if point_id:
        sql += " AND point_id = ?"
        params.append(point_id)
    sql += " ORDER BY julianday(recorded_at), id"
    return _rows(connection.execute(sql, params))


def alarm_summary(connection, status=None):
    where, params = (" WHERE status = ?", [status]) if status else ("", [])
    items = _rows(connection.execute(
        "SELECT * FROM alarm_event" + where + " ORDER BY occurred_at DESC", params
    ))
    counts = {row["severity"]: row["count"] for row in connection.execute(
        "SELECT severity, COUNT(*) count FROM alarm_event" + where + " GROUP BY severity", params
    )}
    return {"total": len(items), "counts": counts, "items": items}


def build_report(connection):
    data_points = connection.execute("SELECT COUNT(*) FROM monitor_data").fetchone()[0]
    open_alarms = connection.execute("SELECT COUNT(*) FROM alarm_event WHERE status='open'").fetchone()[0]
    devices = connection.execute("SELECT COUNT(*) FROM device_status").fetchone()[0]
    online = connection.execute("SELECT COUNT(*) FROM device_status WHERE cat1_state=1").fetchone()[0]
    avg_risk = connection.execute("SELECT COALESCE(AVG(risk_level), 0) FROM monitor_data").fetchone()[0]
    health_score = max(0, round(100 - avg_risk * 22 - min(open_alarms, 10) * 2))
    advice = "保持常规巡检频率"
    if open_alarms >= 5 or avg_risk >= 1:
        advice = "建议安排重点复核并检查高风险测点"
    return {"data_points": data_points, "open_alarms": open_alarms, "devices": devices,
            "online_devices": online, "online_rate": round(online / devices * 100, 1) if devices else 0,
            "health_score": health_score, "advice": advice}
