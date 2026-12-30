"""The five-factor gold score. An untested heuristic, not a trading signal.

Each factor is +1, 0 or -1 for gold, or None when there is no fresh data.
All thresholds come from config.yaml.
"""
from datetime import date

SURPRISE = {"Soft": 1, "In line": 0, "Hot": -1}


def score_yield(change_bp: float | None, threshold: float) -> int | None:
    if change_bp is None:
        return None
    change_bp = round(change_bp, 4)
    return 1 if change_bp < -threshold else -1 if change_bp > threshold else 0


def score_dxy(change_pct: float | None, threshold: float) -> int | None:
    if change_pct is None:
        return None
    return 1 if change_pct < -threshold else -1 if change_pct > threshold else 0


def score_surprise(value: str | None, entered: date | None, today: date, expires_days: int) -> int | None:
    if value not in SURPRISE or entered is None or (today - entered).days > expires_days:
        return None
    return SURPRISE[value]


def score_flows(cot_percentile: float | None, gld_change: float | None, rules: dict) -> int | None:
    if cot_percentile is None or gld_change is None:
        return None
    if cot_percentile > rules["cot_crowded_percentile"] or gld_change < rules["gld_weak_pct"]:
        return -1
    if cot_percentile < rules["cot_light_percentile"] and gld_change > 0:
        return 1
    return 0


def verdict(factors: list[dict], rules: dict, minutes_to_event: float | None) -> dict:
    """factors: [{'name', 'score', 'reason', 'up', 'down'}]; up/down say what would move the score."""
    total = sum(f["score"] for f in factors if f["score"] is not None)
    missing = [f["name"] for f in factors if f["score"] is None]
    bias = "Buy bias" if total >= rules["buy_total"] else "Sell bias" if total <= rules["sell_total"] else "Stand aside"
    wait = minutes_to_event is not None and 0 <= minutes_to_event <= rules["wait_minutes"]
    return {"total": total, "bias": bias, "incomplete": bool(missing), "missing": missing, "wait": wait,
            "flips": flips(total, bias, factors, rules)}


def flips(total: int, bias: str, factors: list[dict], rules: dict) -> list[str]:
    """Plain sentences: how many points would change the verdict, and where they could come from."""
    def movers(direction: str) -> str:
        options = []
        for f in factors:
            if f["score"] is None:
                continue
            room = 1 - f["score"] if direction == "up" else f["score"] + 1
            if room > 0:
                options.append(f"{f['name']} (+{room} possible): {f['up']}" if direction == "up"
                               else f"{f['name']} (-{room} possible): {f['down']}")
        return "; ".join(options) or "no factor has room to move"

    lines = []
    if bias == "Stand aside":
        lines.append(f"To Buy bias: {rules['buy_total'] - total} more point(s) needed. {movers('up')}.")
        lines.append(f"To Sell bias: {total - rules['sell_total']} fewer point(s) needed. {movers('down')}.")
    elif bias == "Buy bias":
        lines.append(f"Back to Stand aside: lose {total - rules['buy_total'] + 1} point(s). {movers('down')}.")
    else:
        lines.append(f"Back to Stand aside: gain {rules['sell_total'] - total + 1} point(s). {movers('up')}.")
    return lines
