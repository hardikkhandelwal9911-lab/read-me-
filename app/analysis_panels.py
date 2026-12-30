"""Verdict, 'what changed', correlations and trend/range panels."""
from datetime import datetime, timedelta

from app import analytics, scoring
from app.metrics import Series, sign
from app.timeutil import IST, parse


def next_event(db, now: datetime, countries=None) -> dict | None:
    for event in db.calendar(now):
        if event["impact"] == "High" and (countries is None or event["country"] in countries):
            return {"time": event["time_utc"], "title": event["title"], "country": event["country"]}
    return None


def calendar_problem(db, config: dict, now: datetime) -> str | None:
    status = db.statuses().get("calendar")
    if not status or not status["last_success"]:
        return "calendar unavailable"
    hours = (now - parse(status["last_success"])).total_seconds() / 3600
    return "calendar is stale" if hours > config["staleness"]["fetch_hours"]["calendar"] else None


def origin(source: str, series: Series) -> dict:
    return {"source": source, "data_time": series.data_time, "fetched_at": series.fetched_at}


def build_factors(get, db, config: dict, now: datetime) -> list[dict]:
    rules = config["scoring"]
    factors = []

    def add(name, score, reason, up, down, origins):
        factors.append({"name": name, "score": score, "reason": reason, "up": up, "down": down, "origins": origins})

    for name, series_id, threshold in (("Real yield", "DFII10", rules["real_yield_bp"]),
                                       ("US 2-year yield", "DGS2", rules["us2y_bp"])):
        series: Series = get(series_id, "fred")
        move = analytics.change(series.points, 5, "bp") if series.fresh else None
        reason = (f"No fresh data ({series.stale or 'unavailable'})." if move is None
                  else f"{move:+.0f} bp over 5 days to {series.value:.2f}% (limit ±{threshold} bp).")
        add(name, scoring.score_yield(move, threshold), reason,
            f"a 5-day fall of more than {threshold} bp", f"a 5-day rise of more than {threshold} bp",
            [origin("FRED", series)])

    dxy = get("DX-Y.NYB", "yahoo")
    move = analytics.change(dxy.points, 5) if dxy.fresh else None
    limit = rules["dxy_pct"]
    add("Dollar index", scoring.score_dxy(move, limit),
        f"No fresh data ({dxy.stale or 'unavailable'})." if move is None
        else f"{move:+.2f}% over 5 days to {dxy.value:.2f} (limit ±{limit}%).",
        f"DXY down more than {limit}% over 5 days", f"DXY up more than {limit}% over 5 days", [origin("Yahoo", dxy)])

    today = now.astimezone(IST).date()
    entry = db.latest_manual().get("data_surprise")
    entered = datetime.fromisoformat(entry["as_of"]).date() if entry else None
    value = entry["value"] if entry else None
    score = scoring.score_surprise(value, entered, today, rules["surprise_expires_days"])
    if entry is None:
        reason = "Not entered yet. Use the manual inputs box."
    elif score is None:
        reason = f"'{value}' dated {entered:%d %b} is older than {rules['surprise_expires_days']} days. Enter a new one."
    else:
        reason = f"You marked the latest data '{value}' on {entered:%d %b}."
    add("Data surprise", score, reason, "a Soft (weaker than expected) data release", "a Hot data release",
        [{"source": "Typed by you", "data_time": entry["as_of"], "fetched_at": entry["entered_at"]}] if entry else [])

    cot, gld = get("COT:088691", "cftc"), get("GLD", "yahoo")
    rank = analytics.percentile([v for _, v in cot.points]) if cot.fresh else None
    gld_move = analytics.change(gld.points, 20) if gld.fresh else None
    crowded, light, weak = rules["cot_crowded_percentile"], rules["cot_light_percentile"], rules["gld_weak_pct"]
    if rank is None or gld_move is None:
        missing = []
        if rank is None:
            missing.append(f"CFTC positioning ({cot.stale or 'unavailable'})")
        if gld_move is None:
            missing.append(f"GLD price ({gld.stale or 'unavailable'})")
        reason = "No fresh data: " + " and ".join(missing) + "."
    else:
        reason = f"Positioning percentile {rank:.0f}; GLD {gld_move:+.1f}% over 20 days."
    add("Flows and positioning", scoring.score_flows(rank, gld_move, rules), reason,
        f"percentile under {light} with GLD up over 20 days", f"percentile over {crowded}, or GLD below {weak}% over 20 days",
        [origin("CFTC", cot), origin("Yahoo", gld)])
    return factors


def verdict_panel(get, db, config: dict, now: datetime) -> dict:
    factors = build_factors(get, db, config, now)
    event = next_event(db, now, countries={"USD"})
    minutes = (parse(event["time"]) - now).total_seconds() / 60 if event else None
    result = scoring.verdict(factors, config["scoring"], minutes)
    result["factors"] = factors
    result["event"] = event
    result["calendar_problem"] = calendar_problem(db, config, now)
    return result


# series, source, name, unit of change, decimals, effect on gold of a rise
WATCH = [
    ("DFII10", "fred", "US 10-year real yield", "bp", 2, -1),
    ("DGS2", "fred", "US 2-year yield", "bp", 2, -1),
    ("DGS10", "fred", "US 10-year yield", "bp", 2, -1),
    ("T10YIE", "fred", "Breakeven inflation", "bp", 2, 1),
    ("DX-Y.NYB", "yahoo", "Dollar index", "pct", 2, -1),
    ("GC=F", "yahoo", "Gold futures", "pct", 1, 0),
    ("SI=F", "yahoo", "Silver", "pct", 2, 0),
    ("CL=F", "yahoo", "Oil", "pct", 2, 0),
    ("HG=F", "yahoo", "Copper", "pct", 3, 0),
    ("^GSPC", "yahoo", "S&P 500", "pct", 1, 0),
    ("EURUSD=X", "yahoo", "EUR/USD", "pct", 4, 1),
    ("JPY=X", "yahoo", "USD/JPY", "pct", 2, -1),
    ("^VIX", "yahoo", "VIX", "pct", 2, 1),
    ("BAMLH0A0HYM2", "fred", "Credit spread", "bp", 2, 1),
]


def typical_move(points: list, mode: str) -> float | None:
    """Average size of a one-day move over the last 60 days."""
    moves = [analytics.change(points[:i], 1, mode) for i in range(max(2, len(points) - 60), len(points))]
    moves = [abs(m) for m in moves if m is not None]
    return sum(moves) / len(moves) if len(moves) >= 20 else None


def what_changed(get, db, verdict: dict, now: datetime) -> dict:
    found = []
    for series_id, source, name, mode, decimals, effect in WATCH:
        series = get(series_id, source)
        if not series.fresh:
            continue
        move, usual = analytics.change(series.points, 1, mode), typical_move(series.points, mode)
        if move is None or not usual:
            continue
        size = abs(move) / usual
        if size < 1 or sign(round(move, 2)) == 0:
            continue
        amount = f"{abs(move):.0f} basis points" if mode == "bp" else f"{abs(move):.2f}%"
        unit = "%" if mode == "bp" else ""
        impact = sign(move) * effect
        text = (f"{name} {'rose' if move > 0 else 'fell'} {amount} to {series.value:,.{decimals}f}{unit} "
                f"(data {series.points[-1][0]:%d %b}).")
        if effect:
            text += " Usually good for gold." if impact > 0 else " Usually bad for gold."
        if size >= 2:
            text += " This is an unusually large move."
        found.append((size, {"text": text, "effect": impact, "origins": [origin("FRED" if source == "fred" else "Yahoo", series)]}))
    lines = [item for _, item in sorted(found, key=lambda pair: -pair[0])[:6]]

    today = now.astimezone(IST).date()
    earlier = [row for row in db.score_history() if row["day"] < today.isoformat()]
    if earlier:
        last = earlier[-1]
        before = {f["name"]: f["score"] for f in last["factors"]}
        day = datetime.fromisoformat(last["day"])
        for factor in verdict["factors"]:
            old, new = before.get(factor["name"]), factor["score"]
            if old is not None and new is not None and old != new:
                lines.insert(0, {"text": f"Score driver '{factor['name']}' moved from {old:+d} to {new:+d} since {day:%d %b}.",
                                 "effect": sign(new - old)})
    return {"lines": lines, "note": None if lines else "No unusually large moves in the fresh data."}


def correlations(get, config: dict) -> list:
    gold = get("GC=F", "yahoo")
    gold_points = [(r[0], r[1]) for r in gold.completed()]
    out = []
    for series_id, source, label, mode, tip in (
            ("DX-Y.NYB", "yahoo", "Gold vs dollar index", "pct", "daily dollar index returns"),
            ("DFII10", "fred", "Gold vs real yield", "abs", "daily changes in the 10-year real yield")):
        other = get(series_id, source)
        other_points = [(r[0], r[1]) for r in other.completed()] if source == "yahoo" else other.points
        windows = config["correlation"]["windows"]
        values = [analytics.correlation(gold_points, other_points, w, mode) for w in windows]
        out.append({
            "label": label,
            "tip": f"How closely daily gold returns have moved with {tip}. -1 means always opposite, +1 always "
                   "together, 0 no link. Gold normally has a negative number here.",
            "values": [{"window": w, "value": None if v is None else round(v, 2)} for w, v in zip(windows, values)],
            "flip": analytics.sign_flip(values[0], values[-1], config["correlation"]["flip_min"]),
            "stale": gold.stale or other.stale,
            "origins": [origin("Yahoo gold", gold), origin("Yahoo" if source == "yahoo" else "FRED", other)],
        })
    return out


def regime(get, config: dict, verdict: dict) -> dict:
    rules = config["regime"]
    gold = get("GC=F", "yahoo")
    rows = gold.completed()
    strength = analytics.adx(rows, rules["adx_days"])
    state = analytics.regime(strength, rules["trending_above"], rules["ranging_below"])
    breakout = analytics.range_break(rows, rules["range_days"])
    warnings = []
    if state == "Trending":
        warnings.append("Gold is trending. Be careful about trading against the move (fading).")
    if abs(verdict["total"]) >= config["scoring"]["buy_total"]:
        warnings.append(f"The macro score is {verdict['total']:+d}. Be careful about trading against it.")
    if breakout:
        breakout["day"] = breakout["day"].isoformat()
    return {"state": state, "adx": None if strength is None else round(strength, 1), "range_days": rules["range_days"],
            "break": breakout, "warnings": warnings, "stale": gold.stale,
            "data_time": rows[-1][0].isoformat() if rows else None, "fetched_at": gold.fetched_at}


def snapshot(get, db, config: dict, verdict: dict, now: datetime) -> None:
    """Save today's score (one row per Indian calendar day; the latest wins)."""
    gold = get("GC=F", "yahoo")
    today = now.astimezone(IST).date()
    weekend = (now - timedelta(hours=5)).weekday() >= 5
    if weekend or not gold.fresh or len(verdict["missing"]) >= 5:
        return
    db.save_score(today, verdict["total"], verdict["bias"], verdict["incomplete"], gold.value,
                  [{"name": f["name"], "score": f["score"]} for f in verdict["factors"]])


# label, US series, foreign series, foreign source, explanation
SPREADS = [
    ("US - Germany 2-year", "DGS2", "DE2Y", "bundesbank", "Short rates: what the Fed is expected to do against the ECB."),
    ("US - Germany 10-year", "DGS10", "DE10Y", "bundesbank", "Long rates: US against German government bonds."),
    ("US - Japan 10-year", "DGS10", "JP10Y", "mof", "A wide gap tends to weaken the yen against the dollar."),
    ("US - UK 2-year", "DGS2", "UK2Y", "boe", "Short rates: Fed expectations against the Bank of England."),
]
FOREIGN_NAMES = {"bundesbank": "Bundesbank (fitted curve)", "mof": "Japan MOF", "boe": "Bank of England (fitted curve)"}


def spreads(get) -> list:
    out = []
    for label, us_id, other_id, source, tip in SPREADS:
        us, other = get(us_id, "fred"), get(other_id, source)
        points = analytics.spread(us.points, other.points)
        item = {"label": label, "source": f"FRED minus {FOREIGN_NAMES[source]}",
                "tip": tip + " Widening in the US favour usually supports the dollar, which tends to weigh on gold. "
                             "The two countries measure yields slightly differently, so watch the change more than the level.",
                "available": bool(points), "value": "unavailable", "us": us.value, "foreign": other.value,
                "us_date": us.data_time, "foreign_date": other.data_time, "data_time": None,
                "fetched_at": min(filter(None, [us.fetched_at, other.fetched_at]), default=None),
                "stale": us.stale or other.stale, "changes": [], "meaning": "unavailable", "effect": 0, "spark": []}
        if points:
            item["value"] = f"{points[-1][1]:+.2f} points"
            item["data_time"] = points[-1][0].isoformat()
            item["spark"] = [v for _, v in points[-30:]]
            for sessions in (1, 5, 20):
                move = analytics.change(points, sessions, "bp")
                direction = sign(None if move is None else round(move))
                item["changes"].append({"label": f"{sessions}d", "direction": direction, "effect": -direction,
                                        "text": "unavailable" if move is None else f"{move:+.0f} bp"})
            move = analytics.change(points, 20, "bp")
            if move is None:
                item["meaning"] = "Not enough shared dates to judge the trend."
            elif abs(move) < 5:
                item["meaning"] = "Little changed over 20 days: no clear push on the dollar."
            elif move > 0:
                item["meaning"], item["effect"] = "US advantage is growing: usually supports the dollar (weighs on gold).", -1
            else:
                item["meaning"], item["effect"] = "US advantage is shrinking: usually softens the dollar (helps gold).", 1
        out.append(item)
    return out


# CFTC code, name, effect on gold when speculators add to the position
COT_MARKETS = [("088691", "Gold", 0), ("098662", "US dollar index", -1), ("099741", "Euro", 1), ("097741", "Japanese yen", 1)]


def positioning(get, config: dict) -> list:
    rules, out = config["scoring"], []
    for code, name, effect in COT_MARKETS:
        series = get(f"COT:{code}", "cftc")
        item = {"label": name, "available": bool(series.points), "net": None, "change": None, "percentile": None,
                "effect": 0, "crowding": "", "report_date": series.data_time, "fetched_at": series.fetched_at,
                "stale": series.stale,
                "tip": "Speculators' long contracts minus short contracts in this futures market (weekly, CFTC). "
                       "The percentile compares it with the last 52 weeks: 100 is the most bullish."}
        if series.points:
            values = [v for _, v in series.points]
            item["net"], item["percentile"] = values[-1], analytics.percentile(values)
            move = None
            if len(values) > 1 and (series.points[-1][0] - series.points[-2][0]).days <= 14:
                move = values[-1] - values[-2]
            item["change"], item["effect"] = move, sign(move) * effect
            if item["percentile"] is not None:
                item["percentile"] = round(item["percentile"])
                if code == "088691":
                    if item["percentile"] > rules["cot_crowded_percentile"]:
                        item["crowding"], item["effect"] = "Very crowded long: a risk for gold.", -1
                    elif item["percentile"] < rules["cot_light_percentile"]:
                        item["crowding"] = "Not crowded."
                    else:
                        item["crowding"] = "Fairly crowded."
        out.append(item)
    return out


def calendar_events(db, config: dict, now: datetime) -> dict:
    return {"events": db.calendar(now - timedelta(hours=24)), "problem": calendar_problem(db, config, now),
            "fetched_at": (db.statuses().get("calendar") or {}).get("last_success")}
