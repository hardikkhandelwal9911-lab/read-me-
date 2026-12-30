"""Weekly futures positioning from the CFTC public reporting API (legacy, futures only)."""
from datetime import date

from app.fetchers.base import FetchError, collect, http_get

URL = "https://publicreporting.cftc.gov/resource/6dca-aqww.json"
MARKETS = {"088691": "Gold", "098662": "US dollar index", "099741": "Euro", "097741": "Japanese yen"}


def parse(rows: list[dict]) -> list[tuple]:
    """Net position = non-commercial (speculator) longs minus shorts."""
    out = [(date.fromisoformat(r["report_date_as_yyyy_mm_dd"][:10]),
            float(r["noncomm_positions_long_all"]) - float(r["noncomm_positions_short_all"])) for r in rows]
    return sorted(out)


def fetch(db, config: dict) -> None:
    def one(code: str):
        def run():
            response = http_get(URL, params={"cftc_contract_market_code": code, "$limit": 80,
                                             "$order": "report_date_as_yyyy_mm_dd DESC"})
            rows = parse(response.json())
            if not rows:
                raise FetchError("no rows returned")
            db.save_observations(f"COT:{code}", rows, "CFTC")
        return run

    collect({name: one(code) for code, name in MARKETS.items()})
