import json
import random
from datetime import datetime, timezone

from scripts import live_simulator


def test_build_notification_matches_huawei_envelope_and_utc_time():
    now = datetime(2026, 7, 7, 13, 14, 15, tzinfo=timezone.utc)
    payload = live_simulator.build_notification("P-03", 4, random.Random(9), now)
    service = payload["notify_data"]["body"]["services"][0]
    assert payload["resource"] == "device.property"
    assert payload["event"] == "report"
    assert payload["request_id"].startswith("sim-")
    assert service["service_id"] == "bridge_monitor"
    assert service["event_time"].endswith("+00:00")
    assert service["properties"]["point_id"] == "P-03"
    assert service["properties"]["recorded_at"] == service["event_time"]


def test_build_notification_changes_request_id_and_values_by_cycle():
    rng = random.Random(2)
    first = live_simulator.build_notification("P-01", 1, rng)
    second = live_simulator.build_notification("P-01", 2, rng)
    assert first["request_id"] != second["request_id"]
    assert first["notify_data"]["body"]["services"][0]["properties"]["strain"] != second["notify_data"]["body"]["services"][0]["properties"]["strain"]


def test_send_notification_posts_json_and_optional_api_key():
    captured = {}

    class Response:
        status = 200
        def __enter__(self): return self
        def __exit__(self, *args): return None
        def read(self): return b'{"duplicate": false, "record": {"id": 12}, "alarms": []}'

    def opener(request, timeout):
        captured["url"] = request.full_url
        captured["headers"] = dict(request.header_items())
        captured["body"] = json.loads(request.data)
        captured["timeout"] = timeout
        return Response()

    result = live_simulator.send_notification(
        "http://127.0.0.1:5000/api/iotda/receive",
        {"request_id": "test"}, api_key="secret", opener=opener,
    )
    assert captured["headers"]["X-api-key"] == "secret"
    assert captured["headers"]["Content-type"] == "application/json"
    assert captured["body"]["request_id"] == "test"
    assert captured["timeout"] == 10
    assert result["record"]["id"] == 12


def test_run_cycle_attempts_every_point_even_after_failure():
    attempted = []
    def sender(url, payload, api_key=None, timeout=10):
        point = payload["notify_data"]["body"]["services"][0]["properties"]["point_id"]
        attempted.append(point)
        if point == "P-02": raise OSError("offline")
        return {"record": {"id": len(attempted)}, "alarms": [], "duplicate": False}

    results = live_simulator.run_cycle(
        "http://example.test", ["P-01", "P-02", "P-03"], 0,
        random.Random(1), sender=sender,
    )
    assert attempted == ["P-01", "P-02", "P-03"]
    assert results[1]["ok"] is False
    assert results[2]["ok"] is True


def test_main_once_runs_one_six_point_cycle(monkeypatch):
    calls = []
    monkeypatch.setattr(live_simulator, "run_cycle", lambda url, points, cycle, rng, api_key=None: calls.append((url, points, cycle)) or [])
    assert live_simulator.main(["--once", "--seed", "3"]) == 0
    assert len(calls) == 1
    assert calls[0][1] == [f"P-{index:02d}" for index in range(1, 7)]
