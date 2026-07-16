# Sidebar Brand Scale Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Increase the StructGuard sidebar brand's visual prominence while keeping desktop alignment and mobile drawer behavior correct.

**Architecture:** Preserve the existing HTML and update only the sidebar, brand, mark, subtitle, and main-offset CSS declarations. Protect the exact agreed dimensions with a frontend contract test, then verify computed layout in desktop and mobile browser viewports.

**Tech Stack:** Flask templates, CSS custom properties, pytest, in-app browser

## Global Constraints

- Use a `248px` sidebar and matching desktop main offset.
- Use a `48px` SG mark, `22px` title, `12px` subtitle, and `14px` brand gap.
- Preserve the brand wording, navigation structure, colors, icons, and mobile drawer behavior.
- Do not stage or commit `structguard_web/structguard.db`.

---

### Task 1: Scale the sidebar brand and keep layout alignment

**Files:**
- Modify: `structguard_web/tests/test_frontend_contract.py`
- Modify: `structguard_web/static/css/style.css`

**Interfaces:**
- Consumes: Existing `.sidebar`, `.brand`, `.brand small`, `.brand-mark`, `main`, and mobile `main{margin-left:0}` selectors.
- Produces: A `248px` desktop sidebar with a larger brand block and an unchanged off-canvas mobile drawer.

- [ ] **Step 1: Write the failing dimension contract test**

Add this test to `structguard_web/tests/test_frontend_contract.py`:

```python
def test_sidebar_brand_uses_prominent_balanced_dimensions():
    css = (STATIC_CSS / "style.css").read_text(encoding="utf-8").lower()
    assert "width:248px;flex-direction:column" in css
    assert "main{min-width:0;margin-left:248px}" in css
    assert ".brand{display:flex;align-items:center;gap:14px" in css
    assert "color:var(--text);font-size:22px;font-weight:750" in css
    assert ".brand small{display:block;color:var(--muted);font-size:12px" in css
    assert ".brand-mark{display:grid;width:48px;height:48px" in css
    assert "main{margin-left:0}" in css
```

- [ ] **Step 2: Run the focused test and verify it fails**

Run from `structguard_web`:

```powershell
python -m pytest tests/test_frontend_contract.py::test_sidebar_brand_uses_prominent_balanced_dimensions -q
```

Expected: FAIL because the current CSS still uses `232px`, `40px`, `17px`, `10px`, and `12px` gap values.

- [ ] **Step 3: Apply the minimal CSS dimension changes**

Update the existing declarations to these values:

```css
.sidebar{width:248px}
.brand{gap:14px;font-size:22px}
.brand small{font-size:12px;letter-spacing:.8px}
.brand-mark{width:48px;height:48px;font-size:14px}
main{margin-left:248px}
```

Keep every other property in those declarations unchanged.

- [ ] **Step 4: Run focused and full tests**

Run from `structguard_web`:

```powershell
python -m pytest tests/test_frontend_contract.py::test_sidebar_brand_uses_prominent_balanced_dimensions -q
python -m pytest -q
```

Expected: focused test PASS; full suite reports 49 or more passing tests and no failures.

- [ ] **Step 5: Verify desktop and mobile browser layouts**

At a desktop viewport, confirm the sidebar width and main offset both compute to `248px`, the mark computes to `48px`, and the title/subtitle compute to `22px`/`12px` without wrapping. At a viewport below `760px`, confirm main margin is `0px`, the closed sidebar is translated fully left, and the open sidebar remains usable.

- [ ] **Step 6: Commit only CSS and test files**

```powershell
git add structguard_web/tests/test_frontend_contract.py structguard_web/static/css/style.css
git commit -m "style: strengthen sidebar brand hierarchy"
```
