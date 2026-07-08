import pytest


@pytest.mark.parametrize("path", ["/", "/realtime", "/history", "/alarms", "/report", "/debug"])
def test_pages_render(client, path):
    response = client.get(path)
    assert response.status_code == 200
    assert b"StructGuard" in response.data
    assert b"STRUCTURAL INTELLIGENCE" not in response.data


def test_receive_latest_history_alarms_and_report(client):
    payload = {"properties": {"point_id": "P-09", "strain": 144, "risk_level": 2,
                              "vibration_peak": .9, "ack_ms": 1200, "cache_len": 1, "cat1_state": 0}}
    assert client.post("/api/iotda/receive", json=payload).status_code == 200
    assert client.get("/api/latest").get_json()["items"][0]["point_id"] == "P-09"
    assert len(client.get("/api/history?field=strain&range=1h").get_json()["items"]) == 1
    assert client.get("/api/alarms").get_json()["total"] == 5
    assert client.get("/api/report").get_json()["data_points"] == 1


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


def test_dashboard_api_aggregates_live_database(client):
    client.post("/api/iotda/receive", json={"properties": {
        "point_id": "P-LIVE", "strain": 121.5, "cat1_state": 1,
    }})
    data = client.get("/api/dashboard").get_json()
    assert data["report"]["data_points"] == 1
    assert data["latest"][0]["point_id"] == "P-LIVE"
    assert isinstance(data["alarms"], list)
    assert data["history"][0]["value"] == 121.5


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
    assert record["point_id"] == "d4922d8a-6c8e-4396-852c-164aefa6638f"
    assert record["strain"] is None
    assert record["recorded_at"] != "string"
    assert client.get("/").status_code == 200


def test_iotda_receive_get_returns_endpoint_health(client):
    response = client.get("/api/iotda/receive")

    assert response.status_code == 200
    data = response.get_json()
    assert data["ok"] is True
    assert data["endpoint"] == "/api/iotda/receive"
    assert data["expected_method"] == "POST"
