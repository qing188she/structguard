# Render Deployment Fix Design

## Goal

Make the Flask application deploy reliably on Render and prevent the service configuration from drifting away from the repository.

## Root Cause

Render installs `structguard_web/requirements.txt` and starts the service with `gunicorn app:app`. The requirements file does not declare Gunicorn, so the start command is unavailable and Render exits with status 127. The existing `structguard_web/app.py` already exports the required `app` object.

## Design

1. Add a bounded Gunicorn dependency to `structguard_web/requirements.txt` while retaining the existing development and test dependencies.
2. Add a repository-level `render.yaml` defining one Python web service with:
   - root directory `structguard_web`
   - build command `pip install -r requirements.txt`
   - start command `gunicorn app:app`
   - automatic deployment enabled
3. Keep application code unchanged because the WSGI entry point is already valid.

## Error Handling and Operations

Gunicorn will bind to the port supplied by Render through its environment. Render build failures remain visible in deployment logs. Runtime database persistence is outside this narrowly scoped fix; the existing SQLite behavior is unchanged.

## Verification

Treat this as a deployment-configuration change rather than application behavior requiring a unit test. Verify it with a clean isolated Python environment:

1. Install only `structguard_web/requirements.txt`.
2. Confirm Gunicorn is installed and importable.
3. Start `gunicorn app:app` from `structguard_web` with a temporary local bind address.
4. Request the root page and confirm an HTTP success response.
5. Run the complete existing pytest suite.

## Non-goals

- Changing application features or routes.
- Migrating SQLite to a managed database.
- Editing Render through its web dashboard.
