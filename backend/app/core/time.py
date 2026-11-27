from datetime import UTC, datetime


def utcnow() -> datetime:
    """Timezone-aware current UTC time. Use instead of ``datetime.utcnow()``."""
    return datetime.now(UTC)
