# StructGuard Warm Paper UI Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace StructGuard's deep-blue glass interface with a warm-paper industrial visual system while preserving all routes, APIs, polling, dynamic hooks, and information density.

**Architecture:** Keep the Flask/Jinja/native-JavaScript architecture intact. Express the redesign through a single tokenized CSS system, minimal semantic template adjustments, and an ECharts theme update; protect behavior with frontend contract tests and the existing application test suite.

**Tech Stack:** Flask, Jinja2, native CSS, native JavaScript, ECharts 5, Lucide, pytest.

## Global Constraints

- Keep every existing API path, template route, chart container ID, `data-*` update hook, five-second polling interval, and in-flight request guard unchanged.
- Use an opaque light theme throughout: page `#F3F0E8`, primary surface `#FCFBF7`, text `#252924`, and terracotta accent `#D95D39`.
- Remove deep-blue palette values, `backdrop-filter`, transparent glass surfaces, decorative grid backgrounds, glow effects, and dark gradients.
- Do not add a frontend framework, design-system dependency, remote font, or new runtime dependency.
- Preserve responsive sidebar behavior, table horizontal scrolling, print behavior, and `prefers-reduced-motion` support.
- Risk states must keep text labels in addition to color.

---

## File Map

- `structguard_web/static/css/style.css`: sole visual system and component stylesheet; define tokens, shell, dashboard, lists, tables, forms, responsive, reduced-motion, and print rules.
- `structguard_web/static/css/refinements.css`: remove obsolete overrides after their values are incorporated into `style.css`.
- `structguard_web/templates/base.html`: preserve all navigation hooks while improving document metadata and eliminating the redundant refinement stylesheet request.
- `structguard_web/static/js/charts.js`: keep data flow unchanged and replace only ECharts colors, tooltip, axes, area fill, and emphasis styling.
- `structguard_web/tests/test_frontend_contract.py`: encode the warm-paper design and behavior-preservation contracts.

---

### Task 1: Lock the redesign contract with failing tests

**Files:**
- Modify: `structguard_web/tests/test_frontend_contract.py`
- Test: `structguard_web/tests/test_frontend_contract.py`

**Interfaces:**
- Consumes: current static files and templates as UTF-8 text.
- Produces: `test_warm_paper_theme_replaces_dark_glass_tokens`, `test_base_uses_single_stylesheet`, and `test_chart_theme_uses_warm_paper_palette`.

- [ ] **Step 1: Add the failing warm-paper CSS contract**

```python
STATIC_CSS = Path(__file__).parents[1] / "static" / "css"
TEMPLATES = Path(__file__).parents[1] / "templates"


def test_warm_paper_theme_replaces_dark_glass_tokens():
    css = (STATIC_CSS / "style.css").read_text(encoding="utf-8").lower()
    assert "--bg:#f3f0e8" in css
    assert "--surface:#fcfbf7" in css
    assert "--accent:#d95d39" in css
    assert "backdrop-filter" not in css
    assert "#07111f" not in css
    assert "radial-gradient" not in css
```

- [ ] **Step 2: Add stylesheet and chart palette contracts**

```python
def test_base_uses_single_stylesheet():
    template = (TEMPLATES / "base.html").read_text(encoding="utf-8")
    assert "css/style.css" in template
    assert "css/refinements.css" not in template


def test_chart_theme_uses_warm_paper_palette():
    charts = (STATIC_JS / "charts.js").read_text(encoding="utf-8").lower()
    assert "#d95d39" in charts
    assert "#fcfbf7" in charts
    assert "#36c5d8" not in charts
    assert "#0c1a2b" not in charts
```

- [ ] **Step 3: Run the focused tests and confirm they fail for the old design**

Run: `python -m pytest tests/test_frontend_contract.py -q`

Expected: the three new tests fail because the old CSS, second stylesheet link, and cyan/dark chart colors are still present; existing hook and polling tests pass.

- [ ] **Step 4: Commit the failing contract tests**

```bash
git add structguard_web/tests/test_frontend_contract.py
git commit -m "test: define warm paper frontend contract"
```

---

### Task 2: Replace the application shell and shared component styling

**Files:**
- Modify: `structguard_web/static/css/style.css`
- Modify: `structguard_web/static/css/refinements.css`
- Modify: `structguard_web/templates/base.html`
- Test: `structguard_web/tests/test_frontend_contract.py`

**Interfaces:**
- Consumes: existing class names (`sidebar`, `brand`, `topbar`, `content`, `metrics`, `panel`, `panel-head`, `button`, `live`) and existing `data-menu`, `data-clock`, and `data-page` hooks.
- Produces: opaque warm-paper tokens and shared shell/component rules without changing JavaScript selectors.

- [ ] **Step 1: Replace the root tokens and global canvas**

Use these exact core tokens at the start of `style.css`:

```css
:root{--bg:#f3f0e8;--surface:#fcfbf7;--surface-2:#e9e3d7;--surface-3:#f7f4ed;--line:#d8d0c2;--line-strong:#bdb3a3;--text:#252924;--muted:#746f65;--accent:#d95d39;--accent-strong:#ad3f24;--accent-soft:#f5ded5;--warning:#b7791f;--danger:#b53b32;--success:#2f7653;--radius:12px;--radius-sm:9px;--shadow:0 12px 32px rgba(63,51,38,.08)}
*{box-sizing:border-box}
html{background:var(--bg);color-scheme:light}
body{margin:0;min-height:100dvh;background:var(--bg);color:var(--text);font:14px/1.55 "Segoe UI","Microsoft YaHei",sans-serif}
```

The completed file must contain no `rgba(...)` background surfaces, `backdrop-filter`, `radial-gradient`, or glow box shadows. Alpha colors are allowed only for subtle shadows and ECharts-independent focus rings.

- [ ] **Step 2: Implement the shared shell**

Define an opaque `232px` fixed sidebar, compact `84px` top bar, `1680px` maximum content width, terracotta brand mark, selected navigation with a solid left marker, visible `:focus-visible` rings, and a mobile drawer at `760px`. Preserve `.sidebar.open`, `.menu`, and current template class names.

- [ ] **Step 3: Implement shared metrics, panels, buttons, status, and empty/loading states**

Use spacing and borders before shadows. Metrics may use a shared grid of opaque surfaces; `.panel` uses `background:var(--surface)`, `border:1px solid var(--line)`, and no gradient. Apply semantic status colors to `.normal`, `.danger`, `.risk`, `.live`, and `.status-dot` without glow.

- [ ] **Step 4: Consolidate the refinement rules and template link**

Move the existing `refinements.css` heading sizes into `style.css`, leave `refinements.css` empty except for a short migration comment, and remove this tag from `base.html`:

```html
<link rel="stylesheet" href="{{ url_for('static', filename='css/refinements.css') }}">
```

Keep the `style.css` tag and all scripts unchanged.

- [ ] **Step 5: Run the focused contract suite**

Run: `python -m pytest tests/test_frontend_contract.py -q`

Expected: warm-paper CSS and single-stylesheet tests pass; the chart palette test remains failing until Task 4.

- [ ] **Step 6: Commit the shell and shared styles**

```bash
git add structguard_web/static/css/style.css structguard_web/static/css/refinements.css structguard_web/templates/base.html
git commit -m "style: replace dark glass application shell"
```

---

### Task 3: Restyle every data surface and responsive state

**Files:**
- Modify: `structguard_web/static/css/style.css`
- Test: `structguard_web/tests/test_frontend_contract.py`

**Interfaces:**
- Consumes: current dashboard, realtime, history, alarms, report, and debug template class names.
- Produces: warm-paper styling for charts, gauge, sensor cards, lists, tables, report cards, filters, code input/output, mobile breakpoints, reduced motion, and print.

- [ ] **Step 1: Implement dashboard and live-monitoring components**

Style `.grid-main`, `.grid-lower`, `.chart`, `.gauge`, `.data-list`, `.alarm-list`, `.sensor-grid`, and `.sensor-card`. The gauge must use an opaque inner circle and a terracotta `conic-gradient`; it must not use glow or transparent glass.

- [ ] **Step 2: Implement filters, tables, report, and debug surfaces**

Style `.filters`, `.range-group`, `select`, `.table-wrap`, `table`, `.report-layout`, `.report-score`, `.debug-grid`, `textarea`, and `pre`. Inputs use warm-white backgrounds, visible borders, and terracotta focus rings. The code output may use opaque charcoal `#252924` with warm-white text as a functional exception.

- [ ] **Step 3: Implement responsive, reduced-motion, and print rules**

At `1100px`, fold metrics and sensors to two columns. At `760px`, use the existing sidebar drawer, make all major grids one column, keep the content padding at `16px`, and preserve table scrolling. Print rules hide sidebar/topbar/tools and remove shadows and colored backgrounds.

- [ ] **Step 4: Add mechanical responsive and print assertions**

```python
def test_theme_keeps_responsive_motion_and_print_guards():
    css = (STATIC_CSS / "style.css").read_text(encoding="utf-8").lower()
    assert "@media(max-width:760px)" in css
    assert "@media(prefers-reduced-motion:reduce)" in css
    assert "@media print" in css
    assert ".sidebar.open" in css
    assert "overflow:auto" in css
```

- [ ] **Step 5: Run the CSS and behavior contract tests**

Run: `python -m pytest tests/test_frontend_contract.py -q`

Expected: all tests except the Task 4 chart palette test pass.

- [ ] **Step 6: Commit the complete component system**

```bash
git add structguard_web/static/css/style.css structguard_web/tests/test_frontend_contract.py
git commit -m "style: refresh monitoring data surfaces"
```

---

### Task 4: Apply the warm-paper ECharts theme

**Files:**
- Modify: `structguard_web/static/js/charts.js`
- Test: `structguard_web/tests/test_frontend_contract.py`

**Interfaces:**
- Consumes: `api`, `createPoller`, `formatLocalTime`, `formatLocalDateTime`, `#overview-chart`, `#history-chart`, and all dashboard update hooks.
- Produces: identical data requests and updates with a new opaque tooltip and terracotta series palette.

- [ ] **Step 1: Replace only the shared chart theme values**

Use the following semantic palette while preserving the object structure and axis types:

```javascript
const chartTheme = {
  textStyle: { color: '#746f65' },
  grid: { left: 46, right: 24, top: 35, bottom: 35 },
  tooltip: {
    trigger: 'axis', backgroundColor: '#fcfbf7', borderColor: '#d8d0c2',
    textStyle: { color: '#252924' }, extraCssText: 'box-shadow:0 10px 30px rgba(63,51,38,.12);border-radius:9px;'
  },
  xAxis: {
    type: 'category', axisLine: { lineStyle: { color: '#bdb3a3' } },
    axisTick: { show: false }, axisLabel: { color: '#746f65' }
  },
  yAxis: {
    type: 'value', splitLine: { lineStyle: { color: '#e5dfd4' } },
    axisLabel: { color: '#746f65' }
  }
};
```

- [ ] **Step 2: Replace overview and history series colors**

Use `#D95D39` for line and item colors. Use an overview area gradient from `rgba(217,93,57,.20)` to `rgba(217,93,57,0)`. Do not alter data mapping, smoothing, symbols, resize handlers, or polling.

- [ ] **Step 3: Run the complete frontend contract suite**

Run: `python -m pytest tests/test_frontend_contract.py -q`

Expected: all frontend contract tests pass.

- [ ] **Step 4: Commit the chart theme**

```bash
git add structguard_web/static/js/charts.js
git commit -m "style: align charts with warm paper theme"
```

---

### Task 5: Run full regression and browser visual verification

**Files:**
- Modify only if verification exposes a specific defect in the files above.
- Test: `structguard_web/tests/`

**Interfaces:**
- Consumes: completed warm-paper CSS, base template, and chart theme.
- Produces: verified desktop/mobile pages with unchanged functional behavior.

- [ ] **Step 1: Run the complete automated suite**

Run from `structguard_web`: `python -m pytest -q`

Expected: all tests pass with no failures.

- [ ] **Step 2: Start the local Flask application**

Run from `structguard_web`: `python app.py`

Expected: the application listens on `http://127.0.0.1:5000` without startup errors.

- [ ] **Step 3: Inspect all six routes at desktop width**

Open `/`, `/realtime`, `/history`, `/alarms`, `/report`, and `/debug`. Verify opaque warm surfaces, terracotta accent consistency, no dark-blue or glass remnants, readable charts, stable data refresh, usable filters, table scrolling, and debug controls.

- [ ] **Step 4: Inspect mobile and print states**

At a viewport narrower than `760px`, verify the menu button opens the existing drawer, all grids collapse without clipping, and tables remain scrollable. On `/report`, verify print preview hides navigation/tools and uses a clean white report.

- [ ] **Step 5: Run mechanical residue scans**

Run:

```bash
rg -n "#07111f|#0c1a2b|#36c5d8|backdrop-filter|radial-gradient" structguard_web/static structguard_web/templates
```

Expected: no matches, except no false-positive documentation files are in scope.

- [ ] **Step 6: Run the complete suite again after any visual fix**

Run from `structguard_web`: `python -m pytest -q`

Expected: all tests pass.

- [ ] **Step 7: Commit any verification-only fixes**

If Step 3 or 4 required a correction:

```bash
git add structguard_web/static/css/style.css structguard_web/templates/base.html structguard_web/static/js/charts.js structguard_web/tests/test_frontend_contract.py
git commit -m "fix: polish warm paper responsive states"
```

If no correction was required, do not create an empty commit.
