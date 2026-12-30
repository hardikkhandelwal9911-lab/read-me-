"""Calendar, headlines, positioning, manual inputs and the web server."""
from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app import analysis_panels, manual, panels, scheduler
from app.api import create_app
from app.fetchers import calendar, cftc, rss
from app.timeutil import UTC

NOW = datetime(2026, 12, 30, 17, 0, tzinfo=UTC)
EVENT = {"title": "FOMC Meeting Minutes", "country": "USD", "date": "2026-12-30T14:00:00-05:00",
         "impact": "High", "forecast": "", "previous": ""}


def test_calendar_filters_and_converts_to_utc():
    other = {**EVENT, "country": "AUD"}
    low = {**EVENT, "impact": "Low"}
    events = calendar.parse([EVENT, other, low])
    assert [e["time_utc"] for e in events] == ["2026-12-30T19:00:00+00:00"] and events[0]["actual"] is None


def test_wait_appears_within_two_hours_of_a_us_event(db, config):
    db.replace_calendar(calendar.parse([EVENT]))
    assert panels.build(db, config, NOW)["verdict"]["wait"] is True
    assert panels.build(db, config, NOW - timedelta(hours=1))["verdict"]["wait"] is False
    assert panels.build(db, config, NOW + timedelta(hours=3))["verdict"]["wait"] is False


def test_rescheduled_event_does_not_linger(db):
    first = calendar.parse([EVENT, {**EVENT, "title": "CPI", "date": "2026-12-31T08:30:00-05:00"}])
    db.replace_calendar(first)
    moved = calendar.parse([EVENT, {**EVENT, "title": "CPI", "date": "2026-12-31T08:00:00-05:00"}])
    db.replace_calendar(moved + calendar.parse([{**EVENT, "title": "Later", "date": "2026-12-31T10:00:00-05:00"}]))
    assert sorted(e["title"] for e in db.calendar(NOW - timedelta(days=1))) == ["CPI", "FOMC Meeting Minutes", "Later"]


def test_calendar_is_not_retried_quickly():
    status = {"failures": 1, "last_attempt": NOW.isoformat()}
    assert not scheduler.is_due(status, timedelta(hours=1), NOW + timedelta(minutes=5), timedelta(minutes=15))


def test_headline_tags_match_whole_words(config):
    words = config["headlines"]["keywords"]
    assert rss.tags_for("Fed warning on rates and gold", words) == ["Fed", "rate", "gold"]
    assert "war" not in rss.tags_for("A warning was issued", words)


def test_duplicate_headlines_are_removed(db, config):
    feed = b"""<rss version="2.0"><channel><item><title>Gold rises</title><link>https://a.test/1</link>
    <pubDate>Wed, 30 Dec 2026 10:00:00 GMT</pubDate></item><item><title>Gold  Rises!</title>
    <link>https://b.test/2</link><pubDate>Wed, 30 Dec 2026 11:00:00 GMT</pubDate></item>
    <item><title>Bad link</title><link>javascript:alert(1)</link><pubDate>Wed, 30 Dec 2026 11:00:00 GMT</pubDate></item>
    </channel></rss>"""
    db.add_headlines(rss.parse(feed, "t", config["headlines"]["keywords"]))
    assert [h["title"] for h in db.headlines()] == ["Gold rises"]


def test_cot_net_position():
    rows = [{"report_date_as_yyyy_mm_dd": "2026-12-21T00:00:00.000", "noncomm_positions_long_all": "219516",
             "noncomm_positions_short_all": "49703"}]
    assert cftc.parse(rows) == [(date(2026, 12, 21), 169813.0)]


def test_manual_values_are_checked():
    with pytest.raises(ValueError):
        manual.validate({"fed_cut": "140"}, None)
    with pytest.raises(ValueError):
        manual.validate({"data_surprise": "Boiling"}, None)
    with pytest.raises(ValueError):
        manual.validate({"weekly_note": "  "}, None)
    with pytest.raises(ValueError):
        manual.validate({"gld_tonnes": "900"}, "2999-01-01")


def test_server_saves_inputs_and_warns_when_old(db, config):
    client = TestClient(create_app(db, config))
    assert client.get("/").status_code == 200
    assert client.post("/api/manual", json={"values": {"data_surprise": "Soft"}}).status_code == 200
    assert client.post("/api/manual", data={"values": "x"}).status_code == 422
    assert client.post("/api/manual", json={"values": {"gld_tonnes": "900"}, "as_of": "2026-01-01"}).status_code == 200
    screen = client.get("/api/dashboard").json()
    fields = {f["key"]: f for f in screen["manual"]}
    assert fields["gld_tonnes"]["old"] and not fields["data_surprise"]["old"]
    assert {f["name"]: f["score"] for f in screen["verdict"]["factors"]}["Data surprise"] == 1
    assert client.get("/api/dashboard", headers={"Host": "evil.example"}).status_code == 400


def test_crowded_gold_position_is_flagged(db, config):
    start = date.today() - timedelta(weeks=59)
    db.save_observations("COT:088691", [(start + timedelta(weeks=i), 1000 + i) for i in range(60)], "CFTC")
    get = panels.load_all(db, config, datetime.now(UTC))
    gold = analysis_panels.positioning(get, config)[0]
    assert gold["percentile"] == 100 and gold["effect"] == -1 and gold["change"] == 1


def test_history_saves_one_row_per_day_and_never_back_fills(db, config):
    assert panels.build(db, config, NOW)["history"] == []
    panels.save_snapshot(db, config, NOW)
    assert db.score_history() == []  # no gold price, so nothing is recorded
    db.save_score(date(2026, 12, 29), 1, "Stand aside", True, 3550.0, [{"name": "Dollar index", "score": 1}])
    db.save_score(date(2026, 12, 29), -1, "Stand aside", True, 3555.0, [{"name": "Dollar index", "score": -1}])
    assert [(r["day"], r["total"]) for r in panels.build(db, config, NOW)["history"]] == [("2026-12-29", -1)]


def test_typed_figures_and_fed_range_have_their_own_cards(db, config):
    db.add_manual("pmi_new_orders", "49.5", date(2026, 12, 30))
    db.add_manual("fed_hold", "80", date(2026, 12, 30))
    db.save_observations("DFEDTARU", [(date(2026, 12, 30), 4.25)], "FRED")
    db.save_observations("DFEDTARL", [(date(2026, 12, 30), 4.00)], "FRED")
    screen = panels.build(db, config, NOW)
    early = {c["id"]: c for c in screen["early"]}
    top = {c["id"]: c for c in screen["drivers"]}
    assert early["pmi"]["value"] == "New orders 49.5"
    assert top["fed-range"]["value"] == "4.00 – 4.25%" and top["expectations"]["value"] == "hold 80%"


@pytest.mark.parametrize("headers", [{"Content-Type": "text/plain"}, {}])
def test_server_rejects_posts_another_website_could_send_silently(db, config, headers):
    client = TestClient(create_app(db, config))
    reply = client.post("/api/manual", content='{"values": {"weekly_note": "x"}}', headers=headers)
    assert reply.status_code == 422 and db.latest_manual() == {}
