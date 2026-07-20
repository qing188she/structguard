"""Repair existing StructMonitor rows after split-packet ingestion changes."""

import json
import shutil
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from structguard.ingest import MODEL_FIELDS
from structguard.time_utils import canonical_timestamp


CORE_FIELDS = [
    "strain", "displacement", "temperature", "vibration_peak",
    "vibration_rms_10min", "risk_level", "ack_ms", "cache_len", "cat1_state",
]


def backup_database(db_path: Path) -> Path:
    backup_dir = db_path.parent / "backups"
    backup_dir.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    backup_path = backup_dir / f"{db_path.stem}-before-packet-repair-{stamp}.db"
    source = sqlite3.connect(db_path)
    try:
        target = sqlite3.connect(backup_path)
        try:
            source.backup(target)
        finally:
            target.close()
    except sqlite3.OperationalError:
        shutil.copy2(db_path, backup_path)
    finally:
        source.close()
    return backup_path


def notification_time(raw_json: str) -> str | None:
    try:
        payload = json.loads(raw_json)
    except (TypeError, ValueError):
        return None
    if not isinstance(payload, dict):
        return None
    services = (((payload.get("notify_data") or {}).get("body") or {}).get("services") or [])
    service_time = None
    if services and isinstance(services[0], dict):
        service_time = services[0].get("event_time")
    return canonical_timestamp(service_time or payload.get("event_time_ms") or payload.get("event_time"))


def coalesce_group(connection: sqlite3.Connection, rows: list[dict]) -> int:
    keep = rows[-1]
    merged = dict(keep)
    for field in [*CORE_FIELDS, *MODEL_FIELDS]:
        for row in rows:
            value = row.get(field)
            if value not in (None, ""):
                merged[field] = value
    times = [row["recorded_at"] for row in rows if row.get("recorded_at")]
    if times:
        merged["recorded_at"] = max(times)
    received = [row["received_at"] for row in rows if row.get("received_at")]
    if received:
        merged["received_at"] = max(received)
    if merged.get("cat1_state") is None:
        merged["cat1_state"] = 1
    assignments = ", ".join(f"{field}=?" for field in merged if field != "id")
    values = [value for field, value in merged.items() if field != "id"]
    connection.execute(
        f"UPDATE monitor_data SET {assignments} WHERE id=?",
        (*values, keep["id"]),
    )
    ids_to_delete = [row["id"] for row in rows if row["id"] != keep["id"]]
    if ids_to_delete:
        placeholders = ", ".join("?" for _ in ids_to_delete)
        connection.execute(f"DELETE FROM monitor_data WHERE id IN ({placeholders})", ids_to_delete)
    return keep["id"]


def repair_database(db_path: Path) -> dict:
    backup_path = backup_database(db_path)
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            for row in connection.execute("SELECT id, raw_json FROM monitor_data"):
                timestamp = notification_time(row["raw_json"])
                if timestamp:
                    connection.execute(
                        "UPDATE monitor_data SET recorded_at=? WHERE id=?",
                        (timestamp, row["id"]),
                    )

            groups = {}
            rows = [dict(row) for row in connection.execute(
                "SELECT * FROM monitor_data ORDER BY point_id, sample_ts, id"
            )]
            for row in rows:
                if row.get("sample_ts") is None:
                    continue
                key = (row["point_id"], row.get("boot_id"), row.get("sample_ts"))
                groups.setdefault(key, []).append(row)
            kept = []
            for group_rows in groups.values():
                if len(group_rows) > 1:
                    kept.append(coalesce_group(connection, group_rows))

            connection.execute("DELETE FROM device_status")
            latest_rows = connection.execute("""SELECT m.* FROM monitor_data m
                WHERE m.id = (
                  SELECT candidate.id FROM monitor_data candidate
                  WHERE candidate.point_id = m.point_id
                  ORDER BY julianday(candidate.received_at) IS NULL,
                           julianday(candidate.received_at) DESC,
                           julianday(candidate.recorded_at) DESC, candidate.id DESC
                  LIMIT 1
                )
                ORDER BY m.point_id""").fetchall()
            for latest in latest_rows:
                connection.execute(
                    """INSERT INTO device_status(point_id, cat1_state, ack_ms, cache_len, last_seen)
                    VALUES (?, ?, ?, ?, ?)""",
                    (
                        latest["point_id"],
                        latest["cat1_state"],
                        latest["ack_ms"],
                        latest["cache_len"],
                        latest["received_at"] or latest["recorded_at"],
                    ),
                )
        return {
            "backup": str(backup_path),
            "rows": connection.execute("SELECT COUNT(*) FROM monitor_data").fetchone()[0],
            "latest": dict(connection.execute("""SELECT id, point_id, recorded_at, received_at,
                seq, strain, temperature_c, humidity_pct, vib_peak_g, roll_deg
                FROM monitor_data ORDER BY julianday(received_at) DESC, id DESC LIMIT 1""").fetchone()),
        }
    finally:
        connection.close()


if __name__ == "__main__":
    print(repair_database(Path(__file__).resolve().parents[1] / "structguard.db"))
