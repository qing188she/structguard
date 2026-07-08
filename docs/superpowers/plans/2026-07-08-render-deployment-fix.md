# Render Deployment Fix Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make StructGuard install and start successfully as a Python web service on Render.

**Architecture:** Keep the existing Flask application and WSGI entry point unchanged. Declare Gunicorn as a production dependency and keep the complete Render service definition in a repository-level Blueprint.

**Tech Stack:** Python, Flask, Gunicorn, pytest, Render Blueprints

## Global Constraints

- The Render service root directory is exactly `structguard_web`.
- The build command is exactly `pip install -r requirements.txt`.
- The start command is exactly `gunicorn app:app`.
- Existing application behavior and SQLite storage behavior remain unchanged.
- The configuration change is verified with deployment-equivalent checks instead of a new application unit test, as approved by the user.

---

### Task 1: Declare the production server dependency

**Files:**
- Modify: `structguard_web/requirements.txt`

**Interfaces:**
- Consumes: Render's existing `pip install -r requirements.txt` build command.
- Produces: A `gunicorn` executable compatible with the `gunicorn app:app` start command.

- [ ] **Step 1: Capture the failing dependency assertion**

Run from the repository root:

```powershell
Select-String -Path structguard_web/requirements.txt -Pattern '^gunicorn>='
```

Expected: no match, demonstrating that the production server dependency is absent.

- [ ] **Step 2: Add the bounded dependency**

Set `structguard_web/requirements.txt` to:

```text
Flask>=3.1,<4
gunicorn>=23,<24
pytest>=8.4,<9
```

- [ ] **Step 3: Verify the dependency assertion**

Run:

```powershell
Select-String -Path structguard_web/requirements.txt -Pattern '^gunicorn>=23,<24$'
```

Expected: one match.

### Task 2: Define the Render Blueprint

**Files:**
- Create: `render.yaml`

**Interfaces:**
- Consumes: `structguard_web/app.py` module-level `app` object and Task 1's Gunicorn executable.
- Produces: One Render Python web service named `structguard`.

- [ ] **Step 1: Capture the missing Blueprint assertion**

Run:

```powershell
Test-Path render.yaml
```

Expected: `False`.

- [ ] **Step 2: Add the Blueprint**

Create `render.yaml` with:

```yaml
services:
  - type: web
    name: structguard
    runtime: python
    rootDir: structguard_web
    buildCommand: pip install -r requirements.txt
    startCommand: gunicorn app:app
    autoDeploy: true
```

- [ ] **Step 3: Verify the Blueprint structure**

Load `render.yaml` with Python and PyYAML, then assert that the first service has `type == "web"`, `runtime == "python"`, `rootDir == "structguard_web"`, `buildCommand == "pip install -r requirements.txt"`, and `startCommand == "gunicorn app:app"`.

Expected: all assertions pass with exit code 0.

### Task 3: Run deployment-equivalent verification

**Files:**
- Verify: `structguard_web/requirements.txt`
- Verify: `render.yaml`
- Verify: `structguard_web/app.py`
- Test: `structguard_web/tests/`

**Interfaces:**
- Consumes: the dependency list, Blueprint, and existing WSGI entry point.
- Produces: evidence that Render can install the declared server and import the application, plus regression evidence for existing behavior.

- [ ] **Step 1: Install requirements into an isolated temporary environment**

Create a temporary virtual environment, upgrade pip, then run:

```powershell
python -m pip install -r structguard_web/requirements.txt
```

Expected: exit code 0 and Gunicorn 23.x installed. If sandboxed network access blocks installation, rerun only this installation with network approval.

- [ ] **Step 2: Verify the production entry point**

From `structguard_web`, run Python in the isolated environment and execute:

```python
import gunicorn
from app import app
assert app is not None
```

Expected: exit code 0. Because the local host is Windows and Gunicorn targets Unix, process startup is verified by import/config checks locally; Render performs the actual Linux process launch.

- [ ] **Step 3: Run the full application test suite**

From `structguard_web`, run:

```powershell
python -m pytest -q
```

Expected: all tests pass with exit code 0.

- [ ] **Step 4: Inspect the final change set**

Run `git diff --check` and `git diff -- structguard_web/requirements.txt render.yaml`.

Expected: no whitespace errors and only the approved deployment changes.

- [ ] **Step 5: Commit the implementation**

```powershell
git add structguard_web/requirements.txt render.yaml
git commit -m "fix: configure Render deployment"
```
