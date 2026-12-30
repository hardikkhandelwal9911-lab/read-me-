"""Turns stored data into one 'metric card' with its source, times and STALE flag."""
from datetime import date, datetime

from app import analytics
from app.fetchers.yahoo import TICKERS
from app.timeutil import NEW_YORK, open_minutes_since, parse, stale_calendar, stale_daily, stale_fetch

FRED_DAILY = {"DFII10", "DGS10", "DGS2", "T10YIE", "BAMLH0A0HYM2"}


class Series:
    """One data series loaded from the database, with its freshness."""

    def __init__(self, db, config: dict, name: str, source: str, now: datetime):
        self.name, self.source, self.now = name, source, now
        rows = db.observations(name)
        self.rows = [(r["day"], r["value"], r["high"], r["low"]) for r in rows]
        self.points = [(r["day"], r["value"]) for r in rows]
        self.fetched_at = max((r["fetched_at"] for r in rows), default=None)
        self.quote = db.quote(name) if source == "yahoo" else None
        if self.quote and self.points:
            self.points[-1] = (self.points[-1][0], self.quote["price"])
        self.stale = self._staleness(config) if self.points else None

    @property
    def value(self) -> float | None:
        return self.points[-1][1] if self.points else None

    @property
    def fresh(self) -> bool:
        return bool(self.points) and self.stale is None

    @property
    def data_time(self) -> str | None:
        if self.quote:
            return self.quote["data_time"]
        return self.points[-1][0].isoformat() if self.points else None

    def completed(self) -> list:
        """Daily rows whose trading day has finished (today's live bar is left out)."""
        local = self.now.astimezone(NEW_YORK)
        return [r for r in self.rows if r[0] < local.date() or (r[0] == local.date() and local.hour >= 17)]

    def _staleness(self, config: dict) -> str | None:
        limits, holidays = config["staleness"], config["holidays"]
        stale = stale_fetch(self.fetched_at, self.now, limits["fetch_hours"][self.source])
        if stale:
            return stale
        last: date = self.points[-1][0]
        if self.source == "yahoo":
            if not self.quote:
                return "no quote time"
            limit = limits["quote_minutes"].get(self.name, limits["quote_default_minutes"])
            quiet = open_minutes_since(TICKERS.get(self.name, "fx"), parse(self.quote["data_time"]), self.now,
                                       set(holidays["us"]))
            return f"no new price for {quiet} minutes of open market" if quiet > limit else None
        if self.name in FRED_DAILY:
            return stale_daily(last, self.now, limits["business_days"]["fred_daily"], set(holidays["us"]))
        if self.source in ("bundesbank", "mof", "boe"):
            calendar = {"bundesbank": "de", "mof": "jp", "boe": "uk"}[self.source]
            return stale_daily(last, self.now, limits["business_days"][self.source], set(holidays[calendar]))
        key = "cot" if self.source == "cftc" else self.name
        return stale_calendar(last, self.now, limits["calendar_days"][key])


def sign(number: float | None) -> int:
    return 0 if number is None or abs(number) < 1e-9 else 1 if number > 0 else -1


def format_change(amount: float | None, mode: str, decimals: int = 2) -> str:
    if amount is None:
        return "unavailable"
    if mode == "bp":
        return f"{amount:+.0f} bp"
    if mode == "pct":
        return f"{amount:+.2f}%"
    return f"{amount:+,.{decimals}f}"


def card(identifier: str, label: str, tip: str, series: Series | None = None, *, unit: str = "",
         decimals: int = 2, mode: str = "pct", effect: int = 0, horizons: tuple = (1, 5, 20),
         source_name: str = "", note: str = "") -> dict:
    """effect is +1 if a RISE usually helps gold, -1 if a rise usually hurts, 0 if unclear."""
    out = {"id": identifier, "label": label, "tip": tip, "note": note, "source": source_name,
           "available": False, "value": "unavailable", "data_time": None, "fetched_at": None,
           "stale": None, "changes": [], "spark": []}
    if series is None or not series.points:
        return out
    out.update(available=True, value=f"{series.value:,.{decimals}f}{unit}", raw=series.value,
               data_time=series.data_time, fetched_at=series.fetched_at, stale=series.stale)
    for sessions in horizons:
        amount = analytics.change(series.points, sessions, mode)
        direction = sign(None if amount is None else round(amount, 0 if mode == "bp" else 2))
        out["changes"].append({"label": f"{sessions}d", "text": format_change(amount, mode, decimals),
                               "direction": direction, "effect": direction * effect})
    out["spark"] = [value for _, value in series.points[-30:]]
    return out
