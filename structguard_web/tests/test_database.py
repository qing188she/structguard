from datetime import datetime, timedelta, timezone

from structguard.database import (
    alarm_summary, backup_database, connect_database,
    history_records, init_database, latest_records, migrate_database,
    operational_stats, rebuild_standard_alarm_state,
)
from structguard.ingest import ingest_payload
from structguard.mock_data import seed_database


def database(tmp_path):
    path = tmp_path / "data.db"
    init_database(path)
    return connect_database(path)


def test_seed_is_idempotent(tmp_path):
    connection = database(tmp_path)
    assert seed_database(connection, 150) == 150
    assert seed_database(connection, 150) == 0
    assert connection.execute("SELECT COUNT(*) FROM monitor_data").fetchone()[0] == 150


def test_seed_preserves_existing_rows_and_only_adds_difference(tmp_path):
    connection = database(tmp_path)
    for index in range(79):
        ingest_payload(connection, {"properties": {
            "point_id": "EXISTING", "recorded_at": f"2026-01-01T00:{index % 60:02d}:00Z",
            "strain": index,
        }})
    before = [tuple(row) for row in connection.execute(
        "SELECT id, point_id, recorded_at, strain FROM monitor_data ORDER BY id"
    )]
    assert seed_database(connection, 150) == 71
    assert connection.execute("SELECT COUNT(*) FROM monitor_data").fetchone()[0] == 150
    after = [tuple(row) for row in connection.execute(
        "SELECT id, point_id, recorded_at, strain FROM monitor_data WHERE id <= 79 ORDER BY id"
    )]
    assert after == before


def test_seed_does_not_delete_rows_above_target(tmp_path):
    connection = database(tmp_path)
    for index in range(151):
        ingest_payload(connection, {"properties": {"point_id": f"X-{index}"}})
    assert seed_database(connection, 150) == 0
    assert connection.execute("SELECT COUNT(*) FROM monitor_data").fetchone()[0] == 151


def test_seed_covers_six_points_and_alarm_states(tmp_path):
    connection = database(tmp_path)
    seed_database(connection, 150)
    points = {row[0] for row in connection.execute("SELECT DISTINCT point_id FROM monitor_data")}
    assert {f"P-{index:02d}" for index in range(1, 7)} <= points
    assert connection.execute("SELECT COUNT(*) FROM monitor_data WHERE risk_level >= 1").fetchone()[0] > 0
    assert connection.execute("SELECT COUNT(*) FROM alarm_event").fetchone()[0] > 0
    assert connection.execute("SELECT COUNT(*) FROM monitor_data WHERE source='seed'").fetchone()[0] == 150


def test_queries_and_operational_stats_are_database_backed(tmp_path):
    connection = database(tmp_path)
    now = datetime.now(timezone.utc)
    for point, hours, risk in [("P-01", 0, 0), ("P-01", 2, 2), ("P-02", 0, 1)]:
        ingest_payload(connection, {"properties": {
            "point_id": point, "recorded_at": (now - timedelta(hours=hours)).isoformat(),
            "strain": 100 + risk, "risk_level": risk, "cat1_state": 1,
        }})
    assert len(latest_records(connection)) == 2
    assert len(history_records(connection, "strain", "1h")) == 2
    assert len(history_records(connection, "strain", "6h", "P-01")) == 2
    assert alarm_summary(connection)["total"] == 2
    stats = operational_stats(connection)
    assert stats["data_points"] == 3
    assert stats["open_alarms"] == 2


def test_latest_records_uses_arrival_time_for_realtime_state(tmp_path):
    connection = database(tmp_path)
    with connection:
        connection.execute("""INSERT INTO monitor_data
            (point_id, recorded_at, received_at, strain, raw_json)
            VALUES ('ORDER-01', '2026-07-17T08:00:00+00:00',
                    '2026-07-20T08:00:00+00:00', 200, '{}')""")
        connection.execute("""INSERT INTO monitor_data
            (point_id, recorded_at, received_at, strain, raw_json)
            VALUES ('ORDER-01', '2026-07-17T07:00:00+00:00',
                    '2026-07-20T08:01:00+00:00', 100, '{}')""")

    assert latest_records(connection)[0]["strain"] == 100


def test_split_structmonitor_packets_are_merged_for_latest_record(tmp_path):
    connection = database(tmp_path)
    header = {
        "device_id": "6a48ff9ccbb0cf6bb96be0b7_SG-GW-001",
        "node_id": "SG-GW-001",
    }
    ingest_payload(connection, {
        "resource": "device.property",
        "event": "report",
        "event_time": "20260720T052531Z",
        "notify_data": {"header": header, "body": {"services": [{
            "service_id": "StructMonitor",
            "properties": {"seq": 1024, "strain_ue": 125.4},
            "event_time": "20260720T052531Z",
        }]}},
    })
    ingest_payload(connection, {
        "resource": "device.property",
        "event": "report",
        "event_time": "20260720T052550Z",
        "notify_data": {"header": header, "body": {"services": [{
            "service_id": "StructMonitor",
            "properties": {
                "proto_ver": "1.0", "msg_type": 0, "boot_id": "7F3A91C2",
                "seq": 1024, "sample_ts": 1784452800, "time_valid": True,
                "ack_req": True, "retry_count": 0, "replay": False,
                "temperature_c": 26.8, "humidity_pct": 58.2,
            },
            "event_time": "20260720T052550Z",
        }]}},
    })

    latest = latest_records(connection)[0]

    assert latest["point_id"] == "SG-GW-001"
    assert latest["strain"] == 125.4
    assert latest["temperature"] == 26.8
    assert latest["humidity_pct"] == 58.2
    assert latest["msg_type"] == "0"
    assert latest["seq"] == 1024


def test_split_structmonitor_packets_merge_by_sample_time_when_seq_differs(tmp_path):
    connection = database(tmp_path)
    header = {"node_id": "SG-GW-001"}
    base = {
        "resource": "device.property",
        "event": "report",
        "notify_data": {"header": header, "body": {"services": []}},
    }
    first = {
        **base,
        "event_time": "20260720T054801Z",
        "notify_data": {"header": header, "body": {"services": [{
            "service_id": "StructMonitor",
            "event_time": "20260720T054801Z",
            "properties": {
                "boot_id": "7F3A91C2", "seq": 2000, "sample_ts": 1784454000,
                "strain_ue": 118.6, "temperature_c": 26.4, "humidity_pct": 56.8,
            },
        }]}},
    }
    second = {
        **base,
        "event_time": "20260720T054807Z",
        "notify_data": {"header": header, "body": {"services": [{
            "service_id": "StructMonitor",
            "event_time": "20260720T054807Z",
            "properties": {
                "boot_id": "7F3A91C2", "seq": 2001, "sample_ts": 1784454000,
                "roll_deg": -0.62, "pitch_deg": 0.47, "vib_rms_g": 0.011,
                "vib_peak_g": 0.034, "valid_mask": 31, "alarm_level": 0,
                "alarm_code": 0,
            },
        }]}},
    }

    ingest_payload(connection, first)
    ingest_payload(connection, second)
    latest = latest_records(connection)[0]

    assert latest["recorded_at"] == "2026-07-20T05:48:07+00:00"
    assert latest["strain"] == 118.6
    assert latest["temperature"] == 26.4
    assert latest["humidity_pct"] == 56.8
    assert latest["roll_deg"] == -0.62
    assert latest["vibration_peak"] == 0.034


def test_three_split_structmonitor_packets_merge_into_latest_arrival(tmp_path):
    connection = database(tmp_path)
    header = {"node_id": "SG-GW-001"}
    base = {
        "resource": "device.property",
        "event": "report",
        "notify_data": {"header": header, "body": {"services": []}},
    }
    packets = [
        {
            "event_time": "20260720T074646Z",
            "properties": {
                "boot_id": "7F3A91C2", "seq": 3003, "sample_ts": 1784455060,
                "strain_ue": 187.5, "temperature_c": 26.7, "humidity_pct": 57.9,
            },
        },
        {
            "event_time": "20260720T074653Z",
            "properties": {
                "boot_id": "7F3A91C2", "seq": 3004, "sample_ts": 1784455060,
                "roll_deg": -1.36, "pitch_deg": 0.94, "vib_peak_g": 0.079,
                "alarm_level": 1, "alarm_code": 1,
            },
        },
        {
            "event_time": "20260720T074700Z",
            "properties": {
                "proto_ver": "1.0", "msg_type": 1, "boot_id": "7F3A91C2",
                "seq": 3005, "sample_ts": 1784455060, "cat1_csq": 24,
                "rssi_dbm": -65, "ip_state": 1, "cloud_state": 1,
            },
        },
    ]
    for packet in packets:
        ingest_payload(connection, {
            **base,
            "event_time": packet["event_time"],
            "notify_data": {"header": header, "body": {"services": [{
                "service_id": "StructMonitor",
                "event_time": packet["event_time"],
                "properties": packet["properties"],
            }]}}},
        )

    latest = latest_records(connection)[0]

    assert latest["seq"] == 3005
    assert latest["strain"] == 187.5
    assert latest["temperature"] == 26.7
    assert latest["roll_deg"] == -1.36
    assert latest["alarm_code"] == 1
    assert latest["cloud_state"] == 1


def test_history_orders_timezone_offsets_by_actual_instant(tmp_path):
    connection = database(tmp_path)
    now = datetime.now(timezone.utc)
    older = (now - timedelta(minutes=30)).astimezone(
        timezone(timedelta(hours=8))
    )
    newer = now - timedelta(minutes=15)
    with connection:
        for stamp, strain in ((older.isoformat(), 1), (newer.isoformat(), 2)):
            connection.execute("""INSERT INTO monitor_data
                (point_id, recorded_at, strain, raw_json, received_at)
                VALUES ('TZ-01', ?, ?, '{}', ?)""", (stamp, strain, stamp))

    items = history_records(connection, "strain", "1h", "TZ-01")

    assert [row["value"] for row in items] == [1, 2]


def test_history_rejects_invalid_field(tmp_path):
    connection = database(tmp_path)
    try:
        history_records(connection, "drop table", "1h")
    except ValueError as error:
        assert "field" in str(error)
    else:
        raise AssertionError("invalid field accepted")


def test_legacy_database_migrates_without_changing_business_data(tmp_path):
    path = tmp_path / "legacy.db"
    connection = connect_database(path)
    connection.execute("""CREATE TABLE monitor_data (
        id INTEGER PRIMARY KEY AUTOINCREMENT, point_id TEXT NOT NULL,
        recorded_at TEXT NOT NULL, strain REAL, displacement REAL,
        temperature REAL, vibration_peak REAL, risk_level INTEGER,
        ack_ms INTEGER, cache_len INTEGER, cat1_state INTEGER,
        raw_json TEXT NOT NULL)""")
    connection.execute("""INSERT INTO monitor_data
        (point_id, recorded_at, strain, raw_json) VALUES ('OLD-01', '2026-01-01T00:00:00Z', 88.5, '{}')""")
    connection.commit()

    migrate_database(connection)

    columns = {row[1] for row in connection.execute("PRAGMA table_info(monitor_data)")}
    row = connection.execute("SELECT * FROM monitor_data WHERE id=1").fetchone()
    indexes = {row[1] for row in connection.execute("PRAGMA index_list(monitor_data)")}
    assert {"source", "request_id", "service_id", "received_at"} <= columns
    assert (row["point_id"], row["recorded_at"], row["strain"]) == (
        "OLD-01", "2026-01-01T00:00:00+00:00", 88.5
    )
    assert row["source"] == "legacy"
    assert row["received_at"] == row["recorded_at"]
    assert "uq_monitor_request_id" in indexes


def test_migration_normalizes_compact_times_across_related_tables(tmp_path):
    connection = database(tmp_path)
    with connection:
        cursor = connection.execute("""INSERT INTO monitor_data
            (point_id, recorded_at, raw_json, received_at)
            VALUES ('COMPACT-01', '20260709T123426Z', '{}',
                    '2026-07-09T12:34:27+00:00')""")
        connection.execute("""INSERT INTO alarm_event
            (monitor_id, point_id, alarm_type, severity, message, occurred_at)
            VALUES (?, 'COMPACT-01', 'structure_risk', 'critical', 'risk',
                    '20260709T123426Z')""", (cursor.lastrowid,))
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


def test_connection_enables_realtime_pragmas(tmp_path):
    connection = connect_database(tmp_path / "live.db")
    assert connection.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
    assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    assert connection.execute("PRAGMA busy_timeout").fetchone()[0] == 5000


def test_schema_supports_metric_configuration_and_quality(tmp_path):
    connection = database(tmp_path)
    monitor_columns = {
        row[1] for row in connection.execute("PRAGMA table_info(monitor_data)")
    }
    config_columns = {
        row[1] for row in connection.execute("PRAGMA table_info(monitor_metric_config)")
    }

    assert {"vibration_rms_10min", "data_status", "quality_issues"} <= monitor_columns
    assert {
        "point_id", "metric", "evaluation_scope", "affects_health",
        "level1_upper", "level2_upper", "level3_upper",
        "config_status", "inspection_advice",
    } <= config_columns


def test_schema_supports_structmonitor_model_columns(tmp_path):
    connection = database(tmp_path)
    monitor_columns = {
        row[1] for row in connection.execute("PRAGMA table_info(monitor_data)")
    }

    assert {
        "seq", "msg_type", "proto_ver", "boot_id", "sample_ts", "time_valid",
        "ack_req", "retry_count", "replay", "temperature_c", "humidity_pct",
        "strain_ue", "acc_x_g", "acc_y_g", "acc_z_g", "gyro_x_dps",
        "gyro_y_dps", "gyro_z_dps", "roll_deg", "pitch_deg", "vib_rms_g",
        "vib_peak_g", "valid_mask", "alarm_level", "alarm_code", "cat1_csq",
        "rssi_dbm", "ip_state", "cloud_state", "pending_count",
    } <= monitor_columns


def test_standard_alarm_rebuild_is_idempotent(tmp_path):
    connection = database(tmp_path)
    ingest_payload(connection, {"properties": {
        "point_id": "REBUILD-1", "strain": 190,
    }})
    connection.execute("DELETE FROM alarm_event")
    connection.execute("DELETE FROM monitor_metric_config")
    connection.commit()

    assert rebuild_standard_alarm_state(connection) is True
    snapshot = tuple(connection.execute("""SELECT COUNT(*), SUM(occurrence_count)
        FROM alarm_event""").fetchone())
    assert rebuild_standard_alarm_state(connection) is False
    assert tuple(connection.execute("""SELECT COUNT(*), SUM(occurrence_count)
        FROM alarm_event""").fetchone()) == snapshot


def test_backup_database_copies_existing_rows(tmp_path):
    path = tmp_path / "source.db"
    init_database(path)
    connection = connect_database(path)
    ingest_payload(connection, {"properties": {"point_id": "BACKUP-01"}})
    connection.close()
    backup = backup_database(path, tmp_path / "backups")
    copied = connect_database(backup)
    assert copied.execute("SELECT point_id FROM monitor_data").fetchone()[0] == "BACKUP-01"
