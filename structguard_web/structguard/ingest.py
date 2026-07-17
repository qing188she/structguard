"""IoTDA payload normalization and transactional persistence."""

import json
from datetime import datetime, timezone

from .alarms import evaluate_alarms
from .time_utils import canonical_timestamp


FLOAT_FIELDS = {"strain", "displacement", "temperature", "vibration_peak"}
INT_FIELDS = {"risk_level", "ack_ms", "cache_len", "cat1_state"}
FIELD_ALIASES = {
    "strain": ("test_value",),
}


def _number(value, caster):
    if value in (None, ""):
        return None
    try:
        return caster(value)
    except (TypeError, ValueError):
        return None


def _timestamp(*values):
    for value in values:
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
        fallback_point_id = header.get("device_id")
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
    for field in FLOAT_FIELDS:
        value = source.get(field)
        for alias in FIELD_ALIASES.get(field, ()):
            if value not in (None, ""):
                break
            value = source.get(alias)
        record[field] = _number(value, float)
    for field in INT_FIELDS:
        record[field] = _number(source.get(field), int)
    record["recorded_at"] = _timestamp(
        source.get("recorded_at"), source.get("event_time"), service_time, notification_time
    )
    return {"record": record, "request_id": request_id, "service_id": service_id}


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
    alarms = evaluate_alarms(record)
    received_at = datetime.now(timezone.utc).isoformat()
    with connection:
        cursor = connection.execute(
            """INSERT INTO monitor_data
            (point_id, recorded_at, strain, displacement, temperature, vibration_peak,
             risk_level, ack_ms, cache_len, cat1_state, raw_json, source,
             request_id, service_id, received_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (record["point_id"], record["recorded_at"], record["strain"],
             record["displacement"], record["temperature"], record["vibration_peak"],
             record["risk_level"], record["ack_ms"], record["cache_len"],
             record["cat1_state"], json.dumps(payload, ensure_ascii=False), source,
             request_id, service_id, received_at),
        )
        record_id = cursor.lastrowid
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
        for alarm in alarms:
            connection.execute(
                """INSERT INTO alarm_event
                (monitor_id, point_id, alarm_type, severity, message, value, occurred_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (record_id, record["point_id"], alarm["alarm_type"], alarm["severity"],
                 alarm["message"], alarm["value"], record["recorded_at"]),
            )
    saved = {"id": record_id, **record, "source": source, "request_id": request_id,
             "service_id": service_id, "received_at": received_at}
    return {"record": saved, "alarms": alarms, "duplicate": False}
