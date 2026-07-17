# Main Integration and Safe Cleanup Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Remove confirmed repository redundancy, preserve runtime database data, integrate the warm-paper branch into `main`, and push the verified result to GitHub.

**Architecture:** Perform cleanup and its regression test on `codex/warm-paper-ui`, then protect the main-workspace database with the existing SQLite online backup API. Fetch and verify remote ancestry before a fast-forward merge, rerun all integrity gates on `main`, and push only when local and remote history remain safe.

**Tech Stack:** Git, Python 3, Flask project, pytest, SQLite backup API, PowerShell

## Global Constraints

- Delete only `structguard_web/static/css/refinements.css` and `structguard_web/static/img/README.md` as confirmed redundant tracked files.
- Ignore but do not delete `.superpowers/` and `.workbuddy/`.
- Do not stage, overwrite, reset, or discard `structguard_web/structguard.db` runtime changes.
- Never force-push; stop if `origin/main` is not an ancestor of the integration branch.
- Keep `codex/warm-paper-ui` and its linked worktree after the push because its database is modified.

---

### Task 1: Enforce repository hygiene and remove confirmed placeholders

**Files:**
- Modify: `.gitignore`
- Modify: `structguard_web/tests/test_frontend_contract.py`
- Delete: `structguard_web/static/css/refinements.css`
- Delete: `structguard_web/static/img/README.md`

**Interfaces:**
- Consumes: `STATIC_CSS`, repository root derived from `Path(__file__).parents[2]`, and existing single-stylesheet contract.
- Produces: A repository with one frontend stylesheet and ignored local tool state.

- [ ] **Step 1: Write the failing repository-hygiene test**

Add to `structguard_web/tests/test_frontend_contract.py`:

```python
def test_repository_excludes_obsolete_frontend_placeholders_and_local_tool_state():
    repository_root = Path(__file__).parents[2]
    ignore = (repository_root / ".gitignore").read_text(encoding="utf-8")
    assert not (STATIC_CSS / "refinements.css").exists()
    assert not (STATIC_CSS.parent / "img" / "README.md").exists()
    assert ".superpowers/" in ignore
    assert ".workbuddy/" in ignore
```

- [ ] **Step 2: Run the focused test and verify it fails**

Run from `structguard_web`:

```powershell
python -m pytest tests/test_frontend_contract.py::test_repository_excludes_obsolete_frontend_placeholders_and_local_tool_state -q
```

Expected: FAIL because both placeholder files exist and both local tool directories are absent from `.gitignore`.

- [ ] **Step 3: Apply the minimal cleanup**

Append to the root `.gitignore` local-state section:

```gitignore
.superpowers/
.workbuddy/
```

Delete the two confirmed placeholder files. Do not alter business source, templates, documentation, or the database.

- [ ] **Step 4: Run focused and full tests plus residue checks**

Run from `structguard_web`:

```powershell
python -m pytest tests/test_frontend_contract.py::test_repository_excludes_obsolete_frontend_placeholders_and_local_tool_state -q
python -m pytest -q
```

Run from repository root:

```powershell
rg -n "refinements\.css|static/img/README\.md" structguard_web/templates structguard_web/static
git status --short
```

Expected: focused test PASS; full suite reports 50 or more tests passing; residue search returns no matches; status lists the intended cleanup plus the untouched modified database.

- [ ] **Step 5: Commit only cleanup files and test**

```powershell
git add .gitignore structguard_web/tests/test_frontend_contract.py structguard_web/static/css/refinements.css structguard_web/static/img/README.md
git commit -m "chore: remove obsolete frontend placeholders"
```

### Task 2: Back up data and establish integration safety gates

**Files:**
- Runtime backup only: `structguard_web/backups/structguard-<timestamp>.db` (Git-ignored)

**Interfaces:**
- Consumes: `structguard.database.backup_database`, local `main`, `codex/warm-paper-ui`, and `origin/main`.
- Produces: A verified SQLite backup and proof that remote history can be integrated without force.

- [ ] **Step 1: Record current branch tips and database status**

```powershell
git rev-parse main
git rev-parse codex/warm-paper-ui
git status --short
```

Expected: the only unrelated tracked modification is `structguard_web/structguard.db`.

- [ ] **Step 2: Create and verify an online SQLite backup**

Run from the main workspace `structguard_web` directory:

```powershell
python -c "from structguard.database import backup_database,connect_database; p=backup_database('structguard.db'); c=connect_database(p); print(p); print(c.execute('PRAGMA integrity_check').fetchone()[0]); c.close()"
```

Expected: prints the backup path followed by `ok`.

- [ ] **Step 3: Fetch and validate remote ancestry**

```powershell
git fetch origin
git remote get-url origin
git merge-base --is-ancestor origin/main codex/warm-paper-ui
```

Expected: remote URL is `https://github.com/qing188she/structguard.git`; ancestry command exits 0. Stop without merging if it does not.

### Task 3: Fast-forward main and verify the integrated project

**Files:**
- Git branch update only: `main`

**Interfaces:**
- Consumes: verified `codex/warm-paper-ui`, protected main-workspace database, and fetched `origin/main`.
- Produces: a fully tested local `main` that retains the uncommitted database.

- [ ] **Step 1: Fast-forward main from the main workspace**

```powershell
git merge --ff-only codex/warm-paper-ui
```

Expected: `main` advances to the cleanup commit without changing `structguard_web/structguard.db` in the working tree.

- [ ] **Step 2: Run the complete post-merge test suite**

Run from main `structguard_web`:

```powershell
python -m pytest -q
```

Expected: 50 or more passing tests and no failures.

- [ ] **Step 3: Verify repository and database integrity**

```powershell
python -c "from structguard.database import connect_database; c=connect_database('structguard.db'); print(c.execute('PRAGMA integrity_check').fetchone()[0]); c.close()"
rg -n "refinements\.css|static/img/README\.md" structguard_web/templates structguard_web/static
git status --short
```

Expected: database prints `ok`; residue search returns no matches; Git status shows only the preserved modified database.

### Task 4: Push and verify GitHub main

**Files:**
- Remote ref update only: `origin/main`

**Interfaces:**
- Consumes: fully verified local `main` and configured `origin`.
- Produces: matching local and GitHub `main` commit IDs.

- [ ] **Step 1: Push without force**

```powershell
git push origin main
```

Expected: fast-forward push succeeds.

- [ ] **Step 2: Verify remote equality**

```powershell
git fetch origin
git rev-parse main
git rev-parse origin/main
git status --short
```

Expected: both revision IDs are identical; status shows only the preserved database modification.
