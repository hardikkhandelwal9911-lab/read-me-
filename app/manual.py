"""The weekly figures you type in yourself (no reliable free source exists for them)."""
from datetime import date, datetime

from app.timeutil import IST

# key, label, kind, explanation
FIELDS = [
    ("data_surprise", "Latest US data surprise", ["Soft", "In line", "Hot"],
     "Was the latest big US release weaker (Soft) or stronger (Hot) than forecast? Feeds the score for 5 days."),
    ("fed_hike", "FedWatch: chance of a hike (%)", "percent", "From the CME FedWatch page, for the next meeting."),
    ("fed_hold", "FedWatch: chance of no change (%)", "percent", "From the CME FedWatch page, for the next meeting."),
    ("fed_cut", "FedWatch: chance of a cut (%)", "percent", "From the CME FedWatch page, for the next meeting."),
    ("ecb_expectation", "ECB expectation", "text", "What markets expect from the European Central Bank."),
    ("boj_expectation", "Bank of Japan expectation", "text", "What markets expect from the Bank of Japan."),
    ("pmi_new_orders", "PMI new orders", "number", "Business survey. Above 50 means orders are growing."),
    ("pmi_prices_paid", "PMI prices paid", "number", "Business survey of costs. Above 50 means prices are rising."),
    ("cb_gold_buying", "Central bank gold buying", "text", "For example from the World Gold Council monthly note."),
    ("gld_tonnes", "GLD tonnes held", "number", "Gold held by the largest gold fund, from the SPDR Gold Shares site."),
    ("weekly_note", "Weekly note", "text", "Your own view of the week."),
]
KINDS = {key: kind for key, _, kind, _ in FIELDS}


def validate(values: dict, as_of: str | None) -> tuple[dict, date]:
    """Return clean values and their date, or raise ValueError with a plain message."""
    today = datetime.now(IST).date()
    day = date.fromisoformat(as_of) if as_of else today
    if day > today:
        raise ValueError("The date cannot be in the future.")
    clean = {}
    for key, raw in values.items():
        kind, text = KINDS.get(key), str(raw).strip()
        if kind is None:
            raise ValueError(f"Unknown field: {key}")
        if not text:
            continue
        if isinstance(kind, list) and text not in kind:
            raise ValueError(f"{key} must be one of: {', '.join(kind)}")
        if kind in ("percent", "number"):
            try:
                number = float(text)
            except ValueError:
                raise ValueError(f"{key} must be a number.") from None
            if not (0 <= number <= (100 if kind == "percent" else 100_000)):
                raise ValueError(f"{key} is out of range.")
        clean[key] = text[:2000]
    if not clean:
        raise ValueError("Nothing to save: every box was empty.")
    return clean, day


def panel(db, config: dict, now: datetime) -> list[dict]:
    latest, today = db.latest_manual(), now.astimezone(IST).date()
    out = []
    for key, label, kind, tip in FIELDS:
        entry = latest.get(key)
        age = (today - date.fromisoformat(entry["as_of"])).days if entry else None
        limit = config["scoring"]["surprise_expires_days"] if key == "data_surprise" else config["manual_warn_days"]
        out.append({"key": key, "label": label, "kind": kind, "tip": tip,
                    "value": entry["value"] if entry else None, "as_of": entry["as_of"] if entry else None,
                    "entered_at": entry["entered_at"] if entry else None,
                    "old": age is not None and age > limit, "age_days": age})
    return out
