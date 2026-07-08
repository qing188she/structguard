"""Alarm rule evaluation."""


def evaluate_alarms(record: dict) -> list[dict]:
    rules = [
        ("risk_level", lambda value: value >= 1, "structure_risk", "critical", "结构风险等级升高"),
        ("vibration_peak", lambda value: value > 0.8, "vibration", "warning", "振动峰值超过阈值"),
        ("ack_ms", lambda value: value > 1000, "latency", "warning", "通信响应延迟"),
        ("cache_len", lambda value: value > 0, "cache", "notice", "设备存在本地缓存"),
        ("cat1_state", lambda value: value == 0, "offline", "critical", "Cat.1 通信链路离线"),
    ]
    alarms = []
    for field, predicate, alarm_type, severity, message in rules:
        value = record.get(field)
        if value is not None and predicate(value):
            alarms.append({
                "alarm_type": alarm_type,
                "severity": severity,
                "message": message,
                "value": value,
            })
    return alarms
