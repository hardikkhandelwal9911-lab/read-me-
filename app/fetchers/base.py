"""Shared web request helper: timeouts, retries with backoff, rate limits."""
import time

import requests

from app.config import redact

USER_AGENT = "Mozilla/5.0 (compatible; personal-macro-dashboard/1.0)"


class FetchError(Exception):
    """A source could not be read. The message never contains the secret key."""


def http_get(url: str, params: dict | None = None, timeout: int = 30, attempts: int = 3,
             sleep=time.sleep) -> requests.Response:
    problem = "no response"
    for attempt in range(attempts):
        wait = 2 ** attempt
        try:
            response = requests.get(url, params=params, timeout=timeout, headers={"User-Agent": USER_AGENT})
            if response.status_code == 200:
                return response
            problem = f"HTTP {response.status_code}"
            if response.status_code == 429:
                retry_after = response.headers.get("Retry-After", "")
                wait = int(retry_after) if retry_after.isdigit() else 10 * (attempt + 1)
                if wait > 60:
                    break
            elif response.status_code < 500:
                break  # asking again will not help
        except requests.RequestException as error:
            problem = f"{type(error).__name__}"
        if attempt < attempts - 1:
            sleep(wait)
    raise FetchError(redact(f"{problem} from {url.split('?')[0]}"))


def collect(tasks: dict) -> None:
    """Run several fetches; save what works, then report every failure together."""
    failures = []
    for name, task in tasks.items():
        try:
            task()
        except Exception as error:  # one bad series must not stop the others
            failures.append(f"{name}: {redact(error)}"[:200])
    if failures:
        raise FetchError("; ".join(failures)[:800])
