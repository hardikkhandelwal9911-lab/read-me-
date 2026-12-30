"""Time zones, trading sessions, market hours and staleness rules.

Everything is stored in UTC. The screen converts to Indian time (IST).
"""
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

UTC = timezone.utc
IST = ZoneInfo("Asia/Kolkata")
NEW_YORK = ZoneInfo("America/New_York")
LONDON = ZoneInfo("Europe/London")
TOKYO = ZoneInfo("Asia/Tokyo")


def utcnow() -> datetime:
    return datetime.now(UTC)


def iso(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="seconds")


def parse(text: str) -> datetime:
    moment = datetime.fromisoformat(text)
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def _open_between(moment: datetime, zone: ZoneInfo, start: int, end: int) -> bool:
    local = moment.astimezone(zone)
    return local.weekday() < 5 and start <= local.hour < end


def session(moment: datetime) -> str:
    """Which currency trading session is active. Daylight saving is automatic."""
    if not market_open("fx", moment):
        return "Weekend - market closed"
    london = _open_between(moment, LONDON, 8, 17)
    new_york = _open_between(moment, NEW_YORK, 8, 17)
    if london and new_york:
        return "London + New York overlap"
    if london:
        return "London"
    if new_york:
        return "New York"
    if _open_between(moment, TOKYO, 9, 18):
        return "Asia"
    return "Between sessions"


def market_open(market: str, moment: datetime, holidays: set[date] = frozenset()) -> bool:
    local = moment.astimezone(NEW_YORK)
    day, clock = local.weekday(), local.time()
    if market == "us_cash":
        return day < 5 and local.date() not in holidays and time(9, 30) <= clock < time(16, 0)
    reopen = 18 if market == "globex" else 17
    if day == 5:
        return False
    if day == 6:
        return clock.hour >= reopen
    if day == 4 and clock.hour >= 17:
        return False
    if market == "globex" and clock.hour == 17:
        return False
    return True


def open_minutes_since(market: str, then: datetime, now: datetime, holidays: set[date] = frozenset()) -> int:
    """How many minutes the market has been open between two moments."""
    if now - then > timedelta(days=14):
        return 14 * 24 * 60
    total, cursor, step = 0, then, timedelta(minutes=5)
    while cursor + step <= now:
        cursor += step
        if market_open(market, cursor, holidays):
            total += 5
    return total


def missing_business_days(last: date, today: date, holidays: set[date] = frozenset()) -> int:
    """Working days strictly between the last data date and today."""
    count, cursor = 0, last + timedelta(days=1)
    while cursor < today:
        if cursor.weekday() < 5 and cursor not in holidays:
            count += 1
        cursor += timedelta(days=1)
    return count


def stale_daily(last: date, now: datetime, limit: int, holidays: set[date] = frozenset()) -> str | None:
    missing = missing_business_days(last, now.date(), holidays)
    return f"{missing} business days of data missing" if missing > limit else None


def stale_calendar(last: date, now: datetime, limit: int) -> str | None:
    age = (now.date() - last).days
    return f"figure refers to {age} days ago" if age > limit else None


def stale_fetch(fetched_at: str, now: datetime, limit_hours: float) -> str | None:
    hours = (now - parse(fetched_at)).total_seconds() / 3600
    return f"not refreshed for {hours:.1f} hours" if hours > limit_hours else None
