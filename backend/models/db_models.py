"""Database-independent timestamp helper; persistence uses SQL statements."""
from datetime import datetime, timezone


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)
