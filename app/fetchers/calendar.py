"""This week's economic events from the free ForexFactory export (no 'actual' figures)."""
from app.fetchers.base import FetchError, http_get
from app.timeutil import iso, parse as parse_time

URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
COUNTRIES = {"USD", "EUR", "JPY", "GBP"}
IMPACTS = {"High", "Medium"}


def parse(events: list[dict]) -> list[dict]:
    out = []
    for event in events:
        if event.get("country") in COUNTRIES and event.get("impact") in IMPACTS:
            out.append({"time_utc": iso(parse_time(event["date"])), "country": event["country"],
                        "title": event["title"], "impact": event["impact"],
                        "forecast": event.get("forecast") or "", "previous": event.get("previous") or "",
                        "actual": event.get("actual")})
    return out


def fetch(db, config: dict) -> None:
    # One request per refresh: the publisher limits how often this file may be downloaded.
    events = parse(http_get(URL, attempts=1).json())
    if not events:
        raise FetchError("the feed listed no matching events")
    db.replace_calendar(events)
