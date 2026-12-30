"""SQLite storage. One short-lived connection per operation keeps threads safe."""
import json
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path

from app.timeutil import iso, utcnow

SCHEMA = """
CREATE TABLE IF NOT EXISTS observations(
  series TEXT, day TEXT, value REAL, high REAL, low REAL, source TEXT, fetched_at TEXT,
  PRIMARY KEY(series, day));
CREATE TABLE IF NOT EXISTS quotes(
  series TEXT PRIMARY KEY, price REAL, data_time TEXT, fetched_at TEXT, source TEXT);
CREATE TABLE IF NOT EXISTS source_status(
  source TEXT PRIMARY KEY, last_attempt TEXT, last_success TEXT, last_error TEXT, failures INTEGER);
CREATE TABLE IF NOT EXISTS manual_entries(
  id INTEGER PRIMARY KEY, key TEXT, value TEXT, as_of TEXT, entered_at TEXT);
CREATE TABLE IF NOT EXISTS calendar_events(
  time_utc TEXT, country TEXT, title TEXT, impact TEXT, forecast TEXT, previous TEXT, actual TEXT,
  fetched_at TEXT, PRIMARY KEY(time_utc, country, title));
CREATE TABLE IF NOT EXISTS headlines(
  link TEXT PRIMARY KEY, title TEXT, title_key TEXT, source TEXT, published TEXT, tags TEXT, fetched_at TEXT);
CREATE TABLE IF NOT EXISTS score_history(
  day TEXT PRIMARY KEY, total INTEGER, bias TEXT, incomplete INTEGER, gold REAL, factors TEXT, saved_at TEXT);
"""


class Database:
    def __init__(self, path: Path | str):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript(SCHEMA)

    @contextmanager
    def connect(self):
        conn = sqlite3.connect(self.path, timeout=30)
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    # ---- daily series -------------------------------------------------
    def save_observations(self, series: str, rows: list[tuple], source: str) -> None:
        """rows are (date, value) or (date, value, high, low)."""
        stamp = iso(utcnow())
        data = [(series, r[0].isoformat(), r[1], r[2] if len(r) > 2 else None,
                 r[3] if len(r) > 3 else None, source, stamp) for r in rows]
        with self.connect() as conn:
            conn.executemany("INSERT OR REPLACE INTO observations VALUES(?,?,?,?,?,?,?)", data)

    def observations(self, series: str, limit: int = 600) -> list[dict]:
        with self.connect() as conn:
            found = conn.execute("SELECT * FROM observations WHERE series=? ORDER BY day DESC LIMIT ?",
                                 (series, limit)).fetchall()
        return [{**dict(r), "day": date.fromisoformat(r["day"])} for r in reversed(found)]

    def count_observations(self, series: str) -> int:
        with self.connect() as conn:
            return conn.execute("SELECT COUNT(*) FROM observations WHERE series=?", (series,)).fetchone()[0]

    # ---- live quotes --------------------------------------------------
    def save_quote(self, series: str, price: float, data_time: datetime, source: str) -> None:
        with self.connect() as conn:
            # Yahoo sometimes answers with an older copy; never let it replace a newer price.
            conn.execute(
                "INSERT INTO quotes VALUES(?,?,?,?,?) ON CONFLICT(series) DO UPDATE SET "
                "price=CASE WHEN excluded.data_time>=data_time THEN excluded.price ELSE price END, "
                "data_time=MAX(data_time, excluded.data_time), fetched_at=excluded.fetched_at, source=excluded.source",
                (series, price, iso(data_time), iso(utcnow()), source))

    def quote(self, series: str) -> dict | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM quotes WHERE series=?", (series,)).fetchone()
        return dict(row) if row else None

    # ---- source health ------------------------------------------------
    def record_status(self, source: str, error: str | None) -> None:
        stamp = iso(utcnow())
        with self.connect() as conn:
            old = conn.execute("SELECT * FROM source_status WHERE source=?", (source,)).fetchone()
            success = stamp if error is None else (old["last_success"] if old else None)
            failures = 0 if error is None else (old["failures"] if old else 0) + 1
            conn.execute("INSERT OR REPLACE INTO source_status VALUES(?,?,?,?,?)",
                         (source, stamp, success, error, failures))

    def statuses(self) -> dict[str, dict]:
        with self.connect() as conn:
            return {r["source"]: dict(r) for r in conn.execute("SELECT * FROM source_status")}

    # ---- manual inputs ------------------------------------------------
    def add_manual(self, key: str, value: str, as_of: date) -> None:
        with self.connect() as conn:
            conn.execute("INSERT INTO manual_entries(key,value,as_of,entered_at) VALUES(?,?,?,?)",
                         (key, value, as_of.isoformat(), iso(utcnow())))

    def latest_manual(self) -> dict[str, dict]:
        with self.connect() as conn:
            found = conn.execute("SELECT * FROM manual_entries ORDER BY as_of, id").fetchall()
        return {r["key"]: dict(r) for r in found}

    # ---- calendar -----------------------------------------------------
    def replace_calendar(self, events: list[dict]) -> None:
        if not events:
            return
        stamp = iso(utcnow())
        times = [e["time_utc"] for e in events]
        with self.connect() as conn:
            # Drop everything in the feed's window first, so rescheduled events do not linger.
            conn.execute("DELETE FROM calendar_events WHERE time_utc BETWEEN ? AND ?", (min(times), max(times)))
            conn.executemany(
                "INSERT OR REPLACE INTO calendar_events VALUES(?,?,?,?,?,?,?,?)",
                [(e["time_utc"], e["country"], e["title"], e["impact"], e["forecast"], e["previous"],
                  e.get("actual"), stamp) for e in events])

    def calendar(self, since: datetime) -> list[dict]:
        with self.connect() as conn:
            found = conn.execute("SELECT * FROM calendar_events WHERE time_utc>=? ORDER BY time_utc",
                                 (iso(since),)).fetchall()
        return [dict(r) for r in found]

    # ---- headlines ----------------------------------------------------
    def add_headlines(self, items: list[dict]) -> None:
        stamp = iso(utcnow())
        with self.connect() as conn:
            for item in items:
                duplicate = conn.execute("SELECT 1 FROM headlines WHERE link=? OR title_key=?",
                                         (item["link"], item["title_key"])).fetchone()
                if not duplicate:
                    conn.execute("INSERT INTO headlines VALUES(?,?,?,?,?,?,?)",
                                 (item["link"], item["title"], item["title_key"], item["source"],
                                  item["published"], json.dumps(item["tags"]), stamp))

    def headlines(self, limit: int = 40) -> list[dict]:
        with self.connect() as conn:
            found = conn.execute("SELECT * FROM headlines ORDER BY published DESC LIMIT ?", (limit,)).fetchall()
        return [{**dict(r), "tags": json.loads(r["tags"])} for r in found]

    # ---- score history ------------------------------------------------
    def save_score(self, day: date, total: int, bias: str, incomplete: bool, gold: float | None,
                   factors: list[dict]) -> None:
        with self.connect() as conn:
            conn.execute("INSERT OR REPLACE INTO score_history VALUES(?,?,?,?,?,?,?)",
                         (day.isoformat(), total, bias, int(incomplete), gold, json.dumps(factors), iso(utcnow())))

    def score_history(self, limit: int = 400) -> list[dict]:
        with self.connect() as conn:
            found = conn.execute("SELECT * FROM score_history ORDER BY day DESC LIMIT ?", (limit,)).fetchall()
        return [{**dict(r), "factors": json.loads(r["factors"])} for r in reversed(found)]
