"""The collector: what is stored and published, and the polling rules.

The feed is replayed from tests/fixtures/gbfs through httpx.MockTransport; the clock is fake.
"""

from __future__ import annotations

import gzip
import itertools
import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from habra.config import SystemConfig, load_system
from habra.gbfs.collector import Collector, run_loop, seconds_until_next_poll
from habra.http import USER_AGENT, make_client
from habra.io.blobs import LocalBlobStore
from habra.io.messaging import LocalPublisher

NOON = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)
Handler = Callable[[httpx.Request], httpx.Response]


class FakeClock:
    def __init__(self, start: datetime) -> None:
        self.now = start

    def __call__(self) -> datetime:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += timedelta(seconds=seconds)


@pytest.fixture
def config() -> SystemConfig:
    return load_system("ecobici_cdmx", Path(__file__).parents[2] / "systems")


def replay(fixtures_dir: Path) -> Handler:
    """Serve each feed's recorded response, whatever the language in the URL."""

    def handle(request: httpx.Request) -> httpx.Response:
        feed = request.url.path.rsplit("/", 1)[-1]
        return httpx.Response(200, content=(fixtures_dir / "gbfs" / feed).read_bytes())

    return handle


def make(
    tmp_path: Path, config: SystemConfig, handler: Handler, clock: FakeClock
) -> tuple[Collector, LocalBlobStore, Path]:
    blobs = LocalBlobStore(tmp_path)
    published = tmp_path / "published"
    collector = Collector(
        config,
        make_client(transport=httpx.MockTransport(handler)),
        blobs,
        LocalPublisher(published, clock=clock),
        clock=clock,
    )
    return collector, blobs, published


def published_messages(root: Path, topic: str) -> list[dict[str, object]]:
    messages = []
    for path in sorted((root / topic).glob("*.jsonl.gz")):
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            messages += [json.loads(line) for line in stream.read().splitlines()]
    return messages


@pytest.mark.parametrize(
    ("hour", "minute", "expected"),
    [
        (12, 0, {"station_status", "system_alerts", "station_information", "system_information"}),
        (13, 0, {"station_status", "system_alerts", "station_information"}),
        (12, 5, {"station_status", "system_alerts"}),
        (12, 7, {"station_status"}),
    ],
)
def test_due_feeds_follow_the_schedule_in_the_config(
    tmp_path: Path,
    config: SystemConfig,
    fixtures_dir: Path,
    hour: int,
    minute: int,
    expected: set[str],
) -> None:
    collector, _, _ = make(tmp_path, config, replay(fixtures_dir), FakeClock(NOON))
    assert set(collector.due_feeds(NOON.replace(hour=hour, minute=minute))) == expected


def test_a_fetch_is_kept_raw_and_published_validated(
    tmp_path: Path, config: SystemConfig, fixtures_dir: Path
) -> None:
    collector, blobs, published = make(tmp_path, config, replay(fixtures_dir), FakeClock(NOON))

    [result] = collector.poll(["station_status"])

    assert result.ok
    key = (
        "raw/gbfs/ecobici_cdmx/station_status/dt=2026-12-09/station_status-20261209T120000Z.json.gz"
    )
    assert blobs.list("raw/") == [key]
    envelope = json.loads(gzip.decompress(blobs.get(key)))
    assert envelope["status"] == 200
    assert envelope["url"] == "https://gbfs.mex.lyftbikes.com/gbfs/es/station_status.json"
    assert envelope["body"] == (fixtures_dir / "gbfs" / "station_status.json").read_text()

    [message] = published_messages(published, "gbfs.station_status")
    data = message["data"]
    assert isinstance(data, dict)
    assert data["contract"] == "gbfs.station_status/1"
    assert data["fetched_at"] == "2026-12-09T12:00:00Z"
    assert len(data["data"]["stations"]) == 5
    assert message["attributes"] == {"system_id": "ecobici_cdmx", "feed": "station_status"}


def test_an_invalid_snapshot_is_kept_raw_but_not_published(
    tmp_path: Path, config: SystemConfig, fixtures_dir: Path
) -> None:
    def bad(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"last_updated": 1, "ttl": 10, "data": {"stations": "?"}})

    collector, blobs, published = make(tmp_path, config, bad, FakeClock(NOON))
    [result] = collector.poll(["station_status"])

    assert not result.ok
    assert result.error is not None
    assert result.error.startswith("invalid")
    assert len(blobs.list("raw/")) == 1
    assert not (published / "gbfs.station_status").exists()


def test_server_errors_are_reported_with_the_wait_they_ask_for(
    tmp_path: Path, config: SystemConfig
) -> None:
    def busy(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, headers={"Retry-After": "120"})

    collector, blobs, _ = make(tmp_path, config, busy, FakeClock(NOON))
    [result] = collector.poll(["station_status"])

    assert (result.ok, result.status, result.retry_after) == (False, 503, 120.0)
    assert blobs.list() == []


def test_network_errors_are_reported(tmp_path: Path, config: SystemConfig) -> None:
    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route", request=request)

    collector, _, _ = make(tmp_path, config, down, FakeClock(NOON))
    [result] = collector.poll(["station_status"])

    assert not result.ok
    assert result.error is not None
    assert "ConnectError" in result.error


def test_every_request_says_who_is_calling(
    tmp_path: Path, config: SystemConfig, fixtures_dir: Path
) -> None:
    agents: list[str] = []
    serve = replay(fixtures_dir)

    def spy(request: httpx.Request) -> httpx.Response:
        agents.append(request.headers["User-Agent"])
        return serve(request)

    collector, _, _ = make(tmp_path, config, spy, FakeClock(NOON))
    collector.poll(collector.due_feeds(NOON))

    assert agents
    assert set(agents) == {USER_AGENT}
    assert "github.com" in USER_AGENT


@pytest.mark.parametrize(
    ("now", "failures", "retry_after", "expected"),
    [
        (NOON + timedelta(seconds=3.5), 0, None, 56.5),  # success: the next minute boundary
        (NOON, 1, None, 60.0),
        (NOON + timedelta(seconds=3), 1, None, 117.0),  # back-off, then the boundary after it
        (NOON, 2, None, 120.0),
        (NOON, 3, None, 240.0),
        (NOON, 9, None, 1800.0),  # capped at 30 minutes
        (NOON, 1, 300.0, 300.0),  # the server asked for longer: it wins
    ],
)
def test_waits_between_polls(
    now: datetime, failures: int, retry_after: float | None, expected: float
) -> None:
    assert seconds_until_next_poll(now, consecutive_failures=failures, retry_after=retry_after) == (
        pytest.approx(expected)
    )


def test_the_loop_never_polls_a_feed_twice_in_one_minute(
    tmp_path: Path, config: SystemConfig, fixtures_dir: Path
) -> None:
    clock = FakeClock(NOON - timedelta(seconds=2))
    serve = replay(fixtures_dir)
    calls: list[tuple[str, datetime]] = []
    failing = {2, 3}  # the second and third polls of station_status get a 503

    def handler(request: httpx.Request) -> httpx.Response:
        feed = request.url.path.rsplit("/", 1)[-1].removesuffix(".json")
        calls.append((feed, clock.now))
        clock.sleep(0.5)  # each request takes half a second
        polls = sum(1 for f, _ in calls if f == "station_status")
        if feed == "station_status" and polls in failing:
            return httpx.Response(503)
        return serve(request)

    collector, _, _ = make(tmp_path, config, handler, clock)
    run_loop(collector, clock=clock, sleep=clock.sleep, max_polls=6)

    status_times = [t for f, t in calls if f == "station_status"]
    assert len(status_times) == 6
    gaps = [(b - a).total_seconds() for a, b in itertools.pairwise(status_times)]
    assert all(gap >= 60 for gap in gaps)
    assert len({t.replace(second=0, microsecond=0) for t in status_times}) == 6
    # After two failures in a row the collector waited longer, not shorter.
    assert gaps[1] >= 60
    assert gaps[2] >= 120
    # The first poll fetches every feed, so a fresh start knows the stations at once.
    assert {f for f, t in calls if t < NOON + timedelta(seconds=30)} == set(config.gbfs.feeds)
