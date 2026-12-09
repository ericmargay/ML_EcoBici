"""System configuration: one folder per bike-share system under systems/.

Onboarding a system means adding systems/<system_id>/system.yaml. Nothing under src/ names a
system: the platform reads everything it needs to know about Ecobici from that file.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import yaml
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator, model_validator

SYSTEMS_DIR_ENV = "HABRA_SYSTEMS_DIR"
DATA_DIR_ENV = "HABRA_DATA_DIR"
MINUTES_PER_DAY = 24 * 60


class _Config(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Attribution(_Config):
    source: str
    url: HttpUrl
    licence: str


class FeedSchedule(_Config):
    url: HttpUrl
    # Politeness: never more often than once a minute. The schedule must repeat every day.
    every_minutes: int = Field(ge=1, le=MINUTES_PER_DAY)

    @field_validator("every_minutes")
    @classmethod
    def _divides_the_day(cls, value: int) -> int:
        if MINUTES_PER_DAY % value:
            raise ValueError(f"every_minutes must divide {MINUTES_PER_DAY}; got {value}")
        return value


class GbfsConfig(_Config):
    discovery_url: HttpUrl
    language: str
    feeds: dict[str, FeedSchedule]

    @model_validator(mode="after")
    def _has_station_status(self) -> GbfsConfig:
        if "station_status" not in self.feeds:
            raise ValueError("gbfs.feeds must include station_status")
        return self


class TripHistoryConfig(_Config):
    adapter: Literal["ecobici_csv"]
    catalog_url: HttpUrl
    current_network_from: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    max_trip_hours: int = Field(ge=1)
    max_quarantine_share: float = Field(ge=0, le=1)
    min_arrivals_in_month_share: float = Field(ge=0, le=1)


class DemandConfig(_Config):
    interval_minutes: int = Field(ge=1, le=60)
    network: str

    @field_validator("interval_minutes")
    @classmethod
    def _divides_the_hour(cls, value: int) -> int:
        if 60 % value:
            raise ValueError(f"interval_minutes must divide 60; got {value}")
        return value


class SystemConfig(_Config):
    system_id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    name: str
    city: str
    timezone: str
    attribution: list[Attribution] = Field(min_length=1)
    gbfs: GbfsConfig
    trip_history: TripHistoryConfig | None = None
    demand: DemandConfig

    @field_validator("timezone")
    @classmethod
    def _is_iana_zone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as error:
            raise ValueError(f"{value!r} is not an IANA time zone name") from error
        return value


def systems_dir() -> Path:
    return Path(os.environ.get(SYSTEMS_DIR_ENV, "systems"))


def data_dir() -> Path:
    return Path(os.environ.get(DATA_DIR_ENV, "data"))


def load_system(system_id: str, root: Path | None = None) -> SystemConfig:
    path = (root or systems_dir()) / system_id / "system.yaml"
    config = SystemConfig.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    if config.system_id != system_id:
        raise ValueError(f"{path} declares system_id {config.system_id!r}")
    return config
