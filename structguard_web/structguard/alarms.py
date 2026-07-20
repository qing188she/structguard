"""Three-level threshold classification and stateful alarm lifecycle."""

from collections.abc import Mapping
from datetime import datetime, timezone

from .time_utils import canonical_timestamp


LEVEL_SEVERITY = {1: "notice", 2: "warning", 3: "critical"}
SYSTEM_RULES = {
    "ack_ms": (lambda value: 2 if value > 1000 else 0, "latency", "通信响应延迟"),
    "cache_len": (lambda value: 1 if value > 0 else 0, "cache", "设备存在本地缓存"),
    "cat1_state": (lambda value: 3 if value == 0 else 0, "offline", "Cat.1 通信链路离线"),
}
ALARM_CODE_BITS = {
    0: "应变超过阈值",
    1: "倾角超过阈值",
    2: "振动超过阈值",
    3: "温湿度异常",
    4: "传感器故障",
    5: "下位机通信异常",
    6: "Cat.1 网络异常",
    7: "电源异常",
}
LINK_TIMEOUT_SECONDS = 30


def classify_threshold(value, config: Mapping, metric=None) -> int:
    if value is None:
        return 0
    if metric == "risk_level":
        return max(0, min(3, int(value)))
    for level in (3, 2, 1):
        lower = config.get(f"level{level}_lower")
        upper = config.get(f"level{level}_upper")
        if (lower is not None and value <= lower) or (upper is not None and value >= upper):
            return level
    return 0


def _message(metric, level):
    labels = {"risk_level": "结构风险等级升高", "strain": "应变值超过配置阈值",
              "displacement": "位移值超过配置阈值", "temperature": "温度值超过配置范围",
              "vibration_rms_10min": "10分钟振动均方根超过配置阈值"}
    return f"{labels.get(metric, metric + ' 指标超限')}（{level}级）"


def _advance(connection, monitor_id, record, event):
    key = (record["point_id"], event["metric"], event["alarm_type"])
    active = connection.execute("""SELECT * FROM alarm_event
        WHERE point_id=? AND metric=? AND alarm_type=? AND status='open'
        ORDER BY id DESC LIMIT 1""", key).fetchone()
    value, level, occurred_at = event["value"], event["level"], record["recorded_at"]
    if level:
        severity = LEVEL_SEVERITY[level]
        message = event.get("message") or _message(event["metric"], level)
        if active:
            peak = active["peak_value"]
            if peak is None or abs(value) > abs(peak):
                peak = value
            connection.execute("""UPDATE alarm_event SET monitor_id=?, severity=?, message=?,
                value=?, level=?, max_level=?, current_value=?, peak_value=?, occurred_at=?,
                last_occurred_at=?, occurrence_count=occurrence_count+1, recovery_count=0
                WHERE id=?""", (monitor_id, severity, message, value, level,
                max(active["max_level"] or active["level"] or 0, level), value, peak,
                occurred_at, occurred_at, active["id"]))
            event_id = active["id"]
        else:
            cursor = connection.execute("""INSERT INTO alarm_event
                (monitor_id, point_id, alarm_type, severity, message, value, occurred_at,
                 status, metric, level, max_level, category, evaluation_scope,
                 affects_health, current_value, peak_value, started_at, last_occurred_at,
                 occurrence_count, recovery_count, handling_status, inspection_advice,
                 threshold_basis, legacy)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'open', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 0,
                        'unhandled', ?, ?, 0)""", (monitor_id, record["point_id"],
                event["alarm_type"], severity, message, value, occurred_at, event["metric"],
                level, level, event["category"], event["evaluation_scope"],
                event["affects_health"], value, value, occurred_at, occurred_at,
                event.get("inspection_advice", ""), event.get("threshold_basis", "")))
            event_id = cursor.lastrowid
        return dict(connection.execute("SELECT * FROM alarm_event WHERE id=?", (event_id,)).fetchone())
    if active:
        recovery = (active["recovery_count"] or 0) + 1
        if recovery >= 3:
            connection.execute("""UPDATE alarm_event SET monitor_id=?, current_value=?, value=?,
                recovery_count=?, status='closed', ended_at=? WHERE id=?""",
                (monitor_id, value, value, recovery, occurred_at, active["id"]))
        else:
            connection.execute("""UPDATE alarm_event SET monitor_id=?, current_value=?, value=?,
                recovery_count=? WHERE id=?""", (monitor_id, value, value, recovery, active["id"]))
    return None


def process_sample_alarms(connection, monitor_id, record):
    events = []
    configs = connection.execute(
        "SELECT * FROM monitor_metric_config WHERE point_id=? AND enabled=1",
        (record["point_id"],)).fetchall()
    for row in configs:
        config = dict(row)
        metric, value = config["metric"], record.get(config["metric"])
        if value is None:
            continue
        events.append({"metric": metric, "alarm_type": "structural_threshold", "value": value,
            "level": classify_threshold(value, config, metric),
            "category": config["monitor_category"], "evaluation_scope": config["evaluation_scope"],
            "affects_health": config["affects_health"],
            "inspection_advice": config["inspection_advice"],
            "threshold_basis": config["threshold_basis"]})
    for metric, (classifier, alarm_type, message) in SYSTEM_RULES.items():
        value = record.get(metric)
        if value is not None:
            events.append({"metric": metric, "alarm_type": alarm_type, "value": value,
                "level": classifier(value), "category": "system_operation",
                "evaluation_scope": "system", "affects_health": 0, "message": message})
    alarm_code = record.get("alarm_code")
    if alarm_code is not None:
        active_bits = [label for bit, label in ALARM_CODE_BITS.items() if alarm_code & (1 << bit)]
        level = 3 if alarm_code & 0b11110000 else (2 if active_bits else 0)
        events.append({"metric": "alarm_code", "alarm_type": "device_alarm_code",
            "value": alarm_code, "level": level, "category": "device_alarm",
            "evaluation_scope": "system", "affects_health": 1 if active_bits else 0,
            "message": "设备告警位图：" + "、".join(active_bits) if active_bits else "设备告警位图恢复正常"})
    issue_count = len([item for item in record.get("quality_issues", "").split(",") if item])
    events.append({"metric": "data_quality", "alarm_type": "data_quality",
        "value": issue_count, "level": 1 if record.get("data_status") == "invalid" else 0,
        "category": "data_quality", "evaluation_scope": "system", "affects_health": 0,
        "message": "监测数据质量异常"})
    current = []
    for event in events:
        updated = _advance(connection, monitor_id, record, event)
        if updated and updated["status"] == "open":
            current.append(updated)
    return current


def _parse_utc(value):
    normalized = canonical_timestamp(value)
    if not normalized:
        return None
    return datetime.fromisoformat(normalized)


def sync_link_timeout_alarms(connection, records=None, now=None, timeout_seconds=LINK_TIMEOUT_SECONDS):
    now = now or datetime.now(timezone.utc)
    current = []
    if records is None:
        records = connection.execute("""
            SELECT m.* FROM monitor_data m
            WHERE m.id = (
              SELECT candidate.id FROM monitor_data candidate
              WHERE candidate.point_id = m.point_id
              ORDER BY julianday(candidate.recorded_at) IS NULL,
                       julianday(candidate.recorded_at) DESC, candidate.id DESC
              LIMIT 1
            )
            ORDER BY m.point_id
        """).fetchall()
    with connection:
        for row in records:
            record = dict(row)
            received_at = _parse_utc(record.get("received_at"))
            age_seconds = timeout_seconds + 1 if received_at is None else (
                now - received_at
            ).total_seconds()
            event = {
                "metric": "received_at",
                "alarm_type": "link_timeout",
                "value": max(0, age_seconds),
                "level": 2 if age_seconds > timeout_seconds else 0,
                "category": "system_operation",
                "evaluation_scope": "system",
                "affects_health": 0,
                "message": f"{timeout_seconds}秒内未收到测点新数据",
            }
            alarm_record = {"point_id": record["point_id"], "recorded_at": now.isoformat()}
            updated = _advance(connection, record["id"], alarm_record, event)
            if updated and updated["status"] == "open":
                current.append(updated)
    return current


def evaluate_alarms(record: dict) -> list[dict]:
    """Compatibility helper for stateless device and upstream-risk checks."""
    alarms = []
    risk = classify_threshold(record.get("risk_level"), {}, "risk_level")
    if risk:
        alarms.append({"alarm_type": "structure_risk", "severity": LEVEL_SEVERITY[risk],
                       "message": "结构风险等级升高", "value": record["risk_level"]})
    for metric, (classifier, alarm_type, message) in SYSTEM_RULES.items():
        value = record.get(metric)
        if value is not None and classifier(value):
            alarms.append({"alarm_type": alarm_type, "severity": LEVEL_SEVERITY[classifier(value)],
                           "message": message, "value": value})
    return alarms
