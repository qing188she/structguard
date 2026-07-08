from pathlib import Path


STATIC_JS = Path(__file__).parents[1] / "static" / "js"


def test_all_live_pages_use_five_second_guarded_polling():
    sources = "\n".join(path.read_text(encoding="utf-8") for path in STATIC_JS.glob("*.js"))
    assert "5000" in sources
    assert "15000" not in sources
    assert "createPoller" in sources
    assert "inFlight" in sources


def test_dashboard_uses_aggregate_endpoint():
    charts = (STATIC_JS / "charts.js").read_text(encoding="utf-8")
    assert "/api/dashboard" in charts


def test_dashboard_exposes_every_dynamic_value_as_a_stable_hook():
    template = (Path(__file__).parents[1] / "templates" / "dashboard.html").read_text(encoding="utf-8")
    for hook in (
        "data-dashboard-score", "data-dashboard-online-rate",
        "data-dashboard-online-detail", "data-dashboard-alarms",
        "data-dashboard-records", "data-dashboard-gauge",
        "data-dashboard-gauge-score", "data-dashboard-advice",
        "data-dashboard-updated",
    ):
        assert hook in template


def test_dashboard_refresh_updates_all_values_and_formats_local_time():
    main = (STATIC_JS / "main.js").read_text(encoding="utf-8")
    charts = (STATIC_JS / "charts.js").read_text(encoding="utf-8")
    assert "formatLocalDateTime" in main
    assert "formatLocalTime" in main
    assert "data-dashboard-online-detail" in charts
    assert "data-dashboard-gauge-score" in charts
    assert "data-dashboard-advice" in charts
    assert "data-dashboard-updated" in charts
    assert "recorded_at.slice" not in charts
    assert "occurred_at.slice" not in charts
