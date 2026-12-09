"""The static data the preview site reads: site_system/1 and station_profiles/1."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
import pytest
from typer.testing import CliRunner

from habra.cli import app
from habra.config import load_system
from habra.trips.build import demand_path
from habra.trips.demand import CompleteWindow, DemandTable, complete_window, write_demand
from habra.web.export import (
    PROFILES_CONTRACT,
    SITE_SYSTEM_CONTRACT,
    site_system,
    station_profiles,
    write_site_data,
)

SYSTEMS = Path(__file__).parents[2] / "systems"
TZ = "America/Mexico_City"
GENERATED = datetime(2026, 12, 9, 23, 0, tzinfo=UTC)
ZEROS = [0] * 24


def utc(text: str) -> pd.Timestamp:
    return pd.Timestamp(text, tz="UTC")


def demand_frame(rows: list[tuple[str, str, int, int]]) -> pd.DataFrame:
    """rows: (station_code, interval_start in UTC, departures, arrivals)."""
    frame = pd.DataFrame(rows, columns=["station_code", "interval_start", "departures", "arrivals"])
    frame["station_code"] = frame["station_code"].astype("str")
    frame["interval_start"] = pd.to_datetime(frame["interval_start"], utc=True).astype(
        "datetime64[us, UTC]"
    )
    return frame.astype({"departures": "int32", "arrivals": "int32"})


# Monday 2 November 2026 00:00 to Monday 9 November 00:00, local time (UTC-6):
# 5 weekdays and 2 weekend days.
WEEK = CompleteWindow(start=utc("2026-11-02 06:00"), end=utc("2026-11-09 06:00"))


def profiles_for(frame: pd.DataFrame, window: CompleteWindow = WEEK) -> dict[str, object]:
    return station_profiles(
        frame,
        system_id="ecobici_cdmx",
        tz=TZ,
        window_start=window.start,
        window_end=window.end,
        months=["2026-11"],
        interval_minutes=5,
        generated_at=GENERATED,
    )


def test_means_are_per_local_hour_and_day_type() -> None:
    frame = demand_frame(
        [
            ("001", "2026-11-02 14:00", 3, 0),  # Monday 08:00 local
            ("001", "2026-11-03 14:05", 1, 2),  # Tuesday 08:05 local
            ("002", "2026-11-07 18:00", 0, 4),  # Saturday 12:00 local
        ]
    )
    document = profiles_for(frame)

    assert document["day_types"] == {"weekday": {"days": 5}, "weekend": {"days": 2}}
    stations = document["stations"]
    assert isinstance(stations, dict)
    assert list(stations) == ["001", "002"]
    one = stations["001"]
    assert one["departures"]["weekday"][8] == 0.8  # (3 + 1) trips over 5 weekdays
    assert one["arrivals"]["weekday"][8] == 0.4
    assert sum(one["departures"]["weekday"]) == 0.8  # every other hour is zero
    assert one["departures"]["weekend"] == ZEROS  # absent rows mean zero
    assert stations["002"]["arrivals"]["weekend"][12] == 2  # 4 trips over 2 weekend days
    assert stations["002"]["departures"]["weekday"] == ZEROS


def test_the_local_day_decides_the_day_type_not_the_utc_day() -> None:
    # Saturday 7 November 05:30 UTC is still Friday 23:30 in Mexico City.
    document = profiles_for(demand_frame([("001", "2026-11-07 05:30", 5, 0)]))
    one = document["stations"]["001"]  # type: ignore[index]

    assert one["departures"]["weekday"][23] == 1  # 5 trips over 5 weekdays
    assert one["departures"]["weekend"] == ZEROS


def test_document_carries_its_contract_and_provenance() -> None:
    document = profiles_for(demand_frame([("001", "2026-11-02 14:00", 1, 0)]))

    assert document["contract"] == PROFILES_CONTRACT == "station_profiles/1"
    assert document["system_id"] == "ecobici_cdmx"
    assert document["timezone"] == TZ
    assert document["unit"] == "mean trips per hour"
    assert document["generated_at"] == "2026-12-09T23:00:00Z"
    assert document["source"] == {
        "demand_contract": "demand/1",
        "months": ["2026-11"],
        "window_start": "2026-11-02T06:00:00Z",
        "window_end": "2026-11-09T06:00:00Z",
        "interval_minutes": 5,
    }


def test_values_are_rounded_to_two_decimals_and_whole_numbers_stay_whole() -> None:
    frame = demand_frame([("001", "2026-11-02 14:00", 1, 10), ("001", "2026-11-07 18:00", 0, 1)])
    one = profiles_for(frame)["stations"]["001"]  # type: ignore[index]

    assert one["departures"]["weekday"][8] == 0.2
    assert one["arrivals"]["weekday"][8] == 2
    assert isinstance(one["arrivals"]["weekday"][8], int)  # written as 2, not 2.0
    assert one["arrivals"]["weekend"][12] == 0.5
    assert json.dumps(one["departures"]["weekend"]) == json.dumps(ZEROS)


def test_a_third_of_a_trip_is_written_with_two_decimals() -> None:
    window = CompleteWindow(
        start=utc("2026-11-02 06:00"), end=utc("2026-11-05 06:00")
    )  # 3 weekdays
    one = profiles_for(demand_frame([("001", "2026-11-02 14:00", 1, 2)]), window)["stations"]["001"]  # type: ignore[index]

    assert one["departures"]["weekday"][8] == 0.33
    assert one["arrivals"]["weekday"][8] == 0.67


def test_a_window_that_is_not_made_of_whole_local_days_is_refused() -> None:
    window = CompleteWindow(start=utc("2026-11-02 05:00"), end=utc("2026-11-09 06:00"))
    with pytest.raises(ValueError, match="local midnight"):
        profiles_for(demand_frame([("001", "2026-11-02 14:00", 1, 0)]), window)


def test_rows_outside_the_window_are_refused() -> None:
    with pytest.raises(ValueError, match="outside"):
        profiles_for(demand_frame([("001", "2026-11-09 06:00", 1, 0)]))


def test_site_system_comes_from_the_system_configuration() -> None:
    config = load_system("ecobici_cdmx", SYSTEMS)
    document = site_system(config)

    assert document["contract"] == SITE_SYSTEM_CONTRACT == "site_system/1"
    assert document["system_id"] == "ecobici_cdmx"
    assert document["name"] == "Ecobici"
    assert document["timezone"] == TZ
    assert document["gbfs"] == {
        "language": "es",
        "station_information_url": "https://gbfs.mex.lyftbikes.com/gbfs/es/station_information.json",
        "station_status_url": "https://gbfs.mex.lyftbikes.com/gbfs/es/station_status.json",
        "status_refresh_seconds": 60,
    }
    assert document["repository_url"] == "https://github.com/ericmargay/ML_EcoBici"
    attribution = document["attribution"]
    assert isinstance(attribution, list)
    assert attribution[0]["url"] == "https://ecobici.cdmx.gob.mx/datos-abiertos/"
    assert set(attribution[0]) == {"source", "url", "licence"}


def test_files_are_written_where_the_site_reads_them(tmp_path: Path) -> None:
    config = load_system("ecobici_cdmx", SYSTEMS)
    profiles = profiles_for(demand_frame([("001", "2026-11-02 14:00", 1, 0)]))

    write_site_data(tmp_path / "data", site_system(config), profiles)

    system_text = (tmp_path / "data" / "system.json").read_text(encoding="utf-8")
    profiles_text = (tmp_path / "data" / "profiles.json").read_text(encoding="utf-8")
    assert json.loads(system_text)["city"] == "Ciudad de México"
    assert "Ciudad de México" in system_text  # not escaped
    assert json.loads(profiles_text) == profiles
    assert ", " not in profiles_text  # compact: this file is the large one
    assert system_text.endswith("}\n")
    assert profiles_text.endswith("}\n")


def write_november_table(data_root: Path, *, network: str = "current") -> None:
    config = load_system("ecobici_cdmx", SYSTEMS)
    window = complete_window("2026-11", "2026-11", tz=TZ, max_trip_hours=24)
    frame = demand_frame(
        [("017", "2026-11-16 14:00", 20, 0), ("266-267", "2026-11-21 18:00", 0, 9)]
    )
    table = DemandTable(frame=frame, window=window, interval_minutes=5, network=network)
    write_demand(
        table,
        demand_path(data_root, config, "2026-11", "2026-11"),
        provenance={"months": ["2026-11"]},
    )


def test_the_command_exports_both_files_from_the_demand_table(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HABRA_SYSTEMS_DIR", str(SYSTEMS))
    write_november_table(tmp_path)
    out = tmp_path / "site" / "data"

    result = CliRunner().invoke(
        app,
        [
            "web",
            "export",
            "--from",
            "2026-11",
            "--to",
            "2026-11",
            "--data-root",
            str(tmp_path),
            "--out",
            str(out),
        ],
    )

    assert result.exit_code == 0, result.output
    profiles = json.loads((out / "profiles.json").read_text())
    # The complete window of November alone is 1 to 29 November: 20 weekdays and 9 weekend days.
    assert profiles["day_types"] == {"weekday": {"days": 20}, "weekend": {"days": 9}}
    assert profiles["stations"]["017"]["departures"]["weekday"][8] == 1  # 20 trips over 20 weekdays
    assert profiles["stations"]["266-267"]["arrivals"]["weekend"][12] == 1
    assert profiles["source"]["months"] == ["2026-11"]
    assert json.loads((out / "system.json").read_text())["contract"] == "site_system/1"
    assert "2 stations" in result.output


def test_a_table_of_another_network_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HABRA_SYSTEMS_DIR", str(SYSTEMS))
    write_november_table(tmp_path, network="legacy")

    result = CliRunner().invoke(
        app,
        [
            "web",
            "export",
            "--from",
            "2026-11",
            "--to",
            "2026-11",
            "--data-root",
            str(tmp_path),
            "--out",
            str(tmp_path / "out"),
        ],
    )

    assert result.exit_code != 0
    assert "network" in str(result.exception)
    assert not (tmp_path / "out").exists()
