import pytest

from structguard import create_app


@pytest.mark.parametrize("path", ["/", "/realtime", "/history", "/alarms", "/debug"])
def test_pages_render(client, path):
    response = client.get(path)
    assert response.status_code == 200
    assert b"StructGuard" in response.data
    assert b"STRUCTURAL INTELLIGENCE" not in response.data


def test_default_app_does_not_seed_demo_points(tmp_path):
    app = create_app({"DATABASE": str(tmp_path / "default.db")})
    client = app.test_client()

    assert client.get("/api/latest").get_json()["items"] == []


def test_receive_latest_history_and_alarms(client):
    payload = {"properties": {"point_id": "P-09", "strain": 144, "risk_level": 2,
                              "vibration_peak": .9, "ack_ms": 1200, "cache_len": 1, "cat1_state": 0}}
    assert client.post("/api/iotda/receive", json=payload).status_code == 200
    assert client.get("/api/latest").get_json()["items"][0]["point_id"] == "P-09"
    assert len(client.get("/api/history?field=strain&range=1h").get_json()["items"]) == 1
    # vibration_peak is display-only; the standard alarm metric is vibration_rms_10min.
    assert client.get("/api/alarms").get_json()["total"] == 4


def test_removed_report_routes_return_404(client):
    assert client.get("/report").status_code == 404
    assert client.get("/api/report").status_code == 404


def test_invalid_requests_return_json_error(client):
    response = client.post("/api/iotda/receive", data="no", content_type="text/plain")
    assert response.status_code == 400
    assert "error" in response.get_json()
    assert client.get("/api/history?field=nope&range=1h").status_code == 400
    assert client.get("/api/history?field=strain&range=2h").status_code == 400


def test_mock_push_inserts_data(client):
    response = client.post("/api/mock/push", json={"risk_level": 1})
    assert response.status_code == 201
    assert response.get_json()["record"]["id"] == 1


def test_development_assets_reload(app):
    assert app.config["TEMPLATES_AUTO_RELOAD"] is True
    assert app.config["SEND_FILE_MAX_AGE_DEFAULT"] == 0


def test_iotda_api_key_is_optional_but_enforced_when_configured(app):
    app.config["INGEST_API_KEY"] = "cloud-secret"
    client = app.test_client()
    payload = {"properties": {"point_id": "P-KEY"}}
    assert client.post("/api/iotda/receive", json=payload).status_code == 401
    response = client.post(
        "/api/iotda/receive", json=payload,
        headers={"X-API-Key": "cloud-secret"},
    )
    assert response.status_code == 200


def test_iotda_duplicate_notification_returns_200(client):
    payload = {"request_id": "notify-001", "properties": {"point_id": "P-DUP"}}
    assert client.post("/api/iotda/receive", json=payload).get_json()["duplicate"] is False
    response = client.post("/api/iotda/receive", json=payload)
    assert response.status_code == 200
    assert response.get_json()["duplicate"] is True


def test_dashboard_api_contains_only_operational_aggregates(client):
    client.post("/api/iotda/receive", json={"properties": {
        "point_id": "P-LIVE", "strain": 121.5, "cat1_state": 1,
    }})
    data = client.get("/api/dashboard").get_json()
    assert data["stats"]["data_points"] == 1
    assert data["stats"]["online_devices"] == 1
    assert "report" not in data
    assert not ({
        "health_grade", "health_score", "assessment_status", "advice",
    } & data["stats"].keys())
    assert data["latest"][0]["point_id"] == "P-LIVE"
    assert isinstance(data["alarms"], list)
    assert data["history"][0]["value"] == 121.5


def test_dashboard_history_can_be_filtered_by_point(client):
    client.post("/api/iotda/receive", json={"properties": {
        "point_id": "P-A", "strain": 101, "cat1_state": 1,
    }})
    client.post("/api/iotda/receive", json={"properties": {
        "point_id": "P-B", "strain": 202, "cat1_state": 1,
    }})

    data = client.get("/api/dashboard?point_id=P-B").get_json()

    assert [item["point_id"] for item in data["history"]] == ["P-B"]
    assert [item["value"] for item in data["history"]] == [202]


def test_alarm_can_be_handled_without_forcing_recovery(client):
    client.post("/api/iotda/receive", json={"properties": {
        "point_id": "HANDLE-1", "risk_level": 2,
    }})
    alarm_id = client.get("/api/alarms?status=open").get_json()["items"][0]["id"]
    assert client.post(f"/api/alarms/{alarm_id}/handle", json={"action": ""}).status_code == 400
    response = client.post(f"/api/alarms/{alarm_id}/handle", json={"action": "现场复测并记录"})
    assert response.status_code == 200
    item = response.get_json()["item"]
    assert item["handling_status"] == "handled"
    assert item["status"] == "open"


def test_latest_syncs_link_timeout_alarm(app, client):
    client.post("/api/iotda/receive", json={"properties": {
        "point_id": "TIMEOUT-1",
        "cat1_state": 1,
    }})
    with app.app_context():
        import sqlite3
        connection = sqlite3.connect(app.config["DATABASE"])
        connection.execute("""UPDATE monitor_data SET received_at =
            datetime('now', '-40 seconds') WHERE point_id='TIMEOUT-1'""")
        connection.commit()
        connection.close()

    client.get("/api/latest")
    alarms = client.get("/api/alarms?status=open").get_json()["items"]

    timeout = [item for item in alarms if item["alarm_type"] == "link_timeout"]
    assert len(timeout) == 1
    assert timeout[0]["point_id"] == "TIMEOUT-1"
    assert timeout[0]["severity"] == "warning"
    assert timeout[0]["message"] == "30秒内未收到测点新数据"
    assert timeout[0]["affects_health"] == 0


def test_delete_point_removes_related_data_without_touching_other_points(client):
    for point_id in ("DELETE-ME", "KEEP-ME"):
        client.post("/api/iotda/receive", json={"properties": {
            "point_id": point_id, "strain": 190, "risk_level": 2,
            "cat1_state": 1,
        }})

    response = client.delete("/api/points/DELETE-ME")

    assert response.status_code == 200
    data = response.get_json()
    assert data["point_id"] == "DELETE-ME"
    assert data["deleted"]["monitor_data"] == 1
    assert data["deleted"]["device_status"] == 1
    assert data["deleted"]["alarm_event"] >= 1
    latest = client.get("/api/latest").get_json()["items"]
    assert {item["point_id"] for item in latest} == {"KEEP-ME"}
    alarms = client.get("/api/alarms").get_json()["items"]
    assert "DELETE-ME" not in {item["point_id"] for item in alarms}


def test_metric_configuration_can_be_reviewed_and_updated(client):
    client.post("/api/iotda/receive", json={"properties": {
        "point_id": "CONFIG-API", "strain": 120,
    }})
    items = client.get("/api/configs?point_id=CONFIG-API").get_json()["items"]
    assert items[0]["config_status"] == "demo"
    response = client.put("/api/configs/CONFIG-API/strain", json={
        "level1_upper": 140, "level2_upper": 170, "level3_upper": 200,
        "config_status": "approved", "threshold_basis": "设计文件复核值",
    })
    assert response.status_code == 200
    assert response.get_json()["item"]["level3_upper"] == 200


def test_dashboard_renders_when_latest_record_has_no_strain(client):
    client.post("/api/iotda/receive", json={"properties": {
        "point_id": "P-NOSTRAIN", "cat1_state": 1,
    }})

    response = client.get("/")

    assert response.status_code == 200


def test_huawei_connectivity_template_with_empty_properties_is_accepted(client):
    payload = {
        "resource": "device.property",
        "event": "report",
        "event_time": "string",
        "notify_data": {
            "header": {
                "app_id": "d4922d8a-6c8e-4396-852c-164aefa6638f",
                "device_id": "d4922d8a-6c8e-4396-852c-164aefa6638f",
                "node_id": "ABC123456789",
                "product_id": "ABC123456789",
                "gateway_id": "d4922d8a-6c8e-4396-852c-164aefa6638f",
                "tags": [{"tag_key": "testTagName", "tag_value": "testTagValue"}],
            },
            "body": {
                "services": [{
                    "service_id": "string",
                    "properties": {},
                    "event_time": "string",
                }],
            },
        },
    }

    response = client.post("/api/iotda/receive", json=payload)

    assert response.status_code == 200
    record = response.get_json()["record"]
    assert record["point_id"] == "ABC123456789"
    assert record["strain"] is None
    assert record["recorded_at"] != "string"
    assert client.get("/").status_code == 200


def test_structmonitor_payload_is_visible_through_latest_and_alarms(client):
    payload = {"services": [{
        "service_id": "StructMonitor",
        "properties": {
            "point_id": "SG-LIVE",
            "sample_ts": 1783600466,
            "temperature_c": 27.1,
            "humidity_pct": 69.5,
            "strain_ue": 151.2,
            "vib_peak_g": 0.62,
            "vib_rms_g": 0.2,
            "alarm_level": 2,
            "alarm_code": 65,
            "valid_mask": 63,
            "cloud_state": 1,
            "ip_state": 1,
            "cat1_csq": 23,
            "rssi_dbm": -71,
            "pending_count": 2,
            "msg_type": 2,
            "boot_id": "boot-live",
            "seq": 9,
        },
    }]}

    response = client.post("/api/iotda/receive", json=payload)

    assert response.status_code == 200
    record = response.get_json()["record"]
    assert record["recorded_at"] == "2026-07-09T12:34:26+00:00"
    assert record["strain"] == 151.2
    assert record["temperature"] == 27.1
    assert record["vibration_peak"] == 0.62
    assert record["risk_level"] == 2
    latest = client.get("/api/latest").get_json()["items"][0]
    assert latest["humidity_pct"] == 69.5
    assert latest["alarm_code"] == 65
    assert latest["cat1_csq"] == 23
    alarms = client.get("/api/alarms?status=open").get_json()["items"]
    assert "alarm_code" in {item["metric"] for item in alarms}


def test_iotda_receive_get_returns_endpoint_health(client):
    response = client.get("/api/iotda/receive")

    assert response.status_code == 200
    data = response.get_json()
    assert data["ok"] is True
    assert data["endpoint"] == "/api/iotda/receive"
    assert data["expected_method"] == "POST"
