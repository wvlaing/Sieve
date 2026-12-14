from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

EASTERN = ZoneInfo("America/New_York")


def now() -> datetime:
    return datetime.now(UTC)


def days_ago(days: int) -> datetime:
    return now() - timedelta(days=days)


def today() -> date:
    """Today's date on the Eastern clock."""
    return datetime.now(EASTERN).date()


def to_utc(value: date | datetime) -> datetime:
    """A date counts as midnight UTC. Lets a posted value be compared with a cutoff."""
    if isinstance(value, datetime):  # check datetime first: it's a subclass of date
        return value.astimezone(UTC)
    return datetime.combine(value, datetime.min.time(), tzinfo=UTC)


def to_eastern(value: datetime) -> datetime:
    """Same moment, shown on the Eastern clock. Used by the clean layer."""
    return value.astimezone(EASTERN)


def parse_posted(value: str | None) -> date | datetime | None:
    """ISO string -> a UTC datetime if it has a time, a date if not, None if missing."""
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        return None
    if len(value) <= 10:  # '2026-09-03', no time
        return dt.date()
    return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)


def parse_epoch_ms(ms: float | None) -> datetime | None:
    """Epoch milliseconds -> UTC datetime, or None."""
    if not isinstance(ms, int | float) or ms <= 0:
        return None
    return datetime.fromtimestamp(ms / 1000, tz=UTC)


def fill_posted(posted: date | datetime | None, seen: datetime) -> datetime:
    """Whatever part the site didn't give comes from `seen`."""
    if posted is None:
        return seen
    # check datetime first: it's a subclass of date
    if not isinstance(posted, datetime):
        posted = datetime.combine(posted, seen.timetz())
    return min(posted, seen)  # a date in the future is their typo
