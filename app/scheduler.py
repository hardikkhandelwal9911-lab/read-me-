"""Decides when each source is due and runs it in the background."""
import logging
from datetime import datetime, timedelta

from apscheduler.schedulers.background import BackgroundScheduler

from app.config import redact
from app.fetchers import boe, bundesbank, calendar, cftc, fred, mof, rss, yahoo
from app.timeutil import parse, utcnow

log = logging.getLogger("scheduler")


def intervals(config: dict) -> dict[str, tuple]:
    r = config["refresh"]
    minutes = lambda key: timedelta(minutes=r[key])
    return {
        "yahoo": (yahoo.fetch, timedelta(seconds=r["yahoo_seconds"])),
        "fred": (fred.fetch, minutes("fred_minutes")),
        "bundesbank": (bundesbank.fetch, minutes("bundesbank_minutes")),
        "mof": (mof.fetch, minutes("mof_minutes")),
        "boe": (boe.fetch, minutes("boe_minutes")),
        "cftc": (cftc.fetch, minutes("cftc_minutes")),
        "calendar": (calendar.fetch, minutes("calendar_minutes")),
        "headlines": (rss.fetch, minutes("headlines_minutes")),
    }


def is_due(status: dict | None, every: timedelta, now: datetime, floor: timedelta = timedelta(0)) -> bool:
    """After a failure, retry sooner, waiting longer after each new failure."""
    if not status:
        return True
    wait = every
    if status["failures"]:
        wait = max(floor, min(every, timedelta(minutes=2) * 2 ** min(status["failures"] - 1, 6)))
    return now - parse(status["last_attempt"]) >= wait - timedelta(seconds=5)


def run_source(db, config: dict, name: str, fetcher) -> None:
    try:
        fetcher(db, config)
        db.record_status(name, None)
    except Exception as error:
        message = redact(error)
        log.error("%s failed: %s", name, message)
        db.record_status(name, message[:800])


def tick(db, config: dict, name: str) -> None:
    fetcher, every = intervals(config)[name]
    floor = timedelta(minutes=15) if name == "calendar" else timedelta(0)
    if is_due(db.statuses().get(name), every, utcnow(), floor):
        run_source(db, config, name, fetcher)


def start(db, config: dict, extra_jobs: dict | None = None) -> BackgroundScheduler:
    scheduler = BackgroundScheduler(timezone="UTC")
    options = {"max_instances": 1, "coalesce": True, "misfire_grace_time": 300}
    for name in intervals(config):
        scheduler.add_job(tick, "interval", seconds=30, args=[db, config, name], id=name,
                          next_run_time=utcnow(), **options)
    for name, (job, every) in (extra_jobs or {}).items():
        scheduler.add_job(job, "interval", seconds=every.total_seconds(), id=name,
                          next_run_time=utcnow() + timedelta(seconds=45), **options)
    scheduler.start()
    return scheduler
