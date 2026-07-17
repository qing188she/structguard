import sqlite3

from structguard.alarms import classify_threshold
from structguard.database import build_report, init_database
from structguard.ingest import ingest_payload


def connection_for(tmp_path):
    path = tmp_path / "assessment.db"
    init_database(path)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    return connection


def test_three_level_upper_and_lower_thresholds_are_matched_highest_first():
    config = {
        "level1_lower": -10, "level1_upper": 10,
        "level2_lower": -20, "level2_upper": 20,
        "level3_lower": -30, "level3_upper": 30,
    }
    assert classify_threshold(5, config) == 0
    assert classify_threshold(10, config) == 1
    assert classify_threshold(-20, config) == 2
    assert classify_threshold(35, config) == 3
    assert classify_threshold(None, config) == 0


def test_risk_level_maps_directly_and_caps_at_three():
    assert classify_threshold(2, {}, metric="risk_level") == 2
    assert classify_threshold(9, {}, metric="risk_level") == 3


def test_alarm_deduplicates_escalates_and_recovers_after_three_normal_samples(tmp_path):
    connection = connection_for(tmp_path)
    for value in (160, 165, 190):
        ingest_payload(connection, {"properties": {"point_id": "P-1", "strain": value}})
    alarm = connection.execute(
        "SELECT * FROM alarm_event WHERE point_id='P-1' AND status='open'"
    ).fetchone()
    assert alarm["level"] == 2
    assert alarm["max_level"] == 2
    assert alarm["occurrence_count"] == 3
    assert connection.execute("SELECT COUNT(*) FROM alarm_event").fetchone()[0] == 1

    for value in (120, 120):
        ingest_payload(connection, {"properties": {"point_id": "P-1", "strain": value}})
    assert connection.execute(
        "SELECT recovery_count FROM alarm_event WHERE id=?", (alarm["id"],)
    ).fetchone()[0] == 2
    ingest_payload(connection, {"properties": {"point_id": "P-1", "strain": 120}})
    closed = connection.execute("SELECT * FROM alarm_event WHERE id=?", (alarm["id"],)).fetchone()
    assert closed["status"] == "closed"
    assert closed["ended_at"]


def test_system_alarm_does_not_reduce_structural_health_grade(tmp_path):
    connection = connection_for(tmp_path)
    ingest_payload(connection, {"properties": {
        "point_id": "P-2", "strain": 100, "ack_ms": 1500,
    }})
    report = build_report(connection)
    assert report["health_grade"] == "I"
    assert report["health_score"] == 100
    assert report["assessment_status"] == "demo"


def test_level_three_component_alarm_produces_grade_four(tmp_path):
    connection = connection_for(tmp_path)
    ingest_payload(connection, {"properties": {"point_id": "P-3", "risk_level": 3}})
    report = build_report(connection)
    assert report["health_grade"] == "IV"
    assert report["health_score"] == 30
    assert report["expert_review_required"] is True


def test_invalid_sample_creates_non_structural_quality_event(tmp_path):
    connection = connection_for(tmp_path)
    ingest_payload(connection, {"properties": {
        "point_id": "QUALITY-ALARM", "strain": "bad",
    }})
    event = connection.execute(
        "SELECT * FROM alarm_event WHERE alarm_type='data_quality'"
    ).fetchone()
    assert event["status"] == "open"
    assert event["category"] == "data_quality"
    assert event["affects_health"] == 0


def test_stale_structural_samples_return_insufficient_instead_of_high_score(tmp_path):
    connection = connection_for(tmp_path)
    ingest_payload(connection, {"properties": {"point_id": "STALE-1", "strain": 100}})
    connection.execute("UPDATE monitor_data SET recorded_at='2020-01-01T00:00:00+00:00'")
    connection.commit()
    report = build_report(connection)
    assert report["assessment_status"] == "insufficient"
    assert report["health_grade"] is None
    assert report["health_score"] is None
