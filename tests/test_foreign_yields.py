"""Parsers for the three foreign sources (small copies of their real layouts) and spread maths."""
import io
import zipfile
from datetime import date, datetime

import openpyxl
import pytest

from app import analytics
from app.fetchers import boe, bundesbank, mof
from app.fetchers.base import FetchError

XML = b"""<m:GenericData xmlns:m="http://www.sdmx.org/resources/sdmxml/schemas/v2_1/message"
 xmlns:generic="http://www.sdmx.org/resources/sdmxml/schemas/v2_1/data/generic"><m:DataSet><generic:Series>
 <generic:Obs><generic:ObsDimension value="2026-12-27"/></generic:Obs>
 <generic:Obs><generic:ObsDimension value="2026-12-28"/><generic:ObsValue value="3.07"/></generic:Obs>
 </generic:Series></m:DataSet></m:GenericData>"""


def test_bundesbank_skips_days_without_a_value():
    assert bundesbank.parse(XML) == [(date(2026, 12, 28), 3.07)]


def test_japan_csv_reads_the_ten_year_column():
    text = "Interest Rate,,(Unit : %)\nDate,1Y,10Y,20Y\n2026/12/24,1.7,2.774,3.6\n2026/12/25,1.7,-,3.6\n,,,\nnote,,,\n"
    assert mof.parse(text) == [(date(2026, 12, 24), 2.774)]
    with pytest.raises(FetchError):
        mof.parse("Date,1Y\n2026/12/24,1.7\n")


def test_bank_of_england_reads_the_two_year_column():
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = "4. spot curve"
    sheet.append(["UK nominal spot curve"])
    sheet.append(["years:", 0.5, 1, 1.5, 2, 2.5])
    sheet.append([datetime(2026, 12, 16), 1, 2, 3, 4.436286, 5])
    sheet.append([datetime(2026, 12, 17), 1, 2, 3, None, 5])
    workbook, archive = io.BytesIO(), io.BytesIO()
    book.save(workbook)
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("GLC Nominal daily data current month.xlsx", workbook.getvalue())
    assert boe.parse_zip(archive.getvalue(), boe.CURRENT_FILE) == [(date(2026, 12, 16), 4.4363)]


def test_spread_only_uses_dates_both_sides_have():
    us = [(date(2026, 12, 24), 4.85), (date(2026, 12, 28), 4.86), (date(2026, 12, 29), 4.90)]
    germany = [(date(2026, 12, 28), 3.07), (date(2026, 12, 30), 3.10)]
    assert analytics.spread(us, germany) == [(date(2026, 12, 28), 1.79)]
    assert analytics.spread(us, []) == []


def test_twenty_day_change_survives_a_holiday_season():
    days = [date.fromordinal(o) for o in range(date(2026, 11, 20).toordinal(), date(2026, 12, 29).toordinal())]
    holidays = {date(2026, 11, 26), date(2026, 12, 24), date(2026, 12, 25), date(2026, 12, 28)}
    points = [(d, 1.0) for d in days if d.weekday() < 5 and d not in holidays]
    assert analytics.change(points, 20, "bp") == 0
