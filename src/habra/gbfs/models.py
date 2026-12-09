"""Typed, validated GBFS feeds, versions 1.x and 2.x.

GBFS (github.com/MobilityData/gbfs) is the open standard that bike-share systems use to publish
live data. Ecobici's feed declares no version, which means 1.0: flags are 0/1 integers and times
are POSIX seconds. Version 3.0 changed the shape of several feeds; supporting it belongs to
onboarding a system that publishes it.

The models are strict about what the forecast relies on (ids, counts, flags, times) and ignore
vendor extras such as `eightd_has_available_keys`.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Any

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, NonNegativeInt, model_validator

# Some stations report last_reported = 86400 (2 January 1970), meaning "never".
# Anything earlier than this is treated as unknown.
EARLIEST_PLAUSIBLE = datetime(2010, 1, 1, tzinfo=UTC)


def _from_epoch(value: Any) -> Any:
    if isinstance(value, int | float) and not isinstance(value, bool):
        return datetime.fromtimestamp(value, UTC)
    return value


def _from_epoch_or_unknown(value: Any) -> Any:
    moment = _from_epoch(value)
    if isinstance(moment, datetime) and moment < EARLIEST_PLAUSIBLE:
        return None
    return moment


PosixTime = Annotated[datetime, BeforeValidator(_from_epoch)]
PosixTimeOrUnknown = Annotated[datetime | None, BeforeValidator(_from_epoch_or_unknown)]


class _Gbfs(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)


class StationStatus(_Gbfs):
    station_id: str = Field(min_length=1)
    num_bikes_available: NonNegativeInt
    num_bikes_disabled: NonNegativeInt | None = None
    num_docks_available: NonNegativeInt
    num_docks_disabled: NonNegativeInt | None = None
    is_installed: bool  # GBFS 1.0 sends 0/1; pydantic accepts exactly 0, 1, true, false
    is_renting: bool
    is_returning: bool
    last_reported: PosixTimeOrUnknown


class StationInformation(_Gbfs):
    station_id: str = Field(min_length=1)
    name: str
    short_name: str | None = None
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    capacity: NonNegativeInt | None = None


def _unique_station_ids(stations: list[StationStatus] | list[StationInformation]) -> None:
    ids = [station.station_id for station in stations]
    if len(ids) != len(set(ids)):
        duplicated = sorted({i for i in ids if ids.count(i) > 1})
        raise ValueError(f"duplicate station_id values: {duplicated[:10]}")


class StationStatusData(_Gbfs):
    stations: list[StationStatus]

    @model_validator(mode="after")
    def _unique(self) -> StationStatusData:
        _unique_station_ids(self.stations)
        return self


class StationInformationData(_Gbfs):
    stations: list[StationInformation]

    @model_validator(mode="after")
    def _unique(self) -> StationInformationData:
        _unique_station_ids(self.stations)
        return self


class SystemInformationData(_Gbfs):
    system_id: str
    language: str
    name: str
    operator: str | None = None
    timezone: str
    start_date: str | None = None
    license_url: str | None = None


class SystemAlert(_Gbfs):
    alert_id: str
    type: str
    summary: str
    description: str | None = None
    url: str | None = None
    last_updated: PosixTimeOrUnknown = None
    station_ids: list[str] | None = None


class SystemAlertsData(_Gbfs):
    alerts: list[SystemAlert]


class FeedRef(_Gbfs):
    name: str
    url: str


class DiscoveryLanguage(_Gbfs):
    feeds: list[FeedRef]


class _Envelope(_Gbfs):
    """The fields every GBFS file shares."""

    last_updated: PosixTime
    ttl: NonNegativeInt
    version: str | None = None


class StationStatusFeed(_Envelope):
    data: StationStatusData


class StationInformationFeed(_Envelope):
    data: StationInformationData


class SystemInformationFeed(_Envelope):
    data: SystemInformationData


class SystemAlertsFeed(_Envelope):
    data: SystemAlertsData


class DiscoveryFeed(_Envelope):
    data: dict[str, DiscoveryLanguage]  # language -> feeds (GBFS 1.x and 2.x)

    def feed_urls(self, language: str) -> dict[str, str]:
        if language not in self.data:
            raise KeyError(f"no {language!r} feeds; available: {sorted(self.data)}")
        return {feed.name: feed.url for feed in self.data[language].feeds}


FEED_MODELS: dict[str, type[_Envelope]] = {
    "station_status": StationStatusFeed,
    "station_information": StationInformationFeed,
    "system_information": SystemInformationFeed,
    "system_alerts": SystemAlertsFeed,
}
