"""Time zones, sessions, staleness, changes and missing data."""
from datetime import date, datetime, timedelta

from app import analytics, panels
from app.metrics import Series
from app.timeutil import (IST, UTC, market_open, missing_business_days, open_minutes_since, session,
                          stale_calendar, stale_daily)


def at(year, month, day, hour, minute=0):
    return datetime(year, month, day, hour, minute, tzinfo=UTC)


def test_sessions_follow_daylight_saving():
    # London opens 08:00 local: that is 07:00 UTC in summer but 08:00 UTC in winter.
    assert session(at(2026, 7, 1, 7, 30)) == "London"
    assert session(at(2026, 1, 7, 7, 30)) == "Asia"
    assert session(at(2026, 1, 7, 14, 0)) == "London + New York overlap"
    assert session(at(2026, 1, 7, 19, 0)) == "New York"
    assert session(at(2026, 1, 10, 12, 0)) == "Weekend - market closed"


def test_ist_display_offset():
    assert at(2026, 12, 30, 19, 0).astimezone(IST).strftime("%d %H:%M") == "31 00:30"


def test_market_hours():
    assert not market_open("globex", at(2026, 1, 7, 22, 30))  # 17:30 New York daily break
    assert market_open("fx", at(2026, 1, 7, 22, 30))
    assert not market_open("us_cash", at(2026, 1, 7, 14, 0))  # 09:00 New York
    assert not market_open("us_cash", at(2026, 12, 25, 16, 0), {date(2026, 12, 25)})


def test_weekend_does_not_make_a_friday_price_stale():
    friday_close, sunday = at(2026, 1, 9, 21, 55), at(2026, 1, 11, 12, 0)
    assert open_minutes_since("globex", friday_close, sunday) <= 5
    assert open_minutes_since("globex", at(2026, 1, 7, 10, 0), at(2026, 1, 7, 12, 0)) == 120


def test_business_day_staleness_skips_weekends_and_holidays():
    holidays = {date(2026, 12, 25)}
    assert missing_business_days(date(2026, 12, 24), date(2026, 12, 28), holidays) == 0
    assert stale_daily(date(2026, 12, 28), at(2026, 12, 30, 12), 3, holidays) is None
    assert stale_daily(date(2026, 12, 17), at(2026, 12, 30, 12), 4, holidays) is not None
    assert stale_calendar(date(2026, 11, 1), at(2026, 12, 30, 12), 80) is None
    assert stale_calendar(date(2026, 9, 1), at(2026, 12, 30, 12), 80) is not None


def test_changes_need_real_neighbouring_data():
    days = [date(2026, 1, d) for d in (5, 6, 7, 8, 9, 12)]
    points = list(zip(days, [4.00, 4.01, 4.02, 4.03, 4.04, 4.10]))
    assert analytics.change(points, 1, "bp") == 6
    assert round(analytics.change(points, 5, "bp")) == 10
    assert analytics.change(points, 20) is None
    holed = [(date(2026, 1, 5), 1.0), (date(2026, 2, 20), 2.0)]
    assert analytics.change(holed, 1) is None


def test_monthly_lookback_needs_the_exact_month():
    points = [(date(2025, 11, 1), 100.0), (date(2026, 10, 1), 102.0), (date(2026, 11, 1), 103.0)]
    assert analytics.month_back(points, 12) == 100.0
    assert analytics.month_back(points, 1) == 102.0
    assert analytics.month_back(points, 2) is None


def test_empty_database_shows_unavailable_everywhere(db, config):
    screen = panels.build(db, config, at(2026, 12, 30, 12))
    for key in ("drivers", "cross", "stress", "early", "lagging"):
        assert screen[key] and all(c["value"] in ("unavailable", "not entered") and not c["available"] for c in screen[key])


def test_old_fetch_is_marked_stale(db, config):
    db.save_observations("DGS2", [(date.today(), 4.0)], "FRED")
    assert Series(db, config, "DGS2", "fred", datetime.now(UTC)).stale is None
    later = Series(db, config, "DGS2", "fred", datetime.now(UTC) + timedelta(hours=10))
    assert "not refreshed" in later.stale
