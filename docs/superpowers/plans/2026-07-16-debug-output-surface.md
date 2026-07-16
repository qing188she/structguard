# IoTDA Debug Output Surface Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the IoTDA response code window use the same warm paper colors as the request input window.

**Architecture:** Keep the existing template and behavior intact. Add a CSS contract assertion, then replace only the response window's background and foreground declarations with the existing warm-paper tokens.

**Tech Stack:** Flask templates, CSS custom properties, pytest

## Global Constraints

- Preserve the existing two-column layout, headings, status, monospace font, fixed height, scrolling, and mobile behavior.
- Do not modify request handling, JSON formatting, response state, or template structure.
- Do not stage or commit `structguard_web/structguard.db`.

---

### Task 1: Unify the debug response surface colors

**Files:**
- Modify: `structguard_web/tests/test_frontend_contract.py`
- Modify: `structguard_web/static/css/style.css`

**Interfaces:**
- Consumes: CSS tokens `var(--surface-3)`, `var(--text)`, and the existing `.debug-grid pre` selector.
- Produces: A light read-only response surface that retains the existing `<pre data-debug-output>` behavior.

- [ ] **Step 1: Write the failing style contract test**

Add this assertion to `test_warm_paper_theme_replaces_dark_glass_shell`:

```python
assert ".debug-grid pre{overflow:auto;background:var(--surface-3);color:var(--text);white-space:pre-wrap}" in css
```

- [ ] **Step 2: Run the focused test and verify it fails**

Run from `structguard_web`:

```powershell
python -m pytest tests/test_frontend_contract.py::test_warm_paper_theme_replaces_dark_glass_shell -q
```

Expected: FAIL because `.debug-grid pre` still uses `background:#252924;color:#f6f1e7`.

- [ ] **Step 3: Apply the minimal CSS change**

Replace the existing response declaration with:

```css
.debug-grid pre{overflow:auto;background:var(--surface-3);color:var(--text);white-space:pre-wrap}
```

- [ ] **Step 4: Run the focused and full test suites**

Run from `structguard_web`:

```powershell
python -m pytest tests/test_frontend_contract.py::test_warm_paper_theme_replaces_dark_glass_shell -q
python -m pytest -q
```

Expected: focused test PASS; full suite reports 48 or more passing tests and no failures.

- [ ] **Step 5: Verify the page visually**

Start `python app.py`, open `http://127.0.0.1:5000/debug`, load an example, submit it, and confirm both code windows use the warm-white background and dark text while the response remains scrollable.

- [ ] **Step 6: Commit only code and test files**

```powershell
git add structguard_web/tests/test_frontend_contract.py structguard_web/static/css/style.css
git commit -m "style: unify debug response surface colors"
```
