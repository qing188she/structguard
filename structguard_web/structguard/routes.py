import secrets
import sqlite3

from flask import Blueprint, current_app, jsonify, render_template, request

from .database import (
    alarm_summary, connect_database, delete_point, handle_alarm, history_records,
    latest_records, metric_configs, operational_stats, update_metric_config,
)
from .alarms import sync_link_timeout_alarms
from .ingest import ingest_payload
from .mock_data import make_mock_payload

bp = Blueprint("main", __name__)


def db():
    return connect_database(current_app.config["DATABASE"])


@bp.get("/")
def dashboard():
    connection = db()
    try:
        return render_template(
            "dashboard.html",
            page="dashboard",
            latest=latest_records(connection),
            stats=operational_stats(connection),
            alarms=alarm_summary(connection)["items"][:5],
        )
    finally: connection.close()


@bp.get("/<page>")
def page(page):
    if page not in {"realtime", "history", "alarms", "debug"}:
        return {"error": "not found"}, 404
    return render_template(f"{page}.html", page=page)


@bp.post("/api/iotda/receive")
def receive():
    expected_key = current_app.config.get("INGEST_API_KEY")
    if expected_key and not secrets.compare_digest(
        request.headers.get("X-API-Key", ""), expected_key
    ):
        return jsonify(error="unauthorized"), 401
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict): return jsonify(error="JSON object required"), 400
    connection = db()
    try:
        try:
            return jsonify(ingest_payload(connection, payload, source="iotda")), 200
        except ValueError as error:
            return jsonify(error=str(error)), 400
        except sqlite3.OperationalError:
            return jsonify(error="database temporarily unavailable"), 503
    finally: connection.close()


@bp.get("/api/iotda/receive")
def receive_health():
    return jsonify(
        ok=True,
        endpoint="/api/iotda/receive",
        expected_method="POST",
        message="IoTDA receive endpoint is available. Use POST with JSON payload to push data.",
    )


@bp.get("/api/latest")
def latest():
    connection = db()
    try:
        sync_link_timeout_alarms(connection)
        devices = [dict(row) for row in connection.execute("SELECT * FROM device_status ORDER BY point_id")]
        return jsonify(items=latest_records(connection), devices=devices)
    finally: connection.close()


@bp.get("/api/dashboard")
def dashboard_data():
    connection = db()
    try:
        sync_link_timeout_alarms(connection)
        point_id = request.args.get("point_id") or None
        return jsonify(
            stats=operational_stats(connection),
            latest=latest_records(connection),
            alarms=alarm_summary(connection)["items"][:5],
            history=history_records(connection, "strain", "24h", point_id),
        )
    finally:
        connection.close()


@bp.get("/api/history")
def history():
    connection = db()
    try:
        try: items = history_records(connection, request.args.get("field", "strain"), request.args.get("range", "24h"), request.args.get("point_id"))
        except ValueError as error: return jsonify(error=str(error)), 400
        return jsonify(items=items)
    finally: connection.close()


@bp.get("/api/alarms")
def alarms():
    connection = db()
    try:
        sync_link_timeout_alarms(connection)
        return jsonify(alarm_summary(connection, request.args.get("status")))
    finally: connection.close()


@bp.delete("/api/points/<path:point_id>")
def delete_point_api(point_id):
    connection = db()
    try:
        return jsonify(delete_point(connection, point_id))
    except ValueError as error:
        return jsonify(error=str(error)), 400
    finally:
        connection.close()


@bp.post("/api/alarms/<int:alarm_id>/handle")
def handle_alarm_api(alarm_id):
    payload = request.get_json(silent=True) or {}
    connection = db()
    try:
        return jsonify(item=handle_alarm(connection, alarm_id, payload.get("action")))
    except ValueError as error:
        return jsonify(error=str(error)), 400
    except LookupError as error:
        return jsonify(error=str(error)), 404
    finally:
        connection.close()


@bp.get("/api/configs")
def configs_api():
    connection = db()
    try:
        return jsonify(items=metric_configs(connection, request.args.get("point_id")))
    finally:
        connection.close()


@bp.put("/api/configs/<point_id>/<metric>")
def update_config_api(point_id, metric):
    payload = request.get_json(silent=True) or {}
    connection = db()
    try:
        return jsonify(item=update_metric_config(connection, point_id, metric, payload))
    except ValueError as error:
        return jsonify(error=str(error)), 400
    except LookupError as error:
        return jsonify(error=str(error)), 404
    finally:
        connection.close()


@bp.post("/api/mock/push")
def mock_push():
    overrides = request.get_json(silent=True) or {}
    payload = make_mock_payload()
    if isinstance(overrides, dict): payload["properties"].update(overrides)
    connection = db()
    try: return jsonify(ingest_payload(connection, payload, source="mock")), 201
    finally: connection.close()
