"""Timestamp parsing shared by ingestion and database migration."""

from datetime import datetime, timezone


def canonical_timestamp(value):
    """Return a UTC ISO 8601 timestamp, or ``None`` for invalid input."""
    if not value or value == "string":
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).isoformat()
