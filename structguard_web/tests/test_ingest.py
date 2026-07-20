import json
import sqlite3

import pytest

from structguard.alarms import evaluate_alarms
from structguard.database import init_database
from structguard.ingest import ingest_payload, normalize_iotda, parse_iotda


BASE = {
    "point_id": "P-01",
    "strain": 126.4,
    "displacement": 3.2,
    "temperature": 24.8,
    "vibration_peak": 0.91,
    "risk_level": 2,
    "ack_ms": 1250,
    "cache_len": 3,
    "cat1_state": 0,
}


@pytest.mark.parametrize(
    "payload",
    [
        {"services": [{"properties": BASE}]},
        {"properties": BASE},
        BASE,
    ],
)
def test_parse_supported_iotda_shapes(payload):
    parsed = parse_iotda(payload)
    assert parsed["point_id"] == "P-01"
    assert parsed["strain"] == 126.4
    assert parsed["risk_level"] == 2


def test_services_merge_in_order():
    parsed = parse_iotda({"services": [
        {"properties": {"point_id": "P-01", "strain": 1}},
        {"properties": {"strain": 2}},
    ]})
    assert parsed["strain"] == 2.0


def test_all_alarm_rules_can_fire_together():
    alarms = evaluate_alarms(BASE)
    assert {item["alarm_type"] for item in alarms} == {
        "structure_risk", "latency", "cache", "offline"
    }


def test_ingest_saves_raw_json_and_updates_device(tmp_path):
    db_path = tmp_path / "test.db"
    init_database(db_path)
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    result = ingest_payload(connection, {"properties": BASE})

    row = connection.execute("SELECT * FROM monitor_data").fetchone()
    device = connection.execute("SELECT * FROM device_status").fetchone()
    count = connection.execute("SELECT COUNT(*) FROM alarm_event").fetchone()[0]

    assert result["record"]["id"] == row["id"]
    assert json.loads(row["raw_json"])["properties"]["point_id"] == "P-01"
    assert device["point_id"] == "P-01"
    assert device["cat1_state"] == 0
    assert count == 4


def test_missing_fields_are_nullable(tmp_path):
    db_path = tmp_path / "test.db"
    init_database(db_path)
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    ingest_payload(connection, {"properties": {"point_id": "P-02"}})
    row = connection.execute("SELECT * FROM monitor_data").fetchone()
    assert row["strain"] is None
    assert connection.execute("SELECT COUNT(*) FROM alarm_event").fetchone()[0] == 0


def test_huawei_notification_envelope_maps_metadata_and_time():
    payload = {
        "resource": "device.property",
        "event": "report",
        "event_time": "20260707T010203Z",
        "event_time_ms": "2026-07-07T01:02:03.456Z",
        "request_id": "cloud-message-001",
        "notify_data": {
            "header": {"device_id": "CLOUD-DEVICE-01"},
            "body": {"services": [{
                "service_id": "bridge_monitor",
                "properties": {"strain": 135.2, "cat1_state": 1},
                "event_time": "2026-07-07T01:02:02.000Z",
            }]},
        },
    }
    normalized = normalize_iotda(payload)
    assert normalized["record"]["point_id"] == "CLOUD-DEVICE-01"
    assert normalized["record"]["strain"] == 135.2
    assert normalized["record"]["recorded_at"] == "2026-07-07T01:02:02+00:00"
    assert normalized["request_id"] == "cloud-message-001"
    assert normalized["service_id"] == "bridge_monitor"


def test_huawei_notification_prefers_node_id_for_display_point_id():
    payload = {
        "resource": "device.property",
        "event": "report",
        "notify_data": {
            "header": {
                "device_id": "6a48ff9ccbb0cf6bb96be0b7_SG-GW-001",
                "node_id": "SG-GW-001",
            },
            "body": {"services": [{
                "service_id": "StructMonitor",
                "properties": {"seq": 1024, "strain_ue": 125.4},
            }]},
        },
    }

    parsed = parse_iotda(payload)

    assert parsed["point_id"] == "SG-GW-001"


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


def test_huawei_test_value_falls_back_to_strain():
    parsed = parse_iotda({
        "resource": "device.property",
        "event": "report",
        "notify_data": {
            "header": {"device_id": "SG-GW-001"},
            "body": {"services": [{
                "service_id": "StructMonitor",
                "properties": {"point_id": "P-01", "test_value": 56.78},
            }]},
        },
    })

    assert parsed["strain"] == 56.78


def test_structmonitor_model_fields_map_to_core_record_and_metadata():
    parsed = parse_iotda({"properties": {
        "point_id": "SG-01",
        "sample_ts": 1783600466,
        "temperature_c": 26.5,
        "humidity_pct": 72.4,
        "strain_ue": 143.2,
        "vib_peak_g": 0.56,
        "vib_rms_g": 0.18,
        "alarm_level": 2,
        "pending_count": 4,
        "cloud_state": 1,
        "msg_type": "feature",
        "boot_id": "boot-42",
        "seq": 7,
        "time_valid": True,
        "ack_req": False,
        "replay": True,
        "retry_count": 3,
        "valid_mask": 63,
        "alarm_code": 0,
        "cat1_csq": 21,
        "rssi_dbm": -67,
        "ip_state": 1,
        "acc_x_g": 0.01,
        "gyro_z_dps": 0.2,
        "roll_deg": 1.4,
        "pitch_deg": -0.8,
    }})

    assert parsed["recorded_at"] == "2026-07-09T12:34:26+00:00"
    assert parsed["temperature"] == 26.5
    assert parsed["strain"] == 143.2
    assert parsed["vibration_peak"] == 0.56
    assert parsed["vibration_rms_10min"] == 0.18
    assert parsed["risk_level"] == 2
    assert parsed["cache_len"] == 4
    assert parsed["cat1_state"] == 1
    assert parsed["humidity_pct"] == 72.4
    assert parsed["msg_type"] == "feature"
    assert parsed["boot_id"] == "boot-42"
    assert parsed["seq"] == 7
    assert parsed["time_valid"] == 1
    assert parsed["ack_req"] == 0
    assert parsed["replay"] == 1
    assert parsed["retry_count"] == 3
    assert parsed["valid_mask"] == 63
    assert parsed["cat1_csq"] == 21
    assert parsed["rssi_dbm"] == -67
    assert parsed["ip_state"] == 1
    assert parsed["acc_x_g"] == 0.01
    assert parsed["gyro_z_dps"] == 0.2
    assert parsed["roll_deg"] == 1.4
    assert parsed["pitch_deg"] == -0.8


def test_huawei_notification_uses_cloud_event_time_ahead_of_stale_sample_ts():
    parsed = parse_iotda({
        "resource": "device.property",
        "event": "report",
        "event_time": "20260720T054807Z",
        "notify_data": {
            "header": {"node_id": "SG-GW-001"},
            "body": {"services": [{
                "service_id": "StructMonitor",
                "event_time": "20260720T054807Z",
                "properties": {"sample_ts": 1784454000, "time_valid": True},
            }]},
        },
    })

    assert parsed["recorded_at"] == "2026-07-20T05:48:07+00:00"


def test_request_id_is_idempotent(tmp_path):
    db_path = tmp_path / "dedupe.db"
    init_database(db_path)
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    payload = {
        "request_id": "same-message",
        "properties": {"point_id": "P-01", "risk_level": 1},
    }
    first = ingest_payload(connection, payload, source="iotda")
    second = ingest_payload(connection, payload, source="iotda")
    assert first["duplicate"] is False
    assert second["duplicate"] is True
    assert first["record"]["id"] == second["record"]["id"]
    assert connection.execute("SELECT COUNT(*) FROM monitor_data").fetchone()[0] == 1
    assert connection.execute("SELECT COUNT(*) FROM alarm_event").fetchone()[0] == 1
    row = connection.execute("SELECT source, request_id FROM monitor_data").fetchone()
    assert tuple(row) == ("iotda", "same-message")


def test_later_arrival_updates_device_status_even_when_sample_time_is_old(tmp_path):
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

    device = connection.execute(
        "SELECT * FROM device_status WHERE point_id='LATE-01'"
    ).fetchone()

    assert (device["cat1_state"], device["ack_ms"]) == (0, 900)
    assert device["last_seen"] != "2026-07-17T07:00:00+00:00"


def test_invalid_numeric_input_is_flagged_and_not_saved_as_nan(tmp_path):
    db_path = tmp_path / "quality.db"
    init_database(db_path)
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row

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
    db_path = tmp_path / "config.db"
    init_database(db_path)
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row

    ingest_payload(connection, {"properties": {
        "point_id": "CONFIG-01", "strain": 120, "risk_level": 0,
    }})

    rows = connection.execute("""SELECT metric, config_status
        FROM monitor_metric_config WHERE point_id='CONFIG-01' ORDER BY metric""").fetchall()
    assert [tuple(row) for row in rows] == [
        ("risk_level", "demo"), ("strain", "demo"),
    ]
