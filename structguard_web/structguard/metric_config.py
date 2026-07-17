"""Default metric configuration for points without reviewed engineering limits."""

from datetime import datetime, timezone


DEMO_CONFIGS = {
    "risk_level": {
        "monitor_category": "analysis_result",
        "evaluation_scope": "component",
        "affects_health": 1,
        "threshold_basis": "Upstream risk level maps directly to alarm levels 1-3.",
        "inspection_advice": "Review the source analysis result and inspect the component.",
    },
    "strain": {
        "monitor_category": "structural_response",
        "evaluation_scope": "component",
        "affects_health": 1,
        "level1_upper": 150.0,
        "level2_upper": 180.0,
        "threshold_basis": "Demo limit; replace with reviewed historical and design values.",
        "inspection_advice": "Check the strain sensor and inspect the measured component.",
    },
    "displacement": {
        "monitor_category": "structural_response",
        "evaluation_scope": "overall",
        "affects_health": 1,
        "critical_overall": 1,
        "level2_upper": 4.0,
        "level3_upper": 5.0,
        "threshold_basis": "Demo design value 5 mm; level 2 is 0.8 times that value.",
        "inspection_advice": "Inspect bearings, joints and related load-bearing components.",
    },
    "temperature": {
        "monitor_category": "environment",
        "evaluation_scope": "system",
        "level1_lower": -20.0,
        "level1_upper": 60.0,
        "threshold_basis": "Demo ambient range; replace for the actual installation.",
        "inspection_advice": "Check the sensor and local environmental conditions.",
    },
    "vibration_rms_10min": {
        "monitor_category": "structural_response",
        "evaluation_scope": "overall",
        "affects_health": 1,
        "critical_overall": 1,
        "level1_upper": 31.5,
        "level2_upper": 50.0,
        "threshold_basis": "Demo 10-minute acceleration RMS values in cm/s^2.",
        "inspection_advice": "Check traffic effects and inspect the main structure.",
    },
}


def ensure_demo_metric_configs(connection, record):
    """Create demo configuration only for metrics present in this sample."""
    updated_at = datetime.now(timezone.utc).isoformat()
    for metric, defaults in DEMO_CONFIGS.items():
        if record.get(metric) is None:
            continue
        values = {
            "point_id": record["point_id"],
            "metric": metric,
            "bridge_type": "generic",
            "component_id": record["point_id"],
            "enabled": 1,
            "config_status": "demo",
            "updated_at": updated_at,
            "level1_lower": None,
            "level1_upper": None,
            "level2_lower": None,
            "level2_upper": None,
            "level3_lower": None,
            "level3_upper": None,
            "critical_overall": 0,
            "affects_health": 0,
            **defaults,
        }
        columns = ", ".join(values)
        placeholders = ", ".join("?" for _ in values)
        connection.execute(
            f"INSERT OR IGNORE INTO monitor_metric_config ({columns}) VALUES ({placeholders})",
            tuple(values.values()),
        )
