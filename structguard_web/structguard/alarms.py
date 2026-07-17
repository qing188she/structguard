"""Three-level threshold classification and stateful alarm lifecycle."""

from collections.abc import Mapping


LEVEL_SEVERITY = {1: "notice", 2: "warning", 3: "critical"}
SYSTEM_RULES = {
    "ack_ms": (lambda value: 2 if value > 1000 else 0, "latency", "通信响应延迟"),
    "cache_len": (lambda value: 1 if value > 0 else 0, "cache", "设备存在本地缓存"),
    "cat1_state": (lambda value: 3 if value == 0 else 0, "offline", "Cat.1 通信链路离线"),
}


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
