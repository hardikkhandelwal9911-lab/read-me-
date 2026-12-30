"""German 2- and 10-year yields from the Bundesbank (its fitted Svensson curve)."""
import xml.etree.ElementTree as ET
from datetime import date, timedelta

from app.fetchers.base import FetchError, collect, http_get

URL = "https://api.statistiken.bundesbank.de/rest/data/BBSIS/D.I.ZST.ZI.EUR.S1311.B.A604.{maturity}.R.A.A._Z._Z.A"
SERIES = {"DE2Y": "R02XX", "DE10Y": "R10XX"}
NS = "{http://www.sdmx.org/resources/sdmxml/schemas/v2_1/data/generic}"


def parse(xml: str | bytes) -> list[tuple]:
    """Days with no value (weekends, holidays) are skipped."""
    rows = []
    for obs in ET.fromstring(xml).iter(f"{NS}Obs"):
        day, value = obs.find(f"{NS}ObsDimension"), obs.find(f"{NS}ObsValue")
        if day is not None and value is not None:
            rows.append((date.fromisoformat(day.get("value")), float(value.get("value"))))
    return sorted(rows)


def fetch(db, config: dict) -> None:
    start = (date.today() - timedelta(days=400)).isoformat()

    def one(name: str, maturity: str):
        def run():
            rows = parse(http_get(URL.format(maturity=maturity), params={"startPeriod": start}).content)
            if not rows:
                raise FetchError("no values returned")
            db.save_observations(name, rows, "Bundesbank")
        return run

    collect({name: one(name, maturity) for name, maturity in SERIES.items()})
