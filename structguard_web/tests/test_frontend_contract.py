from pathlib import Path


STATIC_JS = Path(__file__).parents[1] / "static" / "js"
STATIC_CSS = Path(__file__).parents[1] / "static" / "css"
TEMPLATES = Path(__file__).parents[1] / "templates"


def test_all_live_pages_use_five_second_guarded_polling():
    sources = "\n".join(path.read_text(encoding="utf-8") for path in STATIC_JS.glob("*.js"))
    assert "5000" in sources
    assert "15000" not in sources
    assert "createPoller" in sources
    assert "inFlight" in sources


def test_realtime_page_renders_structmonitor_model_fields():
    realtime = (STATIC_JS / "realtime.js").read_text(encoding="utf-8")
    for expected in (
        "humidity_pct", "cat1_csq", "rssi_dbm", "alarm_code",
        "valid_mask", "roll_deg", "pitch_deg", "msg_type",
    ):
        assert expected in realtime
    for label in ("湿度", "信号", "告警码", "有效位", "姿态", "消息"):
        assert label in realtime


def test_realtime_page_has_three_symbolic_reserved_points():
    realtime = (STATIC_JS / "realtime.js").read_text(encoding="utf-8")
    for point_id in ("SG-RESERVED-01", "SG-RESERVED-02", "SG-RESERVED-03"):
        assert point_id in realtime
    assert "待接入" in realtime


def test_realtime_link_state_times_out_after_thirty_seconds():
    realtime = (STATIC_JS / "realtime.js").read_text(encoding="utf-8")

    assert "LINK_OFFLINE_AFTER_MS = 30 * 1000" in realtime
    assert "if (!recentlyReceived(item.received_at))" in realtime
    assert "data.items.filter(item => linkState(item, devices[item.point_id]).className === 'normal').length" in realtime
    assert "30 * 60 * 1000" not in realtime
    assert "30秒内收到新数据" in realtime


def test_realtime_page_can_delete_points_with_second_confirmation():
    realtime_template = (TEMPLATES / "realtime.html").read_text(encoding="utf-8")
    realtime_js = (STATIC_JS / "realtime.js").read_text(encoding="utf-8")

    assert "data-delete-dialog" in realtime_template
    assert "二次确认" in realtime_template
    assert "data-delete-point" in realtime_js
    assert "DELETE" in realtime_js
    assert "/api/points/" in realtime_js
    assert "encodeURIComponent" in realtime_js
    assert "item.placeholder" in realtime_js


def test_dashboard_uses_aggregate_endpoint():
    charts = (STATIC_JS / "charts.js").read_text(encoding="utf-8")
    assert "/api/dashboard" in charts


def test_dashboard_and_history_support_point_selectors():
    dashboard = (TEMPLATES / "dashboard.html").read_text(encoding="utf-8")
    history = (TEMPLATES / "history.html").read_text(encoding="utf-8")
    charts = (STATIC_JS / "charts.js").read_text(encoding="utf-8")

    assert "data-dashboard-point" in dashboard
    assert "data-history-point" in history
    assert "params.set('point_id'" in charts
    assert "populatePointSelect" in charts


def test_dashboard_selector_uses_url_search_params_and_clears_chart_before_filtering():
    charts = (STATIC_JS / "charts.js").read_text(encoding="utf-8")

    assert "URLSearchParams" in charts
    assert "dashboardParams" in charts
    assert "dashboardTrendParams" in charts
    assert "chart.clear()" in charts


def test_realtime_page_does_not_offer_mock_push():
    realtime_template = (TEMPLATES / "realtime.html").read_text(encoding="utf-8")
    realtime_js = (STATIC_JS / "realtime.js").read_text(encoding="utf-8")

    assert "模拟上报" not in realtime_template
    assert "data-mock" not in realtime_template
    assert "/api/mock/push" not in realtime_js
    assert "data-mock" not in realtime_js


def test_dashboard_contains_only_operational_summary_hooks():
    template = (TEMPLATES / "dashboard.html").read_text(encoding="utf-8")
    for hook in (
        "data-dashboard-online-rate", "data-dashboard-online-detail",
        "data-dashboard-alarms", "data-dashboard-records",
        "data-dashboard-updated",
    ):
        assert hook in template
    for removed in (
        "data-dashboard-score", "data-dashboard-gauge", "data-dashboard-advice",
        "结构健康等级", "巡检建议", "JT/T 健康等级",
    ):
        assert removed not in template


def test_dashboard_refresh_updates_all_values_and_formats_local_time():
    main = (STATIC_JS / "main.js").read_text(encoding="utf-8")
    charts = (STATIC_JS / "charts.js").read_text(encoding="utf-8")
    assert "formatLocalDateTime" in main
    assert "formatLocalTime" in main
    assert "data-dashboard-online-detail" in charts
    assert "data-dashboard-updated" in charts
    assert "recorded_at.slice" not in charts
    assert "occurred_at.slice" not in charts


def test_sidebar_and_scripts_do_not_reference_removed_report_module():
    base = (TEMPLATES / "base.html").read_text(encoding="utf-8")
    main = (STATIC_JS / "main.js").read_text(encoding="utf-8")
    charts = (STATIC_JS / "charts.js").read_text(encoding="utf-8")
    assert "巡检报告" not in base
    assert "'/report'" not in base
    assert "/api/report" not in main
    assert "data-report" not in main
    assert "health_" not in charts


def test_public_documentation_does_not_advertise_removed_report_module():
    repository = Path(__file__).parents[1]
    documents = [
        repository / "README.md",
        repository / "docs" / "USER_AND_IOTDA_GUIDE.md",
        repository / "docs" / "PROJECT_HANDOVER_MANUAL.md",
    ]
    content = "\n".join(path.read_text(encoding="utf-8") for path in documents)
    assert "/api/report" not in content
    assert "### 2.5 巡检报告" not in content
    assert "`/report`" not in content


def test_dashboard_uses_full_width_trend_without_health_report_styles():
    css = (STATIC_CSS / "style.css").read_text(encoding="utf-8")
    assert ".dashboard-trend{grid-column:1/-1}" in css
    assert ".report-layout" not in css
    assert ".report-score" not in css


def test_warm_paper_theme_replaces_dark_glass_tokens():
    css = (STATIC_CSS / "style.css").read_text(encoding="utf-8").lower()
    assert "--bg:#f3f0e8" in css
    assert "--surface:#fcfbf7" in css
    assert "--accent:#d95d39" in css
    assert ".debug-grid pre{overflow:auto;background:var(--surface-3);color:var(--text);white-space:pre-wrap}" in css
    assert "backdrop-filter" not in css
    assert "#07111f" not in css
    assert "radial-gradient" not in css


def test_base_uses_single_stylesheet():
    template = (TEMPLATES / "base.html").read_text(encoding="utf-8")
    assert "css/style.css" in template
    assert "css/refinements.css" not in template


def test_repository_excludes_obsolete_frontend_placeholders_and_local_tool_state():
    repository_root = Path(__file__).parents[2]
    ignore = (repository_root / ".gitignore").read_text(encoding="utf-8")
    assert not (STATIC_CSS / "refinements.css").exists()
    assert not (STATIC_CSS.parent / "img" / "README.md").exists()
    assert ".superpowers/" in ignore
    assert ".workbuddy/" in ignore


def test_sidebar_brand_uses_prominent_balanced_dimensions():
    css = (STATIC_CSS / "style.css").read_text(encoding="utf-8").lower()
    assert "width:248px;flex-direction:column" in css
    assert "main{min-width:0;margin-left:248px}" in css
    assert ".brand{display:flex;align-items:center;gap:14px" in css
    assert "color:var(--text);font-size:22px;font-weight:750" in css
    assert ".brand small{display:block;color:var(--muted);font-size:12px" in css
    assert ".brand-mark{display:grid;width:48px;height:48px" in css
    assert "main{margin-left:0}" in css


def test_chart_theme_uses_warm_paper_palette():
    charts = (STATIC_JS / "charts.js").read_text(encoding="utf-8").lower()
    assert "#d95d39" in charts
    assert "#fcfbf7" in charts
    assert "#36c5d8" not in charts
    assert "#0c1a2b" not in charts


def test_theme_keeps_responsive_motion_and_print_guards():
    css = (STATIC_CSS / "style.css").read_text(encoding="utf-8").lower()
    assert "@media(max-width:760px)" in css
    assert "@media(prefers-reduced-motion:reduce)" in css
    assert "@media print" in css
    assert ".sidebar.open" in css
    assert "overflow:auto" in css
