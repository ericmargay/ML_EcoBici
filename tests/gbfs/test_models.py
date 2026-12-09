"""GBFS models against responses recorded from the Ecobici feed (tests/fixtures/gbfs)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from habra.config import load_system
from habra.gbfs.models import (
    DiscoveryFeed,
    StationInformationFeed,
    StationStatusFeed,
    SystemAlertsFeed,
    SystemInformationFeed,
)

SYSTEMS = Path(__file__).parents[2] / "systems"


def recorded(fixtures_dir: Path, feed: str) -> bytes:
    return (fixtures_dir / "gbfs" / f"{feed}.json").read_bytes()


def status_payload(**overrides: Any) -> dict[str, Any]:
    station = {
        "station_id": "1",
        "num_bikes_available": 2,
        "num_bikes_disabled": 1,
        "num_docks_available": 36,
        "num_docks_disabled": 0,
        "is_installed": 1,
        "is_renting": 1,
        "is_returning": 1,
        "last_reported": 1796851464,
    } | overrides
    return {"last_updated": 1796851523, "ttl": 10, "data": {"stations": [station]}}


def test_recorded_station_status(fixtures_dir: Path) -> None:
    feed = StationStatusFeed.model_validate_json(recorded(fixtures_dir, "station_status"))
    stations = {s.station_id: s for s in feed.data.stations}

    assert feed.version is None  # Ecobici publishes GBFS 1.0, which has no version field
    assert feed.ttl == 10
    assert feed.last_updated == datetime(2026, 12, 9, 21, 26, 7, tzinfo=UTC)
    assert len(stations) == 5
    assert stations["1"].is_renting is True
    assert stations["1"].last_reported == datetime(2026, 12, 9, 21, 24, 24, tzinfo=UTC)
    assert stations["374"].is_renting is False


def test_last_reported_of_86400_means_never(fixtures_dir: Path) -> None:
    feed = StationStatusFeed.model_validate_json(recorded(fixtures_dir, "station_status"))
    ghost = next(s for s in feed.data.stations if s.station_id == "291")

    assert ghost.last_reported is None


@pytest.mark.parametrize(
    "override",
    [
        {"num_bikes_available": -1},
        {"num_docks_available": "many"},
        {"is_renting": 2},
        {"station_id": ""},
    ],
    ids=["negative-bikes", "text-docks", "flag-not-0-or-1", "empty-id"],
)
def test_values_the_forecast_relies_on_are_checked(override: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        StationStatusFeed.model_validate(status_payload(**override))


def test_vendor_extras_are_ignored() -> None:
    feed = StationStatusFeed.model_validate(status_payload(eightd_has_available_keys=False))
    assert not hasattr(feed.data.stations[0], "eightd_has_available_keys")


def test_duplicate_station_ids_are_rejected() -> None:
    payload = status_payload()
    payload["data"]["stations"] *= 2
    with pytest.raises(ValidationError, match="duplicate station_id"):
        StationStatusFeed.model_validate(payload)


def test_recorded_station_information(fixtures_dir: Path) -> None:
    feed = StationInformationFeed.model_validate_json(recorded(fixtures_dir, "station_information"))
    short_names = {s.station_id: s.short_name for s in feed.data.stations}

    # The trip files use these short names: zero-padded, and paired for double stations.
    assert short_names["14"] == "022"
    assert short_names["313"] == "266-267"


def test_recorded_system_information_and_alerts(fixtures_dir: Path) -> None:
    info = SystemInformationFeed.model_validate_json(recorded(fixtures_dir, "system_information"))
    alerts = SystemAlertsFeed.model_validate_json(recorded(fixtures_dir, "system_alerts"))

    assert info.data.system_id == "MEX"
    assert info.data.timezone == "GMT-06:00"  # not an IANA name; system.yaml has the real one
    assert info.data.start_date == "2022-06-19"
    assert len(alerts.data.alerts) == 1


def test_discovery_lists_feeds_per_language(fixtures_dir: Path) -> None:
    feed = DiscoveryFeed.model_validate_json(recorded(fixtures_dir, "gbfs"))

    urls = feed.feed_urls("es")
    assert urls["station_status"] == "https://gbfs.mex.lyftbikes.com/gbfs/es/station_status.json"
    with pytest.raises(KeyError, match="available"):
        feed.feed_urls("fr")


def test_fixture_files_are_valid_json(fixtures_dir: Path) -> None:
    for path in (fixtures_dir / "gbfs").glob("*.json"):
        json.loads(path.read_text())


def test_pinned_feed_urls_match_the_recorded_discovery_file(fixtures_dir: Path) -> None:
    config = load_system("ecobici_cdmx", SYSTEMS)
    discovery = DiscoveryFeed.model_validate_json(
        (fixtures_dir / "gbfs" / "gbfs.json").read_bytes()
    )
    live = discovery.feed_urls(config.gbfs.language)
    for name, schedule in config.gbfs.feeds.items():
        assert str(schedule.url) == live[name]
