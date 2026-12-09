"""Plain helpers shared by tests (fixtures live in conftest.py)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

# Sentinel values for the rider columns. They must never appear in anything the loader returns.
RIDER_GENDER_SENTINEL = "SENTINEL-GENDER"
RIDER_AGE_SENTINEL = "SENTINEL-AGE"

TripCsvWriter = Callable[..., Path]


def trip_row(
    bike: str,
    start_station: str,
    start: str,
    end_station: str,
    end: str,
    *,
    sep: str = ",",
    quote: bool = False,
) -> str:
    """One trip line in the published column order; `start`/`end` are 'date,time' text."""
    start_date, start_time = start.split(",")
    end_date, end_time = end.split(",")
    values = [
        RIDER_GENDER_SENTINEL,
        RIDER_AGE_SENTINEL,
        bike,
        start_station,
        start_date,
        start_time,
        end_station,
        end_date,
        end_time,
    ]
    if quote:
        values = [f'"{v}"' for v in values]
    return sep.join(values)
