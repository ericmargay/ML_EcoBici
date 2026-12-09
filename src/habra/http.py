"""One HTTP client for every outbound call, so politeness is decided in one place.

Every request carries a User-Agent that links to this repository, so the people who run the
sources can see who is calling and why. Retries back off exponentially and honour Retry-After;
4xx answers other than 429 are never retried.
"""

from __future__ import annotations

import email.utils
import random
import time
from collections.abc import Callable
from datetime import UTC, datetime

import httpx

from habra import __version__

PROJECT_URL = "https://github.com/ericmargay/ML_EcoBici"
USER_AGENT = f"habra-bici/{__version__} (+{PROJECT_URL})"

RETRYABLE_STATUS = frozenset({429, 500, 502, 503, 504})

type Sleep = Callable[[float], None]


def make_client(
    *, timeout_seconds: float = 30.0, transport: httpx.BaseTransport | None = None
) -> httpx.Client:
    """An httpx client with our User-Agent, a timeout on every call, and redirects followed."""
    return httpx.Client(
        headers={"User-Agent": USER_AGENT},
        timeout=timeout_seconds,
        follow_redirects=True,
        transport=transport,
    )


def send(client: httpx.Client, method: str, url: str) -> httpx.Response:
    """Send one request and raise httpx.HTTPStatusError on a 4xx or 5xx answer."""
    response = client.request(method, url)
    response.raise_for_status()
    return response


def retry_after_seconds(response: httpx.Response, *, now: datetime | None = None) -> float | None:
    """Seconds the server asked us to wait, from Retry-After (either seconds or an HTTP date)."""
    value = response.headers.get("Retry-After", "").strip()
    if not value:
        return None
    if value.isdigit():
        return float(value)
    try:
        when = email.utils.parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    return max(0.0, (when - (now or datetime.now(UTC))).total_seconds())


def is_retryable(error: Exception) -> bool:
    """Network failures and 429/5xx answers are worth another try; other 4xx answers are not."""
    if isinstance(error, httpx.HTTPStatusError):
        return error.response.status_code in RETRYABLE_STATUS
    return isinstance(error, httpx.TransportError)


def backoff_seconds(attempt: int, *, base: float, cap: float) -> float:
    """base * 2**attempt, capped, plus up to 10 % jitter so clients do not retry in lockstep."""
    jitter = random.random()  # noqa: S311 - spreading retries, not cryptography
    return min(cap, base * 2.0**attempt) * (1 + 0.1 * jitter)


def with_retries[T](
    call: Callable[[], T],
    *,
    attempts: int = 4,
    base_delay: float = 10.0,
    max_delay: float = 300.0,
    sleep: Sleep = time.sleep,
) -> T:
    """Run `call`, retrying retryable HTTP failures with back-off.

    If the server asks for a longer wait than our back-off (Retry-After), we wait that long; if it
    asks for more than `max_delay`, we give up rather than hold a job open.
    """
    for attempt in range(attempts):
        try:
            return call()
        except (httpx.HTTPStatusError, httpx.TransportError) as error:
            if attempt == attempts - 1 or not is_retryable(error):
                raise
            delay = backoff_seconds(attempt, base=base_delay, cap=max_delay)
            if isinstance(error, httpx.HTTPStatusError):
                asked = retry_after_seconds(error.response)
                if asked is not None and asked > max_delay:
                    raise
                if asked is not None:
                    delay = max(delay, asked)
            sleep(delay)
    raise AssertionError("unreachable: the loop either returns or raises")
