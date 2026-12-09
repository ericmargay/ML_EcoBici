"""System configuration: the real file loads, and bad values are refused."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml
from pydantic import ValidationError

from habra.config import SystemConfig, load_system

SYSTEMS = Path(__file__).parents[1] / "systems"


def ecobici_raw() -> dict[str, Any]:
    data = yaml.safe_load((SYSTEMS / "ecobici_cdmx" / "system.yaml").read_text())
    assert isinstance(data, dict)
    return data


def test_every_system_folder_loads() -> None:
    folders = [p for p in SYSTEMS.iterdir() if p.is_dir()]
    assert folders
    for folder in folders:
        assert load_system(folder.name, SYSTEMS).system_id == folder.name


@pytest.mark.parametrize(
    ("path", "value", "message"),
    [
        (("gbfs", "feeds", "station_status", "every_minutes"), 0, "greater than or equal to 1"),
        (("gbfs", "feeds", "station_status", "every_minutes"), 7, "divide 1440"),
        (("timezone",), "GMT-06:00", "IANA"),
        (("demand", "interval_minutes"), 7, "divide 60"),
        (("trip_history", "current_network_from"), "2022-13", "pattern"),
        (("surprise",), True, "Extra inputs"),
    ],
)
def test_bad_values_are_refused(path: tuple[str, ...], value: object, message: str) -> None:
    raw = ecobici_raw()
    target = raw
    for part in path[:-1]:
        target = target[part]
    target[path[-1]] = value
    with pytest.raises(ValidationError, match=message):
        SystemConfig.model_validate(raw)


def test_station_status_is_required() -> None:
    raw = ecobici_raw()
    del raw["gbfs"]["feeds"]["station_status"]
    with pytest.raises(ValidationError, match="station_status"):
        SystemConfig.model_validate(raw)
