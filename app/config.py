"""Loads settings (config.yaml), the secret key (.env) and sets up logging."""
import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = ROOT / ".env"


def load_config(path: Path | None = None) -> dict:
    with open(path or ROOT / "config.yaml", encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def fred_key() -> str:
    load_dotenv(ENV_FILE)
    return (os.environ.get("FRED_API_KEY") or "").strip()


def db_path() -> Path:
    return Path(os.environ.get("MACRO_DB") or ROOT / "data" / "dashboard.db")


def redact(text: str) -> str:
    """Remove the secret key from any text before it is shown or logged."""
    text = str(text)
    key = (os.environ.get("FRED_API_KEY") or "").strip()
    if key:
        text = text.replace(key, "***")
    marker = "api_key="
    start = 0
    while (start := text.find(marker, start)) != -1:
        begin = end = start + len(marker)
        while end < len(text) and text[end] not in "& '\")\n":
            end += 1
        text = text[:begin] + "***" + text[end:]
        start = begin + 3
    return text


class RedactingFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return redact(super().format(record))


def setup_logging() -> None:
    log_dir = ROOT / "logs"
    log_dir.mkdir(exist_ok=True)
    formatter = RedactingFormatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    to_file = RotatingFileHandler(log_dir / "app.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    to_screen = logging.StreamHandler()
    for handler in (to_file, to_screen):
        handler.setFormatter(formatter)
    logging.basicConfig(level=logging.INFO, handlers=[to_file, to_screen], force=True)
    to_screen.setLevel(logging.WARNING)
    # These libraries are noisy, and urllib3 can print full web addresses.
    for name in ("urllib3", "yfinance", "peewee", "apscheduler"):
        logging.getLogger(name).setLevel(logging.CRITICAL)
