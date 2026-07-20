"""Reset the local demo database to one active StructMonitor point."""

import sqlite3
from datetime import datetime
from pathlib import Path


ACTIVE_POINT_ID = "SG-GW-001"
SOURCE_PATTERN = "%_SG-GW-001"


def backup_database(db_path: Path) -> Path:
    backup_dir = db_path.parent / "backups"
    backup_dir.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    backup_path = backup_dir / f"{db_path.stem}-before-active-reset-{stamp}.db"
    source = sqlite3.connect(db_path)
    target = sqlite3.connect(backup_path)
    try:
        source.backup(target)
    finally:
        target.close()
        source.close()
    return backup_path


def compact_active_rows(connection: sqlite3.Connection) -> None:
    rows = [
        dict(row) for row in connection.execute(
            "SELECT * FROM monitor_data WHERE point_id=? ORDER BY id",
            (ACTIVE_POINT_ID,),
        )
    ]
    if not rows:
        return

    columns = [row[1] for row in connection.execute("PRAGMA table_info(monitor_data)")]
    keep_id = rows[-1]["id"]
    merged = {}
    for column in columns:
        if column == "id":
            continue
        value = None
        for row in rows:
            candidate = row.get(column)
            if candidate not in (None, ""):
                value = candidate
        merged[column] = value
    merged["point_id"] = ACTIVE_POINT_ID
    merged["recorded_at"] = max(row["recorded_at"] for row in rows if row.get("recorded_at"))
    received_values = [row["received_at"] for row in rows if row.get("received_at")]
    if received_values:
        merged["received_at"] = max(received_values)
    if not merged.get("received_at"):
        merged["received_at"] = merged["recorded_at"]
    if not merged.get("data_status"):
        merged["data_status"] = "valid"
    if merged.get("quality_issues") is None:
        merged["quality_issues"] = ""
    if merged.get("cat1_state") is None:
        merged["cat1_state"] = 1
    if not merged.get("source"):
        merged["source"] = "iotda"
    if not merged.get("raw_json"):
        merged["raw_json"] = "{}"

    assignments = ", ".join(f"{column}=?" for column in merged)
    connection.execute(
        f"UPDATE monitor_data SET {assignments} WHERE id=?",
        (*merged.values(), keep_id),
    )
    connection.execute(
        "DELETE FROM monitor_data WHERE point_id=? AND id<>?",
        (ACTIVE_POINT_ID, keep_id),
    )
    connection.execute(
        """INSERT OR REPLACE INTO device_status
        (point_id, cat1_state, ack_ms, cache_len, last_seen)
        VALUES (?, ?, ?, ?, ?)""",
        (
            ACTIVE_POINT_ID,
            merged.get("cat1_state"),
            merged.get("ack_ms"),
            merged.get("cache_len"),
            merged.get("received_at") or merged.get("recorded_at"),
        ),
    )


def reset_database(db_path: Path) -> dict:
    backup_path = backup_database(db_path)
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            connection.execute(
                "UPDATE monitor_data SET point_id=? WHERE point_id LIKE ?",
                (ACTIVE_POINT_ID, SOURCE_PATTERN),
            )
            connection.execute(
                "UPDATE alarm_event SET point_id=? WHERE point_id LIKE ?",
                (ACTIVE_POINT_ID, SOURCE_PATTERN),
            )
            connection.execute(
                "UPDATE device_status SET point_id=? WHERE point_id LIKE ?",
                (ACTIVE_POINT_ID, SOURCE_PATTERN),
            )
            connection.execute("DELETE FROM monitor_data WHERE point_id != ?", (ACTIVE_POINT_ID,))
            connection.execute("DELETE FROM alarm_event")
            connection.execute("DELETE FROM monitor_metric_config")
            connection.execute("DELETE FROM device_status WHERE point_id != ?", (ACTIVE_POINT_ID,))
            compact_active_rows(connection)

        return {
            "backup": str(backup_path),
            "monitor_data": connection.execute("SELECT COUNT(*) FROM monitor_data").fetchone()[0],
            "points": [
                row[0] for row in connection.execute(
                    "SELECT point_id FROM monitor_data ORDER BY point_id"
                )
            ],
            "devices": [
                dict(row) for row in connection.execute(
                    "SELECT * FROM device_status ORDER BY point_id"
                )
            ],
            "alarms": connection.execute("SELECT COUNT(*) FROM alarm_event").fetchone()[0],
        }
    finally:
        connection.close()


if __name__ == "__main__":
    print(reset_database(Path(__file__).resolve().parents[1] / "structguard.db"))
