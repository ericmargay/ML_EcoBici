"""Static data for the preview site (ADR 0006).

Two small JSON documents, written to web/public/data/ and served as they are.

`site_system/1` (system.json): what the page needs to know about the system. Its name and time
zone, the two GBFS feed URLs the browser reads, how often it may read them, and the credits.

`station_profiles/1` (profiles.json): each station's typical day, from the demand table. For a
station, a day type and a local hour, the value is the mean number of departures (or arrivals)
in that hour, over every local day of that type inside the table's complete window.

    weekday   Monday to Friday, in the system's local time
    weekend   Saturday and Sunday

An hour with no rows in the sparse demand table counts as zero. Public holidays are not
separated from ordinary days. Values are rounded to two decimals.

Nothing here is a forecast, and nothing here is a row per trip: the profiles are averages over
months.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd

from habra.config import SystemConfig
from habra.http import PROJECT_URL
from habra.trips.demand import CONTRACT as DEMAND_CONTRACT
from habra.trips.demand import read_demand_metadata

SITE_SYSTEM_CONTRACT = "site_system/1"
PROFILES_CONTRACT = "station_profiles/1"
# The site reads the live feed from each visitor's browser: at most once a minute per tab.
STATUS_REFRESH_SECONDS = 60
DAY_TYPES = ("weekday", "weekend")
SERIES = ("departures", "arrivals")
HOURS = 24


def _iso_z(moment: datetime | pd.Timestamp) -> str:
    return pd.Timestamp(moment).tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")


def site_system(config: SystemConfig) -> dict[str, Any]:
    """The `site_system/1` document for one system."""
    feeds = config.gbfs.feeds
    if "station_information" not in feeds:
        raise ValueError(f"{config.system_id}: the site needs the station_information feed")
    return {
        "contract": SITE_SYSTEM_CONTRACT,
        "system_id": config.system_id,
        "name": config.name,
        "city": config.city,
        "timezone": config.timezone,
        "gbfs": {
            "language": config.gbfs.language,
            "station_information_url": str(feeds["station_information"].url),
            "station_status_url": str(feeds["station_status"].url),
            "status_refresh_seconds": STATUS_REFRESH_SECONDS,
        },
        "attribution": [
            {"source": credit.source, "url": str(credit.url), "licence": credit.licence}
            for credit in config.attribution
        ],
        "repository_url": PROJECT_URL,
    }


def station_profiles(
    frame: pd.DataFrame,
    *,
    system_id: str,
    tz: str,
    window_start: pd.Timestamp,
    window_end: pd.Timestamp,
    months: list[str],
    interval_minutes: int,
    generated_at: datetime,
) -> dict[str, Any]:
    """The `station_profiles/1` document for a `demand/1` frame and its complete window."""
    start_local = window_start.tz_convert(tz)
    end_local = window_end.tz_convert(tz)
    for edge, moment in (("start", start_local), ("end", end_local)):
        if moment != moment.normalize():
            raise ValueError(f"the window's {edge} ({moment}) is not a local midnight in {tz}")
    days = pd.date_range(
        start_local.tz_localize(None), end_local.tz_localize(None), freq="D", inclusive="left"
    )
    weekend_days = int((days.day_of_week >= 5).sum())
    day_counts = {"weekday": len(days) - weekend_days, "weekend": weekend_days}

    starts = frame["interval_start"]
    if ((starts < window_start) | (starts >= window_end)).any():
        raise ValueError("the demand table has rows outside its complete window")
    local = starts.dt.tz_convert(tz)
    keyed = pd.DataFrame(
        {
            "station_code": frame["station_code"].astype("str"),
            "day_type": pd.Series("weekday", index=frame.index, dtype="str").mask(
                local.dt.day_of_week >= 5, "weekend"
            ),
            "hour": local.dt.hour,
            "departures": frame["departures"],
            "arrivals": frame["arrivals"],
        }
    )
    codes = sorted(keyed["station_code"].unique())
    every_cell = pd.MultiIndex.from_product(
        [codes, DAY_TYPES, range(HOURS)], names=["station_code", "day_type", "hour"]
    )
    totals = (
        keyed.groupby(["station_code", "day_type", "hour"])[list(SERIES)]
        .sum()
        .reindex(every_cell, fill_value=0)
    )

    stations: dict[str, dict[str, dict[str, list[int | float]]]] = {code: {} for code in codes}
    for series in SERIES:
        # Shape: station x day type x hour, in the order of `every_cell`.
        cube = totals[series].to_numpy(dtype="float64").reshape(len(codes), len(DAY_TYPES), HOURS)
        for station_index, code in enumerate(codes):
            stations[code][series] = {
                day_type: [
                    _compact(total / day_counts[day_type]) if day_counts[day_type] else 0
                    for total in cube[station_index, type_index]
                ]
                for type_index, day_type in enumerate(DAY_TYPES)
            }

    return {
        "contract": PROFILES_CONTRACT,
        "system_id": system_id,
        "timezone": tz,
        "generated_at": _iso_z(generated_at),
        "source": {
            "demand_contract": DEMAND_CONTRACT,
            "months": list(months),
            "window_start": _iso_z(window_start),
            "window_end": _iso_z(window_end),
            "interval_minutes": interval_minutes,
        },
        "unit": "mean trips per hour",
        "day_types": {day_type: {"days": day_counts[day_type]} for day_type in DAY_TYPES},
        "stations": stations,
    }


def _compact(value: float) -> int | float:
    """Two decimals, and whole numbers as integers: 2 rather than 2.0 keeps the file small."""
    rounded = round(float(value), 2)
    return int(rounded) if rounded.is_integer() else rounded


def write_site_data(
    out_dir: Path, system: dict[str, Any], profiles: dict[str, Any]
) -> tuple[Path, Path]:
    """Write system.json (readable) and profiles.json (compact) into `out_dir`."""
    out_dir.mkdir(parents=True, exist_ok=True)
    system_path = out_dir / "system.json"
    profiles_path = out_dir / "profiles.json"
    system_path.write_text(
        json.dumps(system, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    profiles_path.write_text(
        json.dumps(profiles, separators=(",", ":"), ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return system_path, profiles_path


def export_site_data(config: SystemConfig, *, demand_file: Path, out_dir: Path) -> str:
    """Read a demand table, write both documents, and return a one-paragraph summary."""
    metadata = read_demand_metadata(demand_file)
    if metadata["contract"] != DEMAND_CONTRACT:
        raise ValueError(f"{demand_file} is {metadata['contract']}, expected {DEMAND_CONTRACT}")
    if metadata["network"] != config.demand.network:
        raise ValueError(
            f"{demand_file} holds the {metadata['network']!r} network; "
            f"the site shows the {config.demand.network!r} network"
        )
    profiles = station_profiles(
        pd.read_parquet(demand_file),
        system_id=config.system_id,
        tz=config.timezone,
        window_start=pd.Timestamp(metadata["window_start"]),
        window_end=pd.Timestamp(metadata["window_end"]),
        months=list(metadata["provenance"]["months"]),
        interval_minutes=int(metadata["interval_minutes"]),
        generated_at=datetime.now(UTC),
    )
    system_path, profiles_path = write_site_data(out_dir, site_system(config), profiles)
    days = profiles["day_types"]
    return (
        f"wrote {system_path} ({system_path.stat().st_size:,} bytes)\n"
        f"wrote {profiles_path} ({profiles_path.stat().st_size:,} bytes)\n"
        f"  {len(profiles['stations'])} stations, {days['weekday']['days']} weekdays and "
        f"{days['weekend']['days']} weekend days, months {profiles['source']['months']}"
    )
