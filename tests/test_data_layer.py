"""Fetchers, storage, secrets and retry behaviour. No internet needed."""
from datetime import date, datetime, timedelta

import pandas as pd
import pytest

from app import scheduler
from app.config import redact
from app.fetchers import base, fred, yahoo
from app.timeutil import UTC


class Reply:
    def __init__(self, status, headers=None):
        self.status_code, self.headers = status, headers or {}


def test_fred_skips_missing_values_instead_of_filling():
    payload = {"observations": [{"date": "2026-12-24", "value": "2.87"}, {"date": "2026-12-25", "value": "."}]}
    assert fred.parse_observations(payload) == [(date(2026, 12, 24), 2.87)]


def test_fred_without_key_explains_what_to_do(db, config, monkeypatch):
    monkeypatch.setattr(fred, "fred_key", lambda: "")
    with pytest.raises(base.FetchError, match="FRED key"):
        fred.fetch(db, config)


def test_secret_key_is_removed_from_messages(monkeypatch):
    monkeypatch.setenv("FRED_API_KEY", "abc123secret")
    assert "abc123secret" not in redact("GET /x?api_key=abc123secret&a=1 failed for abc123secret")
    assert redact("url?api_key=zzz999&file_type=json") == "url?api_key=***&file_type=json"


def test_retries_with_backoff_then_gives_up(monkeypatch):
    calls, naps = [], []
    monkeypatch.setattr(base.requests, "get", lambda *a, **k: calls.append(1) or Reply(503))
    with pytest.raises(base.FetchError, match="HTTP 503"):
        base.http_get("https://example.test/x?api_key=secret", sleep=naps.append)
    assert len(calls) == 3 and naps == [1, 2]


def test_bad_request_is_not_retried(monkeypatch):
    calls = []
    monkeypatch.setattr(base.requests, "get", lambda *a, **k: calls.append(1) or Reply(400))
    with pytest.raises(base.FetchError) as caught:
        base.http_get("https://example.test/x?api_key=secret", sleep=lambda s: None)
    assert len(calls) == 1 and "secret" not in str(caught.value)


def test_long_rate_limit_stops_instead_of_waiting(monkeypatch):
    naps = []
    monkeypatch.setattr(base.requests, "get", lambda *a, **k: Reply(429, {"Retry-After": "300"}))
    with pytest.raises(base.FetchError, match="429"):
        base.http_get("https://example.test/x", sleep=naps.append)
    assert naps == []


def test_one_failed_item_does_not_stop_the_others():
    done = []

    def boom():
        raise ValueError("broken")

    with pytest.raises(base.FetchError, match="bad: broken"):
        base.collect({"bad": boom, "good": lambda: done.append(1)})
    assert done == [1]


def test_yahoo_empty_days_are_dropped():
    index = pd.to_datetime(["2026-12-28", "2026-12-29"])
    frame = pd.DataFrame({"Close": [float("nan"), 10.0], "High": [1, 11.0], "Low": [1, 9.0]}, index=index)
    assert yahoo.clean_rows(frame) == [(date(2026, 12, 29), 10.0, 11.0, 9.0)]


def test_database_updates_rather_than_duplicates(db):
    db.save_observations("X", [(date(2026, 1, 2), 1.0)], "t")
    db.save_observations("X", [(date(2026, 1, 2), 2.0)], "t")
    assert [r["value"] for r in db.observations("X")] == [2.0]


def test_failed_source_backs_off(db, config):
    def fail(*_):
        raise RuntimeError("down")

    scheduler.run_source(db, config, "fred", fail)
    status = db.statuses()["fred"]
    assert status["failures"] == 1 and status["last_success"] is None
    now = datetime.now(UTC)
    every = timedelta(hours=1)
    assert not scheduler.is_due(status, every, now)
    assert scheduler.is_due(status, every, now + timedelta(minutes=3))


def test_older_quote_never_replaces_a_newer_one(db):
    newer = datetime(2026, 1, 7, 15, 0, tzinfo=UTC)
    db.save_quote("X", 2.0, newer, "t")
    db.save_quote("X", 1.0, newer - timedelta(hours=1), "t")
    assert db.quote("X")["price"] == 2.0
    db.save_quote("X", 3.0, newer + timedelta(minutes=1), "t")
    assert db.quote("X")["price"] == 3.0


class FakeTicker:
    history_metadata = {"regularMarketPrice": 6.66, "regularMarketTime": 1798641855}

    def __init__(self, symbol):
        pass

    def history(self, **kwargs):
        return pd.DataFrame()


def test_empty_history_is_recorded_only_for_the_own_record_pair(db, monkeypatch):
    monkeypatch.setattr(yahoo.yf, "Ticker", FakeTicker)
    yahoo.fetch_one(db, "CNH=X")
    assert len(db.observations("CNH=X")) == 1 and db.quote("CNH=X")["price"] == 6.66
    with pytest.raises(base.FetchError):
        yahoo.fetch_one(db, "GC=F")
