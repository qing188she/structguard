"""Deterministic demo telemetry generation."""

import math
import random
from datetime import datetime, timedelta, timezone

from .ingest import ingest_payload


def make_mock_payload(index=0, recorded_at=None, point_id=None):
    rng = random.Random(index + 731)
    point = point_id or f"P-{index % 6 + 1:02d}"
    phase = index / 5
    risk = 1 if index % 37 == 19 else 0
    return {"properties": {
        "point_id": point,
        "recorded_at": (recorded_at or datetime.now(timezone.utc)).isoformat(),
        "strain": round(112 + math.sin(phase) * 18 + rng.uniform(-3, 3), 2),
        "displacement": round(2.4 + math.sin(phase / 2) * 0.9 + rng.uniform(-.15, .15), 2),
        "temperature": round(21 + math.sin(phase / 3) * 5, 1),
        "vibration_peak": round(0.35 + rng.random() * 0.3 + risk * 0.35, 3),
        "risk_level": risk,
        "ack_ms": rng.randint(90, 650) + risk * 600,
        "cache_len": 1 if index % 47 == 28 else 0,
        "cat1_state": 0 if index % 61 == 51 else 1,
    }}


def seed_database(connection, target_count=150):
    existing = connection.execute("SELECT COUNT(*) FROM monitor_data").fetchone()[0]
    missing = max(0, target_count - existing)
    if not missing:
        return 0
    start = datetime.now(timezone.utc) - timedelta(hours=24)
    step = timedelta(hours=24) / max(missing, 1)
    for offset in range(missing):
        index = existing + offset
        ingest_payload(connection, make_mock_payload(index, start + step * offset), source="seed")
    return missing
