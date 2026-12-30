"""US data from FRED (Federal Reserve Bank of St. Louis). Needs a free key."""
import time
from datetime import date, timedelta

from app.config import fred_key
from app.fetchers.base import FetchError, collect, http_get

URL = "https://api.stlouisfed.org/fred/series/observations"
DAILY = ["DFII10", "DGS10", "DGS2", "T10YIE", "DFEDTARU", "DFEDTARL", "BAMLH0A0HYM2"]
SLOW = ["ICSA", "CPIAUCSL", "PCEPILFE", "PAYEMS", "UNRATE", "PPIFIS"]
SERIES = DAILY + SLOW


def parse_observations(payload: dict) -> list[tuple]:
    """FRED writes '.' for a missing value. Those rows are skipped, never filled."""
    return [(date.fromisoformat(o["date"]), float(o["value"]))
            for o in payload["observations"] if o["value"] not in (".", "")]


def fetch(db, config: dict) -> None:
    key = fred_key()
    if not key:
        raise FetchError("No FRED key yet. Paste it into the .env file and restart.")
    start = (date.today() - timedelta(days=900)).isoformat()

    def one(series: str):
        def run():
            response = http_get(URL, params={"series_id": series, "api_key": key, "file_type": "json",
                                             "observation_start": start})
            rows = parse_observations(response.json())
            if not rows:
                raise FetchError("no values returned")
            db.save_observations(series, rows, "FRED")
            time.sleep(0.6)  # FRED allows 120 requests a minute
        return run

    collect({series: one(series) for series in SERIES})
