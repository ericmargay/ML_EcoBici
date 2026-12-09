"""Record the live GBFS feeds: every snapshot is kept raw, validated, and published.

Polling rules (ADR 0005):
  - each feed on the schedule in the system's config, and never more than once a minute;
  - no quick retries: after a failed poll the next one waits longer (1, 2, 4 ... up to 30
    minutes), or as long as the server asks with Retry-After;
  - every request carries a User-Agent that links to this repository.

What happens to one fetch:
  raw bytes  -> BlobStore  raw/gbfs/<system>/<feed>/dt=YYYY-MM-DD/<feed>-<UTC time>.json.gz
  validated  -> Publisher  topic gbfs.<feed>  (Pub/Sub on Google Cloud, JSON lines locally)
The raw copy is written first, valid or not: no public archive of station availability exists,
so this is the only record of that minute.
"""

from __future__ import annotations

import gzip
import json
import logging
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import httpx
from pydantic import ValidationError

from habra.config import SystemConfig
from habra.gbfs.models import FEED_MODELS
from habra.http import retry_after_seconds
from habra.io.blobs import BlobStore
from habra.io.messaging import Publisher

log = logging.getLogger(__name__)

MAX_BACKOFF_SECONDS = 30 * 60
KEPT_HEADERS = ("content-type", "etag", "last-modified", "date", "age", "x-cache")

type Clock = Callable[[], datetime]


@dataclass(frozen=True)
class FetchResult:
    feed: str
    ok: bool
    status: int | None = None
    raw_key: str | None = None
    error: str | None = None
    retry_after: float | None = None

    @property
    def server_side_failure(self) -> bool:
        """The source failed or refused us (as opposed to sending data we could not validate)."""
        return not self.ok and self.raw_key is None


def utc_now() -> datetime:
    return datetime.now(UTC)


def _stamp(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


class Collector:
    def __init__(
        self,
        config: SystemConfig,
        client: httpx.Client,
        blobs: BlobStore,
        publisher: Publisher,
        *,
        clock: Clock = utc_now,
    ) -> None:
        unknown = set(config.gbfs.feeds) - set(FEED_MODELS)
        if unknown:
            raise ValueError(f"no model for feeds {sorted(unknown)}")
        self.config = config
        self.client = client
        self.blobs = blobs
        self.publisher = publisher
        self.clock = clock

    def due_feeds(self, now: datetime) -> list[str]:
        """Feeds whose schedule includes this minute of the (UTC) day."""
        minute_of_day = now.hour * 60 + now.minute
        return [
            name
            for name, schedule in self.config.gbfs.feeds.items()
            if minute_of_day % schedule.every_minutes == 0
        ]

    def poll(self, feeds: Iterable[str]) -> list[FetchResult]:
        return [self.fetch(feed) for feed in feeds]

    def fetch(self, feed: str) -> FetchResult:
        url = str(self.config.gbfs.feeds[feed].url)
        fetched_at = self.clock()
        try:
            response = self.client.get(url)
        except httpx.HTTPError as error:
            return self._failed(feed, error=f"{type(error).__name__}: {error}")
        if response.status_code != 200:
            return self._failed(
                feed,
                status=response.status_code,
                error=f"HTTP {response.status_code}",
                retry_after=retry_after_seconds(response),
            )

        key = self._store_raw(feed, url, fetched_at, response)
        try:
            parsed = FEED_MODELS[feed].model_validate_json(response.content)
        except ValidationError as error:
            log.warning(
                "invalid snapshot kept raw, not published",
                extra={"fields": {"feed": feed, "raw_key": key, "errors": error.error_count()}},
            )
            return FetchResult(feed, ok=False, status=200, raw_key=key, error=f"invalid: {error}")

        message = {
            "contract": f"gbfs.{feed}/1",
            "system_id": self.config.system_id,
            "feed": feed,
            "fetched_at": fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z"),
            "raw_key": key,
            **parsed.model_dump(mode="json"),
        }
        self.publisher.publish(
            f"gbfs.{feed}",
            json.dumps(message, ensure_ascii=False).encode(),
            attributes={"system_id": self.config.system_id, "feed": feed},
        )
        return FetchResult(feed, ok=True, status=200, raw_key=key)

    def _store_raw(
        self, feed: str, url: str, fetched_at: datetime, response: httpx.Response
    ) -> str:
        envelope = {
            "system_id": self.config.system_id,
            "feed": feed,
            "url": url,
            "fetched_at": fetched_at.astimezone(UTC).isoformat(),
            "status": response.status_code,
            "headers": {h: response.headers[h] for h in KEPT_HEADERS if h in response.headers},
            "body": response.text,
        }
        key = (
            f"raw/gbfs/{self.config.system_id}/{feed}/dt={fetched_at.astimezone(UTC):%Y-%m-%d}/"
            f"{feed}-{_stamp(fetched_at)}.json.gz"
        )
        data = gzip.compress(json.dumps(envelope, ensure_ascii=False).encode())
        self.blobs.put(key, data, content_type="application/gzip")
        return key

    def _failed(
        self,
        feed: str,
        *,
        error: str,
        status: int | None = None,
        retry_after: float | None = None,
    ) -> FetchResult:
        log.warning(
            "fetch failed",
            extra={
                "fields": {
                    "feed": feed,
                    "status": status,
                    "error": error,
                    "retry_after": retry_after,
                }
            },
        )
        return FetchResult(feed, ok=False, status=status, error=error, retry_after=retry_after)


def seconds_until_next_poll(
    now: datetime, *, consecutive_failures: int, retry_after: float | None
) -> float:
    """Polls start on minute boundaries, so no feed is ever fetched twice in one minute.

    After a success: the next minute boundary. After n failed polls in a row: wait
    60 * 2**(n-1) seconds (capped at 30 minutes) or the server's Retry-After if longer, then the
    next minute boundary after that.
    """
    this_minute = now.replace(second=0, microsecond=0)
    if consecutive_failures == 0:
        return (this_minute + timedelta(minutes=1) - now).total_seconds()
    wait = min(MAX_BACKOFF_SECONDS, 60.0 * 2.0 ** (consecutive_failures - 1))
    wait = max(wait, retry_after or 0.0)
    earliest = now + timedelta(seconds=wait)
    boundary = earliest.replace(second=0, microsecond=0)
    if boundary < earliest:
        boundary += timedelta(minutes=1)
    return (boundary - now).total_seconds()


def run_loop(
    collector: Collector,
    *,
    clock: Clock = utc_now,
    sleep: Callable[[float], object] = time.sleep,
    should_stop: Callable[[], bool] = lambda: False,
    max_polls: int | None = None,
) -> int:
    """Poll until `should_stop()` (or `max_polls`). The first poll fetches every feed."""
    polls = 0
    failures = 0
    first = True
    while not should_stop() and (max_polls is None or polls < max_polls):
        started = clock()
        feeds = list(collector.config.gbfs.feeds) if first else collector.due_feeds(started)
        results = collector.poll(feeds)
        first = False
        polls += 1

        source_failures = [r for r in results if r.server_side_failure]
        failures = failures + 1 if source_failures else 0
        retry_after = max((r.retry_after or 0.0 for r in source_failures), default=0.0) or None
        log.info(
            "poll finished",
            extra={
                "fields": {
                    "feeds": feeds,
                    "ok": [r.feed for r in results if r.ok],
                    "failed": [r.feed for r in results if not r.ok],
                    "consecutive_failures": failures,
                }
            },
        )
        if should_stop() or (max_polls is not None and polls >= max_polls):
            break
        sleep(
            seconds_until_next_poll(clock(), consecutive_failures=failures, retry_after=retry_after)
        )
    return polls
