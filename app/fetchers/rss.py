"""Headlines from official central bank feeds and one forex news feed."""
import re
from datetime import UTC, datetime

import feedparser

from app.fetchers.base import FetchError, collect, http_get
from app.timeutil import iso


def tags_for(title: str, keywords: list[str]) -> list[str]:
    """Whole words only, so 'war' does not match 'warning'. Plurals count."""
    return [k for k in keywords if re.search(rf"\b{re.escape(k)}s?\b", title, re.IGNORECASE)]


def title_key(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()


def parse(content: bytes, source: str, keywords: list[str]) -> list[dict]:
    items = []
    for entry in feedparser.parse(content).entries:
        title, link = entry.get("title", "").strip(), entry.get("link", "")
        stamp = entry.get("published_parsed") or entry.get("updated_parsed")
        if not title or not link.startswith(("http://", "https://")) or not stamp:
            continue
        items.append({"title": title, "title_key": title_key(title), "link": link, "source": source,
                      "published": iso(datetime(*stamp[:6], tzinfo=UTC)), "tags": tags_for(title, keywords)})
    return items


def fetch(db, config: dict) -> None:
    settings = config["headlines"]

    def one(feed: dict):
        def run():
            items = parse(http_get(feed["url"], attempts=2).content, feed["name"], settings["keywords"])
            if not items:
                raise FetchError("no headlines found in the feed")
            db.add_headlines(items)
        return run

    collect({feed["name"]: one(feed) for feed in settings["feeds"]})
