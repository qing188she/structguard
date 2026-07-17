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
    metric TEXT,
    level INTEGER,
    max_level INTEGER,
    category TEXT NOT NULL DEFAULT 'legacy',
    evaluation_scope TEXT NOT NULL DEFAULT 'system',
    affects_health INTEGER NOT NULL DEFAULT 0,
    current_value REAL,
    peak_value REAL,
    started_at TEXT,
    last_occurred_at TEXT,
    ended_at TEXT,
    occurrence_count INTEGER NOT NULL DEFAULT 1,
    recovery_count INTEGER NOT NULL DEFAULT 0,
    handling_status TEXT NOT NULL DEFAULT 'unhandled',
    handling_action TEXT NOT NULL DEFAULT '',
    handled_at TEXT,
    inspection_advice TEXT NOT NULL DEFAULT '',
    threshold_basis TEXT NOT NULL DEFAULT '',
    legacy INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY(monitor_id) REFERENCES monitor_data(id)
);
CREATE TABLE IF NOT EXISTS device_status (
    point_id TEXT PRIMARY KEY,
    cat1_state INTEGER,
    ack_ms INTEGER,
    cache_len INTEGER,
    last_seen TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS schema_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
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
        has_alarm_table = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='alarm_event'"
        ).fetchone()
        alarm_columns = ({row[1] for row in connection.execute("PRAGMA table_info(alarm_event)")}
                         if has_alarm_table else set())
        legacy_alarm_schema = bool(has_alarm_table and "metric" not in alarm_columns)
        alarm_additions = {
            "metric": "TEXT", "level": "INTEGER", "max_level": "INTEGER",
            "category": "TEXT NOT NULL DEFAULT 'legacy'",
            "evaluation_scope": "TEXT NOT NULL DEFAULT 'system'",
            "affects_health": "INTEGER NOT NULL DEFAULT 0",
            "current_value": "REAL", "peak_value": "REAL", "started_at": "TEXT",
            "last_occurred_at": "TEXT", "ended_at": "TEXT",
            "occurrence_count": "INTEGER NOT NULL DEFAULT 1",
            "recovery_count": "INTEGER NOT NULL DEFAULT 0",
            "handling_status": "TEXT NOT NULL DEFAULT 'unhandled'",
            "handling_action": "TEXT NOT NULL DEFAULT ''", "handled_at": "TEXT",
            "inspection_advice": "TEXT NOT NULL DEFAULT ''",
            "threshold_basis": "TEXT NOT NULL DEFAULT ''",
            "legacy": "INTEGER NOT NULL DEFAULT 0",
        }
        if has_alarm_table:
            for name, definition in alarm_additions.items():
                if name not in alarm_columns:
                    connection.execute(f"ALTER TABLE alarm_event ADD COLUMN {name} {definition}")
            if legacy_alarm_schema:
                connection.execute("""UPDATE alarm_event SET status='closed', legacy=1,
                    category='legacy', handling_status='legacy', ended_at=occurred_at,
                    started_at=occurred_at, last_occurred_at=occurred_at,
                    current_value=value, peak_value=value""")
            connection.execute("""CREATE UNIQUE INDEX IF NOT EXISTS uq_active_alarm
                ON alarm_event(point_id, metric, alarm_type) WHERE status='open'""")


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


def rebuild_standard_alarm_state(connection):
    """Seed configs and rebuild active state once from each point's latest sample."""
    marker = "standard_alarm_rebuild_v1"
    if connection.execute("SELECT 1 FROM schema_meta WHERE key=?", (marker,)).fetchone():
        return False
    latest = latest_records(connection)
    if not latest:
        return False
    from .alarms import process_sample_alarms
    from .metric_config import ensure_demo_metric_configs

    with connection:
        for record in latest:
            ensure_demo_metric_configs(connection, record)
            process_sample_alarms(connection, record["id"], record)
        connection.execute(
            "INSERT INTO schema_meta(key, value) VALUES (?, ?)",
            (marker, datetime.now(timezone.utc).isoformat()),
        )
    return True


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
    filters = {
        "open": (" WHERE status='open'", []),
        "closed": (" WHERE status='closed' AND legacy=0", []),
        "handled": (" WHERE handling_status='handled'", []),
        "legacy": (" WHERE legacy=1", []),
    }
    where, params = filters.get(status, ("", []))
    items = _rows(connection.execute(
        "SELECT * FROM alarm_event" + where + " ORDER BY occurred_at DESC", params
    ))
    counts = {row["severity"]: row["count"] for row in connection.execute(
        "SELECT severity, COUNT(*) count FROM alarm_event" + where + " GROUP BY severity", params
    )}
    return {"total": len(items), "counts": counts, "items": items}


def handle_alarm(connection, alarm_id, action):
    action = str(action or "").strip()
    if not action:
        raise ValueError("handling action is required")
    handled_at = datetime.now(timezone.utc).isoformat()
    with connection:
        cursor = connection.execute("""UPDATE alarm_event SET handling_status='handled',
            handling_action=?, handled_at=? WHERE id=?""", (action, handled_at, alarm_id))
        if not cursor.rowcount:
            raise LookupError("alarm not found")
    return dict(connection.execute("SELECT * FROM alarm_event WHERE id=?", (alarm_id,)).fetchone())


def metric_configs(connection, point_id=None):
    if point_id:
        cursor = connection.execute(
            "SELECT * FROM monitor_metric_config WHERE point_id=? ORDER BY metric", (point_id,))
    else:
        cursor = connection.execute(
            "SELECT * FROM monitor_metric_config ORDER BY point_id, metric")
    return _rows(cursor)


CONFIG_UPDATE_FIELDS = {
    "bridge_type", "monitor_category", "component_id", "evaluation_scope",
    "affects_health", "critical_overall", "level1_lower", "level1_upper",
    "level2_lower", "level2_upper", "level3_lower", "level3_upper", "enabled",
    "config_status", "threshold_basis", "inspection_advice",
}


def update_metric_config(connection, point_id, metric, changes):
    values = {key: value for key, value in changes.items() if key in CONFIG_UPDATE_FIELDS}
    if not values:
        raise ValueError("no supported configuration fields")
    if values.get("config_status") not in (None, "demo", "approved"):
        raise ValueError("invalid config status")
    values["updated_at"] = datetime.now(timezone.utc).isoformat()
    assignments = ", ".join(f"{key}=?" for key in values)
    with connection:
        cursor = connection.execute(
            f"UPDATE monitor_metric_config SET {assignments} WHERE point_id=? AND metric=?",
            (*values.values(), point_id, metric),
        )
        if not cursor.rowcount:
            raise LookupError("metric configuration not found")
    return dict(connection.execute("""SELECT * FROM monitor_metric_config
        WHERE point_id=? AND metric=?""", (point_id, metric)).fetchone())


def build_report(connection):
    data_points = connection.execute("SELECT COUNT(*) FROM monitor_data").fetchone()[0]
    open_alarms = connection.execute("SELECT COUNT(*) FROM alarm_event WHERE status='open'").fetchone()[0]
    devices = connection.execute("SELECT COUNT(*) FROM device_status").fetchone()[0]
    online = connection.execute("SELECT COUNT(*) FROM device_status WHERE cat1_state=1").fetchone()[0]
    health_configs = connection.execute("""SELECT point_id, metric, config_status
        FROM monitor_metric_config WHERE enabled=1 AND affects_health=1""").fetchall()
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
    supported_metrics = {"risk_level", "strain", "displacement", "vibration_rms_10min"}
    fresh_complete = bool(health_configs)
    for config in health_configs:
        metric = config["metric"]
        if metric not in supported_metrics or not connection.execute(
            f"""SELECT 1 FROM monitor_data WHERE point_id=? AND {metric} IS NOT NULL
            AND julianday(recorded_at) >= julianday(?) LIMIT 1""",
            (config["point_id"], cutoff),
        ).fetchone():
            fresh_complete = False
            break
    active = connection.execute("""SELECT a.level, a.max_level, a.evaluation_scope,
        COALESCE(c.critical_overall, 0) critical_overall
        FROM alarm_event a LEFT JOIN monitor_metric_config c
        ON c.point_id=a.point_id AND c.metric=a.metric
        WHERE a.status='open' AND a.affects_health=1""").fetchall()
    grade = None
    assessment_status = "insufficient"
    advice = "尚无可用的结构指标配置和样本，不能形成健康度结论。"
    if fresh_complete:
        assessment_status = ("demo" if any(row["config_status"] == "demo"
                                             for row in health_configs) else "approved")
        levels = [row["max_level"] or row["level"] or 0 for row in active]
        level2 = sum(level == 2 for level in levels)
        level3 = sum(level >= 3 for level in levels)
        severe_component = any(
            (row["max_level"] or row["level"] or 0) >= 3
            and row["evaluation_scope"] == "component" for row in active
        )
        critical_level2 = any(
            (row["max_level"] or row["level"] or 0) >= 2 and row["critical_overall"]
            for row in active
        )
        if level3 >= 2 or severe_component:
            grade = "IV"
        elif level3 >= 1 or level2 >= 2 or critical_level2:
            grade = "III"
        elif level2 == 1 or any(level == 1 for level in levels):
            grade = "II"
        else:
            grade = "I"
        advice = "保持常规巡检频率。" if grade == "I" else "安排重点复核并检查异常测点。"
        if grade in {"III", "IV"}:
            advice += " 该结论需要专家研判。"
    health_score = {"I": 100, "II": 85, "III": 60, "IV": 30}.get(grade)
    return {"data_points": data_points, "open_alarms": open_alarms, "devices": devices,
            "online_devices": online,
            "online_rate": round(online / devices * 100, 1) if devices else 0,
            "health_grade": grade, "health_score": health_score,
            "assessment_status": assessment_status,
            "expert_review_required": grade in {"III", "IV"}, "advice": advice}
