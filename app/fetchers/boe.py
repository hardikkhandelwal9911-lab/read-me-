"""UK 2-year government yield from the Bank of England yield curve spreadsheets."""
import io
import zipfile
from datetime import date, timedelta

import openpyxl

from app.fetchers.base import FetchError, http_get

BASE = "https://www.bankofengland.co.uk/-/media/boe/files/statistics/yield-curves/"
CURRENT = BASE + "latest-yield-curve-data.zip"   # this month only, small
ARCHIVE = BASE + "glcnominalddata.zip"           # all past months, about 40 MB
CURRENT_FILE = "GLC Nominal daily data current month"
ARCHIVE_FILE = "to present"


def parse_workbook(content: bytes, since: date = date.min) -> list[tuple]:
    book = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    sheet = next((book[n] for n in book.sheetnames if n.endswith("spot curve") and "short" not in n), None)
    if sheet is None:
        raise FetchError("the spreadsheet layout changed: no spot curve sheet")
    column, rows = None, []
    for row in sheet.iter_rows(values_only=True):
        if not row:
            continue
        if column is None:
            if str(row[0]).strip().lower().startswith("years"):
                column = next((i for i, v in enumerate(row) if i and isinstance(v, (int, float)) and v == 2), None)
        elif hasattr(row[0], "date") and len(row) > column and isinstance(row[column], (int, float)):
            if row[0].date() >= since:
                rows.append((row[0].date(), round(float(row[column]), 4)))
    if column is None:
        raise FetchError("the spreadsheet layout changed: no 2-year column")
    return rows


def parse_zip(content: bytes, name_part: str, since: date = date.min) -> list[tuple]:
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        name = next((n for n in archive.namelist() if name_part in n and "Nominal" in n), None)
        if name is None:
            raise FetchError("the download no longer contains the nominal curve file")
        return parse_workbook(archive.read(name), since)


def fetch(db, config: dict) -> None:
    since = date.today() - timedelta(days=400)
    stored = [r["day"] for r in db.observations("UK2Y")]
    previous_month = date.today().replace(day=1) - timedelta(days=12)
    # The big history file is only needed on first run, or after a long break.
    if not stored or len(stored) < 100 or max(stored) < previous_month.replace(day=1):
        history = parse_zip(http_get(ARCHIVE, timeout=180).content, ARCHIVE_FILE, since)
        db.save_observations("UK2Y", history, "Bank of England")
    rows = parse_zip(http_get(CURRENT, timeout=90).content, CURRENT_FILE, since)
    if not rows:
        raise FetchError("no values returned")
    db.save_observations("UK2Y", rows, "Bank of England")
