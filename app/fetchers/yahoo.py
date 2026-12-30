"""Market prices through the yfinance library. These are delayed, not live ticks."""
import math
import time
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import yfinance as yf

from app.fetchers.base import FetchError, collect

# ticker -> which market hours apply
TICKERS = {
    "GC=F": "globex", "DX-Y.NYB": "globex", "CL=F": "globex", "HG=F": "globex", "SI=F": "globex",
    "EURUSD=X": "fx", "JPY=X": "fx", "GBPUSD=X": "fx", "CNH=X": "fx", "INR=X": "fx",
    "^VIX": "us_cash", "^MOVE": "us_cash", "^GVZ": "us_cash", "^GSPC": "us_cash", "GLD": "us_cash",
}

# Yahoo gives little or no history for these, so the app records one price a day itself.
OWN_RECORD = {"CNH=X"}
LONDON = ZoneInfo("Europe/London")


def clean_rows(frame) -> list[tuple]:
    """Turn a yfinance table into (date, close, high, low), skipping empty days."""
    rows = []
    for stamp, row in frame.iterrows():
        close, high, low = float(row["Close"]), float(row["High"]), float(row["Low"])
        if math.isnan(close) or close <= 0:
            continue
        rows.append((stamp.date(), close, None if math.isnan(high) else high, None if math.isnan(low) else low))
    return rows


def fetch_one(db, symbol: str) -> None:
    # A long first load, then small top-ups.
    period = "1y" if db.count_observations(symbol) < 100 else "1mo"
    ticker = yf.Ticker(symbol)
    frame = ticker.history(period=period, interval="1d", auto_adjust=False, timeout=20)
    rows = clean_rows(frame) if not frame.empty else []
    if not rows and symbol not in OWN_RECORD:
        raise FetchError("no price history returned")
    meta = ticker.history_metadata or {}
    price, stamp = meta.get("regularMarketPrice"), meta.get("regularMarketTime")
    if price is None or stamp is None:
        raise FetchError("no quote time returned")
    when = stamp if isinstance(stamp, datetime) else datetime.fromtimestamp(int(stamp), UTC)
    if not rows:  # build our own daily record from the live price
        rows = [(when.astimezone(LONDON).date(), float(price), None, None)]
    db.save_observations(symbol, rows, "Yahoo")
    db.save_quote(symbol, float(price), when, "Yahoo")


def fetch(db, config: dict) -> None:
    def one(symbol: str):
        def run():
            fetch_one(db, symbol)
            time.sleep(0.3)
        return run

    collect({symbol: one(symbol) for symbol in TICKERS})
