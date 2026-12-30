"""Pure calculations. 'points' means a list of (date, value), oldest first.

Every function returns None when there is not enough real data. Nothing is filled in.
"""
import math
from datetime import date


def change(points: list, sessions: int, mode: str = "pct") -> float | None:
    """Change over N trading sessions. mode: pct (%), bp (basis points) or abs."""
    if len(points) <= sessions:
        return None
    (old_day, old), (new_day, new) = points[-sessions - 1], points[-1]
    # Refuse to compare across a hole in the data (for example the app was off).
    # (weekends, plus a little room for holidays).
    if (new_day - old_day).days > math.ceil(sessions * 7 / 5) + 4 + sessions // 5:
        return None
    if mode == "bp":
        return round((new - old) * 100, 4)
    if mode == "abs":
        return round(new - old, 6)
    return (new / old - 1) * 100 if old else None


def average(values: list, count: int) -> float | None:
    return sum(values[-count:]) / count if len(values) >= count else None


def pearson(xs: list, ys: list) -> float | None:
    n = len(xs)
    if n < 3 or n != len(ys):
        return None
    mx, my = sum(xs) / n, sum(ys) / n
    sx = sum((x - mx) ** 2 for x in xs)
    sy = sum((y - my) ** 2 for y in ys)
    if sx <= 0 or sy <= 0:
        return None
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / math.sqrt(sx * sy)


def paired_moves(gold: list, other: list, other_mode: str) -> tuple[list, list]:
    """Daily gold returns next to the other series' moves over the same two dates."""
    g, o = dict(gold), dict(other)
    days = sorted(set(g) & set(o))
    xs, ys = [], []
    for before, after in zip(days, days[1:]):
        if (after - before).days > 6:
            continue
        xs.append(g[after] / g[before] - 1)
        ys.append(o[after] / o[before] - 1 if other_mode == "pct" else o[after] - o[before])
    return xs, ys


def correlation(gold: list, other: list, window: int, other_mode: str) -> float | None:
    xs, ys = paired_moves(gold, other, other_mode)
    if len(xs) < window:
        return None
    return pearson(xs[-window:], ys[-window:])


def sign_flip(short: float | None, long: float | None, minimum: float) -> bool:
    if short is None or long is None or abs(short) < minimum or abs(long) < minimum:
        return False
    return (short > 0) != (long > 0)


def adx(rows: list, period: int = 14) -> float | None:
    """Wilder's Average Directional Index. rows are (date, close, high, low)."""
    rows = [r for r in rows if r[2] is not None and r[3] is not None]
    if len(rows) < period * 2 + 1:
        return None
    trs, pluses, minuses = [], [], []
    for (_, prev_close, prev_high, prev_low), (_, _, high, low) in zip(rows, rows[1:]):
        up, down = high - prev_high, prev_low - low
        pluses.append(up if up > down and up > 0 else 0.0)
        minuses.append(down if down > up and down > 0 else 0.0)
        trs.append(max(high - low, abs(high - prev_close), abs(low - prev_close)))
    tr, plus, minus = sum(trs[:period]), sum(pluses[:period]), sum(minuses[:period])
    dxs = []
    for i in range(period - 1, len(trs)):
        if i >= period:
            tr = tr - tr / period + trs[i]
            plus = plus - plus / period + pluses[i]
            minus = minus - minus / period + minuses[i]
        pdi = 100 * plus / tr if tr else 0.0
        mdi = 100 * minus / tr if tr else 0.0
        dxs.append(100 * abs(pdi - mdi) / (pdi + mdi) if pdi + mdi else 0.0)
    value = sum(dxs[:period]) / period
    for dx in dxs[period:]:
        value = (value * (period - 1) + dx) / period
    return value


def regime(adx_value: float | None, trending_above: float, ranging_below: float) -> str:
    if adx_value is None:
        return "Unknown"
    if adx_value > trending_above:
        return "Trending"
    if adx_value < ranging_below:
        return "Ranging"
    return "Unclear"


def range_break(rows: list, days: int = 20) -> dict | None:
    """Did the last daily close finish outside the previous N days' high/low?"""
    rows = [r for r in rows if r[2] is not None and r[3] is not None]
    if len(rows) < days + 1:
        return None
    previous, last = rows[-days - 1:-1], rows[-1]
    top, bottom = max(r[2] for r in previous), min(r[3] for r in previous)
    direction = "up" if last[1] > top else "down" if last[1] < bottom else None
    # Levels that the next close would have to beat:
    recent = rows[-days:]
    return {"direction": direction, "high": top, "low": bottom, "day": last[0], "close": last[1],
            "next_high": max(r[2] for r in recent), "next_low": min(r[3] for r in recent)}


def percentile(values: list, window: int = 52) -> float | None:
    """Where the latest value sits among the last N values (100 = highest)."""
    if len(values) < window:
        return None
    recent = values[-window:]
    return 100 * sum(v <= recent[-1] for v in recent) / window


def spread(us: list, foreign: list) -> list:
    """US minus foreign yield, only on dates where both really exist."""
    other = dict(foreign)
    return [(day, round(value - other[day], 4)) for day, value in us if day in other]


def month_back(points: list, months: int) -> float | None:
    """The value exactly N calendar months before the latest one."""
    if not points:
        return None
    day = points[-1][0]
    index = day.year * 12 + day.month - 1 - months
    return dict(points).get(date(index // 12, index % 12 + 1, 1))
