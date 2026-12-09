"""The demand table: departures and arrivals per station and time interval.

This is the platform's first data contract, `demand/1`:

    station_code    str                  the station's GBFS short_name (zero-padded, e.g. "017")
    interval_start  timestamp[us, UTC]   start of the interval, aligned to interval_minutes
    departures      int32 >= 0           trips that left the station during the interval
    arrivals        int32 >= 0           trips that docked at the station during the interval

There is one row per (station_code, interval_start) with at least one event. A missing row means
zero events, but only inside the table's complete window: the files are cut by arrival month, so
the edges of a range of months are incomplete and are trimmed away (see `complete_window`).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

CONTRACT = "demand/1"
COLUMNS = ["station_code", "interval_start", "departures", "arrivals"]
METADATA_KEY = b"habra"


class DemandContractError(ValueError):
    """The table breaks the `demand/1` contract."""


@dataclass(frozen=True)
class CompleteWindow:
    """[start, end) in UTC where both departures and arrivals are complete."""

    start: pd.Timestamp
    end: pd.Timestamp


@dataclass(frozen=True)
class DemandTable:
    frame: pd.DataFrame
    window: CompleteWindow
    interval_minutes: int
    network: str


def month_range(first: str, last: str) -> list[str]:
    """['2026-08', '2026-09', ...] inclusive."""
    periods = pd.period_range(first, last, freq="M")
    if pd.Period(first, freq="M") > pd.Period(last, freq="M"):
        raise ValueError(f"{first} is after {last}")
    return [str(period) for period in periods]


def complete_window(
    first_month: str, last_month: str, *, tz: str, max_trip_hours: int
) -> CompleteWindow:
    """The part of the months [first_month, last_month] where the counts are complete.

    The files are cut by local ARRIVAL month: a trip that leaves on 31 October at 23:50 and docks
    on 1 November at 00:10 is in the November file. With those months loaded:
      - arrivals are complete from the first month's start to the last month's end;
      - departures are complete only until the last month's end minus the longest trip we keep,
        because a later departure may dock in a month we did not load.
    The window keeps the part where both are complete.
    """
    start_local = pd.Period(first_month, freq="M").start_time
    end_local = (pd.Period(last_month, freq="M") + 1).start_time
    start = start_local.tz_localize(tz).tz_convert("UTC")
    end = end_local.tz_localize(tz).tz_convert("UTC") - pd.Timedelta(hours=max_trip_hours)
    return CompleteWindow(start=start, end=end)


def count_events(trips: pd.DataFrame, *, interval_minutes: int) -> pd.DataFrame:
    """Departures and arrivals per station and interval, sparse: only intervals with an event."""
    freq = f"{interval_minutes}min"
    departures = (
        trips.groupby(
            [
                trips["start_station"].rename("station_code"),
                trips["start_time"].dt.floor(freq).rename("interval_start"),
            ]
        )
        .size()
        .rename("departures")
    )
    arrivals = (
        trips.groupby(
            [
                trips["end_station"].rename("station_code"),
                trips["end_time"].dt.floor(freq).rename("interval_start"),
            ]
        )
        .size()
        .rename("arrivals")
    )
    counts = pd.concat([departures, arrivals], axis=1).fillna(0).astype("int32").reset_index()
    counts["station_code"] = counts["station_code"].astype("str")
    counts["interval_start"] = counts["interval_start"].astype("datetime64[us, UTC]")
    return counts.sort_values(["station_code", "interval_start"], ignore_index=True)[COLUMNS]


def build_demand(
    trips: pd.DataFrame,
    *,
    first_month: str,
    last_month: str,
    tz: str,
    interval_minutes: int,
    max_trip_hours: int,
    network: str,
) -> DemandTable:
    """Count one network's trips and keep only the complete window."""
    window = complete_window(first_month, last_month, tz=tz, max_trip_hours=max_trip_hours)
    counts = count_events(trips[trips["network"] == network], interval_minutes=interval_minutes)
    inside = (counts["interval_start"] >= window.start) & (counts["interval_start"] < window.end)
    frame = counts[inside].reset_index(drop=True)
    validate_demand(frame, interval_minutes=interval_minutes, window=window)
    return DemandTable(
        frame=frame, window=window, interval_minutes=interval_minutes, network=network
    )


def validate_demand(frame: pd.DataFrame, *, interval_minutes: int, window: CompleteWindow) -> None:
    """Raise DemandContractError listing every rule of `demand/1` the table breaks."""
    missing = [column for column in COLUMNS if column not in frame.columns]
    if missing:
        raise DemandContractError(f"missing columns: {missing}")

    problems = []
    starts = frame["interval_start"]
    if str(getattr(starts.dt, "tz", None)) != "UTC":
        problems.append("interval_start must be a UTC timestamp")
    elif (starts.dt.floor(f"{interval_minutes}min") != starts).any():
        problems.append(f"interval_start not aligned to {interval_minutes} minutes")
    if frame.duplicated(["station_code", "interval_start"]).any():
        problems.append("duplicate (station_code, interval_start) rows")
    if ((frame["departures"] < 0) | (frame["arrivals"] < 0)).any():
        problems.append("negative counts")
    if ((frame["departures"] + frame["arrivals"]) == 0).any():
        problems.append("rows with no events (absent rows already mean zero)")
    if ((starts < window.start) | (starts >= window.end)).any():
        problems.append(f"rows outside the complete window [{window.start}, {window.end})")
    if problems:
        raise DemandContractError("; ".join(problems))


def write_demand(table: DemandTable, path: Path, *, provenance: dict[str, Any]) -> None:
    """Parquet, with the contract and its provenance in the file's own metadata."""
    validate_demand(table.frame, interval_minutes=table.interval_minutes, window=table.window)
    metadata = {
        "contract": CONTRACT,
        "interval_minutes": table.interval_minutes,
        "network": table.network,
        "window_start": table.window.start.isoformat(),
        "window_end": table.window.end.isoformat(),
        "provenance": provenance,
    }
    arrow = pa.Table.from_pandas(table.frame, preserve_index=False)
    arrow = arrow.replace_schema_metadata(
        {**(arrow.schema.metadata or {}), METADATA_KEY: json.dumps(metadata).encode()}
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(arrow, path, compression="zstd")


def read_demand_metadata(path: Path) -> dict[str, Any]:
    raw = pq.read_schema(path).metadata or {}
    return dict(json.loads(raw[METADATA_KEY]))
