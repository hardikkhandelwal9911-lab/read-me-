"""Japan 10-year government bond yield from the Ministry of Finance CSV files."""
import csv
import io
from datetime import date, datetime

from app.fetchers.base import FetchError, http_get

BASE = "https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/"
# The first file holds past months, the second the current month.
FILES = [BASE + "historical/jgbcme_all.csv", BASE + "jgbcme.csv"]


def parse(text: str, since: date = date.min) -> list[tuple]:
    column, rows = None, []
    for line in csv.reader(io.StringIO(text)):
        if line and line[0] == "Date" and "10Y" in line:
            column = line.index("10Y")
        elif column is not None and len(line) > column and line[0][:1].isdigit():
            try:
                day, value = datetime.strptime(line[0], "%Y/%m/%d").date(), float(line[column])
            except ValueError:
                continue
            if day >= since:
                rows.append((day, value))
    if column is None:
        raise FetchError("the CSV layout changed: no '10Y' column")
    return rows


def fetch(db, config: dict) -> None:
    since = date.fromordinal(date.today().toordinal() - 500)
    rows = []
    for url in FILES:
        rows += parse(http_get(url).content.decode("latin-1"), since)
    if not rows:
        raise FetchError("no values returned")
    db.save_observations("JP10Y", rows, "Japan MOF")
