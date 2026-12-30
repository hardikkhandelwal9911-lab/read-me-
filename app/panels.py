"""Builds everything the screen shows from what is in the database."""
from datetime import datetime

from app import analysis_panels, analytics, manual
from app.metrics import Series, card, format_change, sign
from app.timeutil import iso, session

SOURCE_NAMES = {"yahoo": "Yahoo Finance (delayed)", "fred": "FRED"}

DRIVERS = [
    ("DFII10", "US 10-year real yield", "fred", -1,
     "Interest you earn on US bonds after inflation. Gold pays nothing, so a higher real yield usually hurts gold."),
    ("DGS2", "US 2-year yield", "fred", -1,
     "Moves with expectations for Fed interest rates. Rising usually hurts gold."),
    ("DX-Y.NYB", "US dollar index (DXY)", "yahoo", -1,
     "The dollar against six major currencies. Gold is priced in dollars, so a stronger dollar usually hurts it."),
    ("T10YIE", "10-year breakeven inflation", "fred", 1,
     "The inflation rate bond markets expect over 10 years. Rising expected inflation usually helps gold."),
]

# series, label, decimals, effect on gold of a rise, explanation
CROSS = [
    ("GC=F", "Gold futures (not spot)", 1, 1, "COMEX gold futures in US dollars per ounce. Spot gold trades a little differently."),
    ("SI=F", "Silver futures", 2, 0, "Often moves with gold but is also an industrial metal."),
    ("CL=F", "Oil (WTI futures)", 2, 0, "Higher oil can lift inflation, which cuts both ways for gold."),
    ("HG=F", "Copper futures", 3, 0, "A rough gauge of world industrial demand."),
    ("^GSPC", "S&P 500", 1, 0, "US share market. Shows the appetite for risk."),
    ("EURUSD=X", "EUR/USD", 4, 1, "Dollars per euro. A rise means a weaker dollar, usually good for gold."),
    ("JPY=X", "USD/JPY", 2, -1, "Yen per dollar. A rise means a stronger dollar, usually bad for gold."),
    ("GBPUSD=X", "GBP/USD", 4, 1, "Dollars per pound. A rise means a weaker dollar, usually good for gold."),
    ("CNH=X", "USD/CNH", 4, -1, "Offshore Chinese yuan per dollar. A weaker yuan can slow Chinese gold demand."),
    ("INR=X", "USD/INR", 2, 0, "Rupees per dollar. It does not move XAUUSD much, but it changes the rupee price of gold in India."),
]

STRESS = [
    ("^VIX", "VIX (share market fear)", "yahoo", "", "Expected swings in US shares. Fear can push money into gold, though a panic can also force selling."),
    ("^MOVE", "MOVE (bond market fear)", "yahoo", "", "Expected swings in US bond yields."),
    ("^GVZ", "GVZ (gold volatility)", "yahoo", "", "Expected swings in gold itself. High means bigger daily ranges."),
    ("BAMLH0A0HYM2", "High-yield credit spread", "fred", "%", "Extra interest risky companies pay. A rising spread signals stress."),
]

CNH_NOTE = "Yahoo gives no history for this pair; the app builds its own record (last price seen each day)."
MOVE_NOTE = "UNVERIFIED: Yahoo lists this ticker under another name. Cross-check before relying on it."


def load_all(db, config: dict, now: datetime) -> dict:
    """Load each series once per screen refresh."""
    cache: dict[str, Series] = {}

    def get(name: str, source: str) -> Series:
        if name not in cache:
            cache[name] = Series(db, config, name, source, now)
        return cache[name]

    return get


def typed_card(entries: dict, identifier: str, label: str, tip: str, keys: list) -> dict:
    """A card for figures you typed in. keys: (manual field, short name, suffix)."""
    parts, dates, saved, old = [], [], [], False
    for key, name, suffix in keys:
        entry = entries[key]
        if entry["value"] is not None:
            parts.append(f"{name} {entry['value']}{suffix}".strip())
            dates.append(entry["as_of"])
            saved.append(entry["entered_at"])
            old = old or entry["old"]
    return {"id": identifier, "label": label, "tip": tip, "note": "", "source": "Typed by you",
            "available": bool(parts), "value": " · ".join(parts) or "not entered",
            "data_time": min(dates, default=None), "fetched_at": max(saved, default=None),
            "stale": "typed more than 7 days ago" if old else None, "changes": [], "spark": [], "long": True}


def fed_range(get) -> dict:
    top, bottom = get("DFEDTARU", "fred"), get("DFEDTARL", "fred")
    item = card("fed-range", "Fed target range", "The interest rate range the US central bank has set.", top,
                horizons=(), source_name="FRED")
    if top.points and bottom.points:
        item["value"] = f"{bottom.value:.2f} – {top.value:.2f}%"
        item["stale"] = top.stale or bottom.stale
    else:
        item.update(available=False, value="unavailable")
    return item


def policy(get, entries: dict) -> list:
    return [fed_range(get), typed_card(
        entries, "expectations", "Rate expectations",
        "What markets expect from the Fed (FedWatch), the ECB and the Bank of Japan. Typed in by you each week.",
        [("fed_hike", "Fed hike", "%"), ("fed_hold", "hold", "%"), ("fed_cut", "cut", "%"),
         ("ecb_expectation", "ECB:", ""), ("boj_expectation", "BoJ:", "")])]


def drivers(get) -> list:
    out = []
    for name, label, source, effect, tip in DRIVERS:
        mode, unit = ("pct", "") if source == "yahoo" else ("bp", "%")
        out.append(card(name, label, tip, get(name, source), unit=unit, mode=mode, effect=effect,
                        source_name=SOURCE_NAMES[source]))
    return out


def cross_asset(get) -> list:
    out = []
    for name, label, decimals, effect, tip in CROSS:
        note = CNH_NOTE if name == "CNH=X" else ""
        out.append(card(name, label, tip, get(name, "yahoo"), decimals=decimals, effect=effect,
                        source_name=SOURCE_NAMES["yahoo"], note=note))
    return out


def stress(get) -> list:
    out = []
    for name, label, source, unit, tip in STRESS:
        series = get(name, source)
        item = card(name, label, tip + " Compared with its own 20-day average.", series, unit=unit,
                    horizons=(), source_name=SOURCE_NAMES[source], note=MOVE_NOTE if name == "^MOVE" else "")
        if series.points:
            history = [r[1] for r in series.completed() if r[0] < series.points[-1][0]]
            mean = analytics.average(history, 20)
            if mean is None:
                item["changes"] = [{"label": "vs 20d average", "text": "unavailable", "direction": 0, "effect": 0}]
            else:
                direction = sign(round(series.value - mean, 2))
                effect = direction if name in ("^VIX", "BAMLH0A0HYM2") else 0
                word = "above" if direction > 0 else "below" if direction < 0 else "at"
                item["changes"] = [{"label": "vs 20d average", "text": f"{word} {mean:,.2f}{unit}",
                                    "direction": direction, "effect": effect}]
        out.append(item)
    return out


def monthly_card(get, name: str, label: str, tip: str, kind: str) -> dict:
    """Lagging data: show the change, not just the index level."""
    series = get(name, "fred")
    item = card(name, label, tip, series, horizons=(), source_name="FRED")
    if not series.points:
        return item
    item["data_time"] = series.points[-1][0].strftime("%b %Y")
    last, previous, year_ago = series.value, analytics.month_back(series.points, 1), analytics.month_back(series.points, 12)

    def line(title, amount, text, rise_effect):
        direction = sign(None if amount is None else round(amount, 1))
        item["changes"].append({"label": title, "text": "unavailable" if amount is None else text,
                                "direction": direction, "effect": direction * rise_effect})

    if kind == "inflation":
        yoy = None if year_ago is None else (last / year_ago - 1) * 100
        mom = None if previous is None else (last / previous - 1) * 100
        item["value"] = "unavailable" if yoy is None else f"{yoy:.1f}% a year"
        line("month", mom, f"{mom:+.2f}%" if mom is not None else "", -1)
        item["note"] = "Calculated by this app from the FRED price index."
    elif kind == "payrolls":
        jobs = None if previous is None else last - previous
        item["value"] = "unavailable" if jobs is None else f"{jobs:+,.0f}k jobs"
        before, earlier = analytics.month_back(series.points, 2), None
        if jobs is not None and before is not None:
            earlier = jobs - (previous - before)
        line("vs prior month", earlier, format_change(earlier, "abs", 0) + "k", -1)
    else:  # unemployment
        item["value"] = f"{last:.1f}%"
        line("month", None if previous is None else last - previous, f"{last - (previous or last):+.1f} points", 1)
    return item


def weekly_claims(get) -> dict:
    series = get("ICSA", "fred")
    item = card("ICSA", "Weekly jobless claims", "New people claiming US unemployment pay. Rising claims mean a "
                "weaker job market, which can push the Fed to cut rates (helps gold).", series,
                horizons=(), source_name="FRED")
    if series.points:
        item["value"] = f"{series.value / 1000:,.0f}k"
        item["data_time"] = series.points[-1][0].isoformat()
        values = [v for _, v in series.points]
        if len(values) > 1:
            direction = sign(values[-1] - values[-2])
            item["changes"].append({"label": "week", "text": f"{(values[-1] - values[-2]) / 1000:+,.0f}k",
                                    "direction": direction, "effect": direction})
        mean = analytics.average(values, 4)
        if mean:
            item["note"] = f"4-week average: {mean / 1000:,.0f}k"
    return item


def early_signals(get, entries: dict) -> list:
    ppi = monthly_card(get, "PPIFIS", "Producer prices (PPI)", "Prices producers charge. Often leads consumer "
                       "inflation. Hotter than expected usually hurts gold.", "inflation")
    oil = card("oil-early", "Oil (WTI)", "A fast clue to where headline inflation is heading.",
               get("CL=F", "yahoo"), source_name=SOURCE_NAMES["yahoo"], horizons=(5, 20))
    copper = card("copper-early", "Copper", "A fast clue to industrial demand and growth.",
                  get("HG=F", "yahoo"), decimals=3, source_name=SOURCE_NAMES["yahoo"], horizons=(5, 20))
    pmi = typed_card(entries, "pmi", "PMI survey", "Business survey. Above 50 means growth (new orders) or rising "
                     "costs (prices paid). It tends to turn before official data.",
                     [("pmi_new_orders", "New orders", ""), ("pmi_prices_paid", "Prices paid", "")])
    return [weekly_claims(get), ppi, pmi, oil, copper]


def lagging(get) -> list:
    return [
        monthly_card(get, "CPIAUCSL", "CPI inflation", "Consumer price inflation over a year. High inflation can keep the Fed strict.", "inflation"),
        monthly_card(get, "PCEPILFE", "Core PCE inflation", "The Fed's preferred inflation measure, without food and energy.", "inflation"),
        monthly_card(get, "PAYEMS", "US payrolls", "Jobs added in the month. Strong hiring usually hurts gold.", "payrolls"),
        monthly_card(get, "UNRATE", "US unemployment", "Share of workers without a job. Rising usually helps gold.", "unemployment"),
    ]


def health(db) -> list:
    return [{"source": name, "ok": not s["last_error"], "last_success": s["last_success"],
             "last_attempt": s["last_attempt"], "error": s["last_error"]}
            for name, s in sorted(db.statuses().items())]


def flows(get) -> list:
    gld = card("GLD", "GLD fund price", "Price of the largest gold fund. A weak 20 days suggests money is leaving gold.",
               get("GLD", "yahoo"), effect=1, horizons=(5, 20), source_name=SOURCE_NAMES["yahoo"])
    return [gld]


def build(db, config: dict, now: datetime) -> dict:
    get = load_all(db, config, now)
    verdict = analysis_panels.verdict_panel(get, db, config, now)
    typed = manual.panel(db, config, now)
    entries = {field["key"]: field for field in typed}
    return {
        "generated_at": iso(now),
        "status": {"session": session(now), "health": health(db),
                   "next_event": analysis_panels.next_event(db, now),
                   "calendar_note": analysis_panels.calendar_problem(db, config, now)},
        "verdict": verdict,
        "changed": analysis_panels.what_changed(get, db, verdict, now),
        "spreads": analysis_panels.spreads(get),
        "positioning": analysis_panels.positioning(get, config),
        "flows": flows(get),
        "calendar": analysis_panels.calendar_events(db, config, now),
        "headlines": {"items": db.headlines(40),
                      "fetched_at": (db.statuses().get("headlines") or {}).get("last_success")},
        "manual": typed,
        "history": [{k: row[k] for k in ("day", "total", "bias", "incomplete", "gold")} for row in db.score_history()],
        "correlations": analysis_panels.correlations(get, config),
        "regime": analysis_panels.regime(get, config, verdict),
        "drivers": drivers(get) + policy(get, entries),
        "cross": cross_asset(get),
        "stress": stress(get),
        "early": early_signals(get, entries),
        "lagging": lagging(get),
    }


def save_snapshot(db, config: dict, now: datetime) -> None:
    get = load_all(db, config, now)
    verdict = analysis_panels.verdict_panel(get, db, config, now)
    analysis_panels.snapshot(get, db, config, verdict, now)
