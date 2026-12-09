"""From clean trips to the demand table: departures and arrivals per station and interval."""

from __future__ import annotations

import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from habra.trips.demand import (
    DemandContractError,
    build_demand,
    complete_window,
    count_events,
    month_range,
    validate_demand,
)


def utc(text: str) -> pd.Timestamp:
    return pd.Timestamp(text, tz="UTC")


def trips_frame(rows: list[tuple[str, str, str, str, str]]) -> pd.DataFrame:
    """rows: (network, start_station, start_time_utc, end_station, end_time_utc)."""
    frame = pd.DataFrame(
        rows, columns=["network", "start_station", "start_time", "end_station", "end_time"]
    )
    for column in ("start_time", "end_time"):
        frame[column] = pd.to_datetime(frame[column], utc=True).astype("datetime64[us, UTC]")
    return frame


def test_events_fall_in_the_interval_that_contains_them() -> None:
    trips = trips_frame(
        [
            ("current", "001", "2026-11-15 10:04:59", "002", "2026-11-15 10:20:00"),
            ("current", "001", "2026-11-15 10:05:00", "001", "2026-11-15 10:09:00"),
        ]
    )
    demand = count_events(trips, interval_minutes=5)

    assert demand.to_dict("records") == [
        {
            "station_code": "001",
            "interval_start": utc("2026-11-15 10:00"),
            "departures": 1,
            "arrivals": 0,
        },
        {
            "station_code": "001",
            "interval_start": utc("2026-11-15 10:05"),
            "departures": 1,
            "arrivals": 1,
        },
        {
            "station_code": "002",
            "interval_start": utc("2026-11-15 10:20"),
            "departures": 0,
            "arrivals": 1,
        },
    ]


def test_month_range_is_inclusive_and_ordered() -> None:
    assert month_range("2026-08", "2026-11") == ["2026-08", "2026-09", "2026-10", "2026-11"]
    assert month_range("2025-12", "2026-01") == ["2025-12", "2026-01"]
    with pytest.raises(ValueError, match="after"):
        month_range("2026-11", "2026-08")


def test_complete_window_follows_local_months_and_the_longest_trip() -> None:
    window = complete_window("2026-08", "2026-11", tz="America/Mexico_City", max_trip_hours=24)

    # Files are cut by local arrival month; Mexico City is UTC-6.
    assert window.start == utc("2026-08-01 06:00")
    # A departure later than this could dock in December, whose file we did not load.
    assert window.end == utc("2026-11-30 06:00")


def test_build_keeps_one_network_and_only_the_complete_window() -> None:
    trips = trips_frame(
        [
            # inside the window
            ("current", "001", "2026-11-15 10:00", "002", "2026-11-15 10:10"),
            # left on 31 July (local time), docked on 1 August: only the arrival is inside
            ("current", "003", "2026-08-01 05:50", "004", "2026-08-01 06:10"),
            # departed in the last day: departures there are incomplete, so it is dropped
            ("current", "001", "2026-11-30 12:00", "002", "2026-11-30 12:10"),
            # the old network is not part of this table
            ("legacy", "17", "2026-11-15 10:00", "18", "2026-11-15 10:10"),
        ]
    )
    table = build_demand(
        trips,
        first_month="2026-08",
        last_month="2026-11",
        tz="America/Mexico_City",
        interval_minutes=5,
        max_trip_hours=24,
        network="current",
    )

    frame = table.frame
    assert set(frame["station_code"]) == {"001", "002", "004"}
    assert frame["departures"].sum() == 1
    assert frame["arrivals"].sum() == 2
    assert (frame["interval_start"] >= table.window.start).all()
    assert (frame["interval_start"] < table.window.end).all()
    validate_demand(frame, interval_minutes=5, window=table.window)


def _valid_frame() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "station_code": pd.Series(["001", "002"], dtype="str"),
            "interval_start": pd.Series(
                [utc("2026-11-15 10:00"), utc("2026-11-15 10:05")], dtype="datetime64[us, UTC]"
            ),
            "departures": pd.Series([1, 0], dtype="int32"),
            "arrivals": pd.Series([0, 2], dtype="int32"),
        }
    )


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (
            lambda f: f.assign(interval_start=f["interval_start"] + pd.Timedelta(minutes=1)),
            "aligned",
        ),
        (lambda f: pd.concat([f, f.iloc[[0]]]), "duplicate"),
        (lambda f: f.assign(departures=pd.Series([-1, 0], dtype="int32")), "negative"),
        (lambda f: f.assign(arrivals=pd.Series([0, 0], dtype="int32")), "no events"),
        (lambda f: f.drop(columns=["arrivals"]), "columns"),
        (lambda f: f.assign(interval_start=f["interval_start"] + pd.Timedelta(days=60)), "window"),
    ],
    ids=["misaligned", "duplicate", "negative", "empty-row", "missing-column", "outside-window"],
)
def test_the_contract_rejects_bad_tables(mutate: object, message: str) -> None:
    window = complete_window("2026-11", "2026-11", tz="America/Mexico_City", max_trip_hours=24)
    validate_demand(_valid_frame(), interval_minutes=5, window=window)

    bad = mutate(_valid_frame())  # type: ignore[operator]
    with pytest.raises(DemandContractError, match=message):
        validate_demand(bad, interval_minutes=5, window=window)


# Up to 30 days after 1 November: some trips fall after the window and must not count.
minutes_in_november = st.integers(min_value=0, max_value=30 * 24 * 60)


@settings(max_examples=50, deadline=None)
@given(
    st.lists(
        st.tuples(
            st.sampled_from(["001", "002", "266-267"]),
            minutes_in_november,
            st.integers(min_value=1, max_value=180),
            st.sampled_from(["001", "002", "266-267"]),
        ),
        min_size=1,
        max_size=40,
    )
)
def test_every_trip_in_the_window_is_counted_exactly_once(
    trips_spec: list[tuple[str, int, int, str]],
) -> None:
    start_of_month = utc("2026-11-01 06:00")  # local midnight, 1 November
    rows = []
    for start_station, offset, duration, end_station in trips_spec:
        start = start_of_month + pd.Timedelta(minutes=offset)
        end = start + pd.Timedelta(minutes=duration)
        rows.append(("current", start_station, str(start), end_station, str(end)))
    trips = trips_frame(rows)

    table = build_demand(
        trips,
        first_month="2026-11",
        last_month="2026-11",
        tz="America/Mexico_City",
        interval_minutes=5,
        max_trip_hours=24,
        network="current",
    )

    in_window = (trips["start_time"] >= table.window.start) & (
        trips["start_time"] < table.window.end
    )
    arrivals_in_window = (trips["end_time"] >= table.window.start) & (
        trips["end_time"] < table.window.end
    )
    assert table.frame["departures"].sum() == in_window.sum()
    assert table.frame["arrivals"].sum() == arrivals_in_window.sum()
