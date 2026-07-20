"""IoTDA payload normalization and transactional persistence."""

import json
import math
from datetime import datetime, timezone

from .alarms import process_sample_alarms
from .time_utils import canonical_timestamp
from .metric_config import ensure_demo_metric_configs


FLOAT_FIELDS = {
    "strain", "displacement", "temperature", "vibration_peak",
    "vibration_rms_10min", "temperature_c", "humidity_pct", "strain_ue",
    "acc_x_g", "acc_y_g", "acc_z_g", "gyro_x_dps", "gyro_y_dps",
    "gyro_z_dps", "roll_deg", "pitch_deg", "vib_rms_g", "vib_peak_g",
}
INT_FIELDS = {
    "risk_level", "ack_ms", "cache_len", "cat1_state", "seq",
    "sample_ts", "retry_count", "valid_mask", "alarm_level",
    "alarm_code", "cat1_csq", "rssi_dbm", "ip_state", "cloud_state",
    "pending_count",
}
BOOL_FIELDS = {"time_valid", "ack_req", "replay"}
TEXT_FIELDS = {"msg_type", "proto_ver", "boot_id"}
FIELD_ALIASES = {
    "strain": ("strain_ue", "test_value"),
    "temperature": ("temperature_c",),
    "vibration_peak": ("vib_peak_g",),
    "vibration_rms_10min": ("vib_rms_g",),
    "risk_level": ("alarm_level",),
    "cache_len": ("pending_count",),
}
MODEL_FIELDS = [
    "seq", "msg_type", "proto_ver", "boot_id", "sample_ts", "time_valid",
    "ack_req", "retry_count", "replay", "temperature_c", "humidity_pct",
    "strain_ue", "acc_x_g", "acc_y_g", "acc_z_g", "gyro_x_dps",
    "gyro_y_dps", "gyro_z_dps", "roll_deg", "pitch_deg", "vib_rms_g",
    "vib_peak_g", "valid_mask", "alarm_level", "alarm_code", "cat1_csq",
    "rssi_dbm", "ip_state", "cloud_state", "pending_count",
]


def _number(value, caster):
    if value in (None, ""):
        return None
    try:
        parsed = caster(value)
        if isinstance(parsed, float) and not math.isfinite(parsed):
            return None
        return parsed
    except (TypeError, ValueError):
        return None


def _boolean(value):
    if value in (None, ""):
        return None
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)):
        return 1 if value else 0
    normalized = str(value).strip().lower()
    if normalized in {"true", "1", "yes", "y"}:
        return 1
    if normalized in {"false", "0", "no", "n"}:
        return 0
    return None


def _unix_timestamp(value):
    if isinstance(value, bool) or value in (None, ""):
        return None
    if isinstance(value, str) and not (value.isdigit() and len(value) <= 10):
        return None
    try:
        numeric = int(value)
    except (TypeError, ValueError):
        return None
    try:
        return datetime.fromtimestamp(numeric, timezone.utc).isoformat()
    except (OverflowError, OSError, ValueError):
        return None


def _timestamp(*values):
    for value in values:
        unix_time = _unix_timestamp(value)
        if unix_time:
            return unix_time
        normalized = canonical_timestamp(value)
        if normalized:
            return normalized
    return datetime.now(timezone.utc).isoformat()


def parse_iotda(payload: dict) -> dict:
    return normalize_iotda(payload)["record"]


def normalize_iotda(payload: dict) -> dict:
    if not isinstance(payload, dict):
        raise ValueError("payload must be a JSON object")
    source = {}
    request_id = payload.get("request_id")
    service_id = None
    service_time = None
    fallback_point_id = None
    notification_time = payload.get("event_time_ms") or payload.get("event_time")

    is_notification = any(key in payload for key in ("resource", "event", "notify_data"))
    if is_notification:
        if payload.get("resource") != "device.property" or payload.get("event") != "report":
            raise ValueError("unsupported IoTDA notification")
        notify_data = payload.get("notify_data")
        if not isinstance(notify_data, dict):
            raise ValueError("invalid IoTDA notify_data")
        header = notify_data.get("header") or {}
        body = notify_data.get("body") or {}
        if not isinstance(header, dict) or not isinstance(body, dict):
            raise ValueError("invalid IoTDA notification body")
        fallback_point_id = header.get("node_id") or header.get("device_id")
        services = body.get("services")
    else:
        services = payload.get("services")

    if isinstance(services, list):
        for service in services:
            if isinstance(service, dict) and isinstance(service.get("properties"), dict):
                source.update(service["properties"])
                service_id = service.get("service_id") or service_id
                service_time = service.get("event_time") or service_time
    elif isinstance(payload.get("properties"), dict):
        source.update(payload["properties"])
    else:
        source.update(payload)

    record = {"point_id": str(
        source.get("point_id") or source.get("device_id") or fallback_point_id or "UNKNOWN"
    )}
    quality_issues = []
    for field in FLOAT_FIELDS:
        value = source.get(field)
        for alias in FIELD_ALIASES.get(field, ()):
            if value not in (None, ""):
                break
            value = source.get(alias)
        record[field] = _number(value, float)
        if value not in (None, "") and record[field] is None:
            quality_issues.append(field)
    for field in INT_FIELDS:
        value = source.get(field)
        for alias in FIELD_ALIASES.get(field, ()):
            if value not in (None, ""):
                break
            value = source.get(alias)
        record[field] = _number(value, int)
        if value not in (None, "") and record[field] is None:
            quality_issues.append(field)
    for field in BOOL_FIELDS:
        value = source.get(field)
        record[field] = _boolean(value)
        if value not in (None, "") and record[field] is None:
            quality_issues.append(field)
    for field in TEXT_FIELDS:
        value = source.get(field)
        record[field] = None if value in (None, "") else str(value)
    if record.get("cat1_state") is None and record.get("cloud_state") is not None:
        record["cat1_state"] = 1 if record["cloud_state"] == 1 else 0
    if record.get("cat1_state") is None and record.get("ip_state") is not None:
        record["cat1_state"] = 1 if record["ip_state"] == 1 else 0
    if is_notification:
        timestamp_values = (
            source.get("recorded_at"), source.get("event_time"),
            service_time, notification_time, source.get("sample_ts"),
        )
    else:
        timestamp_values = (
            source.get("recorded_at"), source.get("sample_ts"),
            source.get("event_time"), service_time, notification_time,
        )
    record["recorded_at"] = _timestamp(*timestamp_values)
    record["data_status"] = "invalid" if quality_issues else "valid"
    record["quality_issues"] = ",".join(quality_issues)
    return {"record": record, "request_id": request_id, "service_id": service_id}


def _merge_split_packet(connection, record):
    if record.get("seq") is None and record.get("sample_ts") is None:
        return record
    clauses = []
    params = [record["point_id"]]
    if record.get("seq") is not None:
        clauses.append("seq = ?")
        params.append(record["seq"])
    if record.get("sample_ts") is not None:
        clauses.append("sample_ts = ?")
        params.append(record["sample_ts"])
    identity_filter = " OR ".join(clauses)
    boot_filter = " AND (boot_id = ? OR boot_id IS NULL OR ? IS NULL)"
    params.extend([record.get("boot_id"), record.get("boot_id")])
    row = connection.execute(f"""SELECT * FROM monitor_data
        WHERE point_id = ? AND ({identity_filter}){boot_filter}
        ORDER BY id DESC LIMIT 1""", params).fetchone()
    if not row:
        return record
    merged = dict(record)
    existing = dict(row)
    for field in (
        "strain", "displacement", "temperature", "vibration_peak",
        "vibration_rms_10min", "risk_level", "ack_ms", "cache_len",
        "cat1_state", *MODEL_FIELDS,
    ):
        if merged.get(field) is None and existing.get(field) is not None:
            merged[field] = existing[field]
    if existing.get("recorded_at"):
        merged["recorded_at"] = max(merged["recorded_at"], existing["recorded_at"])
    return merged


def ingest_payload(connection, payload: dict, source="adapter") -> dict:
    normalized = normalize_iotda(payload)
    record = normalized["record"]
    request_id = normalized["request_id"]
    service_id = normalized["service_id"]
    if request_id:
        existing = connection.execute(
            "SELECT * FROM monitor_data WHERE request_id = ?", (request_id,)
        ).fetchone()
        if existing:
            return {"record": dict(existing), "alarms": [], "duplicate": True}
    received_at = datetime.now(timezone.utc).isoformat()
    with connection:
        record = _merge_split_packet(connection, record)
        cursor = connection.execute(
            """INSERT INTO monitor_data
            (point_id, recorded_at, strain, displacement, temperature, vibration_peak,
             vibration_rms_10min,
             risk_level, ack_ms, cache_len, cat1_state, raw_json, source,
             request_id, service_id, received_at, data_status, quality_issues,
             seq, msg_type, proto_ver, boot_id, sample_ts, time_valid, ack_req,
             retry_count, replay, temperature_c, humidity_pct, strain_ue,
             acc_x_g, acc_y_g, acc_z_g, gyro_x_dps, gyro_y_dps, gyro_z_dps,
             roll_deg, pitch_deg, vib_rms_g, vib_peak_g, valid_mask,
             alarm_level, alarm_code, cat1_csq, rssi_dbm, ip_state,
             cloud_state, pending_count)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (record["point_id"], record["recorded_at"], record["strain"],
             record["displacement"], record["temperature"], record["vibration_peak"],
             record["vibration_rms_10min"],
             record["risk_level"], record["ack_ms"], record["cache_len"],
             record["cat1_state"], json.dumps(payload, ensure_ascii=False), source,
             request_id, service_id, received_at, record["data_status"],
             record["quality_issues"], *(record[field] for field in MODEL_FIELDS)),
        )
        record_id = cursor.lastrowid
        ensure_demo_metric_configs(connection, record)
        alarms = process_sample_alarms(connection, record_id, record)
        connection.execute(
            """INSERT INTO device_status(point_id, cat1_state, ack_ms, cache_len, last_seen)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(point_id) DO UPDATE SET cat1_state=excluded.cat1_state,
            ack_ms=excluded.ack_ms, cache_len=excluded.cache_len, last_seen=excluded.last_seen
            WHERE julianday(device_status.last_seen) IS NULL
               OR julianday(excluded.last_seen) >= julianday(device_status.last_seen)""",
            (record["point_id"], record["cat1_state"], record["ack_ms"],
             record["cache_len"], record["recorded_at"]),
        )
    saved = {"id": record_id, **record, "source": source, "request_id": request_id,
             "service_id": service_id, "received_at": received_at}
    return {"record": saved, "alarms": alarms, "duplicate": False}
