"""Build the demand table for a range of months: download (if allowed), read, count, write.

This is what `habra trips build-demand` and `make demand` run. Trip-level rows exist only in
memory here; what is written is the aggregate table and the per-file reports.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pandas as pd

from habra import __version__
from habra.config import SystemConfig
from habra.trips.catalog import fetch_catalog
from habra.trips.demand import build_demand, month_range, write_demand
from habra.trips.download import SOURCE_RECORD, ensure_downloaded, month_folder
from habra.trips.ecobici_csv import FileReport, read_trips


class MissingMonthError(FileNotFoundError):
    """A month was asked for that is neither on disk nor (when online) in the catalog."""


def raw_trips_root(data_root: Path, system_id: str) -> Path:
    return data_root / "raw" / "trips" / system_id


def demand_path(data_root: Path, config: SystemConfig, first: str, last: str) -> Path:
    interval = f"{config.demand.interval_minutes}min"
    name = f"demand_{interval}_{first}_{last}.parquet"
    return data_root / "processed" / config.system_id / "demand" / name


def local_month_file(root: Path, month: str) -> Path:
    files = sorted(month_folder(root, month).glob("*.csv"))
    if len(files) != 1:
        raise MissingMonthError(
            f"expected one CSV in {month_folder(root, month)}, found {len(files)}"
        )
    return files[0]


def build_demand_table(
    config: SystemConfig,
    *,
    first: str,
    last: str,
    data_root: Path,
    client: httpx.Client | None,
    echo: Callable[[str], None] = print,
) -> Path:
    """Write the demand table for months [first, last]; offline when `client` is None."""
    history = config.trip_history
    if history is None:
        raise ValueError(f"{config.system_id} has no trip_history section")
    months = month_range(first, last)
    if months[0] < history.current_network_from:
        echo(f"note: the network was still being rolled out before {history.current_network_from}")
    root = raw_trips_root(data_root, config.system_id)

    if client is not None:
        catalog = {e.month: e for e in fetch_catalog(client, str(history.catalog_url))}
        absent = [month for month in months if month not in catalog]
        if absent:
            raise MissingMonthError(f"not published yet: {absent}")
        for month in months:
            ensure_downloaded(catalog[month], root, client)

    frames: list[pd.DataFrame] = []
    reports: list[FileReport] = []
    for month in months:
        trips, report = read_trips(
            local_month_file(root, month),
            month=month,
            max_trip_hours=history.max_trip_hours,
            max_quarantine_share=history.max_quarantine_share,
            min_arrivals_in_month_share=history.min_arrivals_in_month_share,
        )
        frames.append(trips)
        reports.append(report)
        quarantined = sum(report.quarantined.values())
        echo(
            f"{month}  {report.rows:>10,} rows  {report.valid_trips:>10,} trips  "
            f"{quarantined:>7,} quarantined  {report.file_name}"
        )

    table = build_demand(
        pd.concat(frames, ignore_index=True),
        first_month=months[0],
        last_month=months[-1],
        tz=config.timezone,
        interval_minutes=config.demand.interval_minutes,
        max_trip_hours=history.max_trip_hours,
        network=config.demand.network,
    )
    provenance = {
        "system_id": config.system_id,
        "months": months,
        "built_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "habra_version": __version__,
        "sources": [_source_record(root, month) for month in months],
    }
    out = demand_path(data_root, config, months[0], months[-1])
    write_demand(table, out, provenance=provenance)
    out.with_suffix(".report.json").write_text(
        json.dumps(
            {**provenance, "files": [r.model_dump(mode="json") for r in reports]},
            indent=2,
            ensure_ascii=False,
        )
        + "\n"
    )

    frame = table.frame
    echo(
        f"wrote {out}\n"
        f"  {len(frame):,} rows, {frame['station_code'].nunique()} stations, "
        f"{int(frame['departures'].sum()):,} departures, "
        f"{int(frame['arrivals'].sum()):,} arrivals\n"
        f"  complete window (UTC): {table.window.start} .. {table.window.end}"
    )
    return out


def _source_record(root: Path, month: str) -> dict[str, object]:
    record = month_folder(root, month) / SOURCE_RECORD
    if not record.exists():
        return {"month": month, "file": local_month_file(root, month).name, "sha256": None}
    return dict(json.loads(record.read_text()))
