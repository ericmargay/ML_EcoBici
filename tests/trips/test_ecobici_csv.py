"""The Ecobici trip-file reader: every quirk seen in the 2010-2026 files, and the privacy rule.

Header strings below are copied from the published files (see docs/data/ecobici-trip-history.md).
Row values are synthetic.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from habra.trips.ecobici_csv import (
    FileRejectedError,
    HeaderError,
    Quarantine,
    check_header,
    read_trips,
)
from tests.helpers import RIDER_AGE_SENTINEL, RIDER_GENDER_SENTINEL, TripCsvWriter, trip_row

H_2010 = (
    "Genero_Usuario,Edad_Usuario,Bici,Ciclo_Estacion_Retiro,Fecha_Retiro,Hora_Retiro,"
    "Ciclo_Estacion_Arribo,Fecha_Arribo,Hora_Arribo"
)
H_2019_03 = H_2010 + ","
H_2020_08 = H_2010 + ",BikeID"
H_2021_03 = (
    "Genero_Usuario,Edad_Usuario,Bici,Ciclo_Estacion_Retiro,Fecha_Retiro,Hora_Retiro,"
    "Ciclo_EstacionArribo,Fecha Arribo,Hora Arribo"
)
H_2021_06 = (
    "Genero_Usuario,Edad_Usuario,Bici,Ciclo_Estacion_Retiro,Fecha_Retiro,Hora_Retiro,"
    "Ciclo_EstacionArribo,Fecha Arribo,Hora_Retiro"
)
H_2022_09 = (
    "Genero_usuario,Edad_usuario,Bici,CE_retiro,Fecha_retiro,Hora_retiro,CE_arribo,"
    "Fecha_arribo,Hora_arribo"
)
H_2022_10 = (
    "Genero_Usuario,Edad_Usuario,Bici,Ciclo_Estacion_Retiro,Fecha_Retiro,Hora_Retiro,"
    'Ciclo_EstacionArribo,"Fecha Arribo",Hora_Arribo'
)
H_2024_08 = (
    '"Genero_Usuario","Edad_Usuario","Bici","Ciclo_Estacion_Retiro","Fecha_Retiro",'
    '"Hora_Retiro","Ciclo_EstacionArribo","Fecha_Arribo","Hora_Arribo"'
)
H_2026 = (
    "Genero_Usuario,Edad_Usuario,Bici,Ciclo_Estacion_Retiro,Fecha_Retiro,Hora_Retiro,"
    "Ciclo_EstacionArribo,Fecha_Arribo,Hora_Arribo"
)

NEW_BIKE = "6219281"  # the fleet introduced in 2022 has 7-digit ids
OLD_BIKE = "9190"

RELAXED: dict[str, Any] = {"max_quarantine_share": 1.0}


def utc(text: str) -> pd.Timestamp:
    return pd.Timestamp(text, tz="UTC")


# ------------------------------------------------------------------ headers


@pytest.mark.parametrize(
    "header",
    [H_2010, H_2019_03, H_2020_08, H_2021_03, H_2021_06, H_2022_09, H_2022_10, H_2024_08, H_2026],
    ids=[
        "2010",
        "2019-03",
        "2020-08",
        "2021-03",
        "2021-06",
        "2022-09",
        "2022-10",
        "2024-08",
        "2026",
    ],
)
def test_every_published_header_is_accepted(header: str) -> None:
    import csv

    check_header(next(csv.reader([header])))


def test_an_unseen_header_fails_loudly_and_says_where() -> None:
    header = H_2026.replace("Fecha_Retiro", "Fecha_Inicio").split(",")
    with pytest.raises(HeaderError, match=r"column 5 .*Fecha_Inicio.*fecha_retiro"):
        check_header(header)


def test_an_unknown_extra_column_fails_loudly() -> None:
    with pytest.raises(HeaderError, match="Clima"):
        check_header([*H_2026.split(","), "Clima"])


def test_a_short_header_fails_loudly() -> None:
    with pytest.raises(HeaderError, match="9 columns"):
        check_header(H_2026.split(",")[:8])


# ------------------------------------------------------------------ privacy


def test_rider_columns_are_never_read_from_disk(
    write_trip_csv: TripCsvWriter, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: dict[str, Any] = {}
    real_read_csv = pd.read_csv

    def spy(*args: Any, **kwargs: Any) -> Any:
        seen.update(kwargs)
        return real_read_csv(*args, **kwargs)

    monkeypatch.setattr(pd, "read_csv", spy)
    path = write_trip_csv(
        H_2026, [trip_row(NEW_BIKE, "387", "15/11/2026,10:00:00", "438", "15/11/2026,10:12:00")]
    )
    trips, _ = read_trips(path, month="2026-11")

    assert 0 not in seen["usecols"]
    assert 1 not in seen["usecols"]
    assert not {"rider_gender", "rider_age", "bike_id"} & set(trips.columns)
    as_text = trips.astype(str).to_numpy().ravel().tolist()
    assert not any(RIDER_GENDER_SENTINEL in v or RIDER_AGE_SENTINEL in v for v in as_text)


# ------------------------------------------------------------------ formats


def test_newest_format_local_time_becomes_utc(write_trip_csv: TripCsvWriter) -> None:
    # Files are cut by arrival month: this trip left on 31 Oct and docked on 1 Nov.
    path = write_trip_csv(
        H_2026, [trip_row(NEW_BIKE, "387", "31/10/2026,23:52:44", "438", "01/11/2026,00:00:02")]
    )
    trips, report = read_trips(path, month="2026-11")

    row = trips.iloc[0]
    assert row["network"] == "current"
    assert row["start_station"] == "387"
    assert row["end_station"] == "438"
    # Mexico City has had no daylight saving time since October 2022: always UTC-6.
    assert row["start_time"] == utc("2026-11-01 05:52:44")
    assert row["end_time"] == utc("2026-11-01 06:00:02")
    assert report.valid_trips == 1
    assert report.arrivals_in_file_month_share == 1.0


def test_iso_dates_with_microseconds_from_the_first_years(write_trip_csv: TripCsvWriter) -> None:
    path = write_trip_csv(
        H_2010,
        [trip_row("0069", "85", "2010-02-16,12:42:32.160000", "85", "2010-02-16,12:45:37")],
    )
    trips, _ = read_trips(path, month="2010-02")

    assert trips.iloc[0]["network"] == "legacy"
    assert trips.iloc[0]["start_time"] == utc("2010-02-16 18:42:32.160000")
    assert trips.iloc[0]["end_time"] == utc("2010-02-16 18:45:37")


def test_twelve_hour_clock_of_december_2016(write_trip_csv: TripCsvWriter) -> None:
    path = write_trip_csv(
        H_2010,
        [
            trip_row("3340", "24", "01/12/2016,12:00:07 AM", "123", "01/12/2016,12:14:48 AM"),
            trip_row("3341", "24", "01/12/2016,12:30:00 PM", "123", "01/12/2016,01:05:00 PM"),
        ],
        newline="\r\n",
    )
    trips, _ = read_trips(path, month="2016-12")

    # December 2016 was standard time, UTC-6. 12 AM is midnight; 12 PM is noon.
    assert trips["start_time"].tolist() == [utc("2016-12-01 06:00:07"), utc("2016-12-01 18:30:00")]
    assert trips["end_time"].tolist() == [utc("2016-12-01 06:14:48"), utc("2016-12-01 19:05:00")]


def test_two_digit_years_and_mixed_fleets_of_september_2022(write_trip_csv: TripCsvWriter) -> None:
    path = write_trip_csv(
        H_2022_09,
        [
            trip_row("13013", "328", "30/09/22,07:31:24", "98", "30/09/22,07:50:00"),
            trip_row(NEW_BIKE, "072", "12/09/2022,22:19:21", "300", "12/09/2022,22:33:50"),
        ],
    )
    trips, report = read_trips(path, month="2022-09")

    # September 2022 still had daylight saving time: UTC-5.
    assert trips["start_time"].tolist() == [utc("2022-09-30 12:31:24"), utc("2022-09-13 03:19:21")]
    assert trips["network"].tolist() == ["legacy", "current"]
    assert report.trips_by_network == {"current": 1, "legacy": 1}


def test_hours_without_leading_zero(write_trip_csv: TripCsvWriter) -> None:
    path = write_trip_csv(
        H_2021_03, [trip_row("10427", "390", "01/03/2021,8:04:49", "315", "01/03/2021,8:12:03")]
    )
    trips, _ = read_trips(path, month="2021-03")

    assert trips.iloc[0]["start_time"] == utc("2021-03-01 14:04:49")


def test_byte_order_mark_and_doubled_carriage_returns_of_december_2020(
    write_trip_csv: TripCsvWriter,
) -> None:
    rows = [
        trip_row("10849", "430", "30/11/2020,23:45:01", "166", "01/12/2020,00:27:25"),
        trip_row("9943", "122", "01/12/2020,05:55:41", "326", "01/12/2020,06:21:13"),
    ]
    path = write_trip_csv(H_2010, rows, bom=True, newline="\r\r\n")
    trips, report = read_trips(path, month="2020-12")

    assert report.rows == 2
    assert len(trips) == 2


def test_fully_quoted_fields_of_august_2024(write_trip_csv: TripCsvWriter) -> None:
    row = trip_row(NEW_BIKE, "017", "31/07/2024,23:53:06", "061", "01/08/2024,00:00:00", quote=True)
    path = write_trip_csv(H_2024_08, [row], newline="\r\n")
    trips, _ = read_trips(path, month="2024-08")

    assert trips.iloc[0]["start_station"] == "017"
    assert trips.iloc[0]["end_station"] == "061"


def test_trailing_comma_and_extra_bike_id_column(write_trip_csv: TripCsvWriter) -> None:
    trailing = write_trip_csv(
        H_2019_03,
        [trip_row("8861", "143", "01/03/2019,00:00:54", "68", "01/03/2019,00:13:55") + ","],
        name="2019-03.csv",
    )
    extra = write_trip_csv(
        H_2020_08,
        [trip_row("4160", "465", "01/08/2020,6:08:43", "463", "01/08/2020,6:14:31") + ",4458"],
        name="2020-08.csv",
    )
    assert len(read_trips(trailing, month="2019-03")[0]) == 1
    assert len(read_trips(extra, month="2020-08")[0]) == 1


def test_arrival_time_labelled_hora_retiro_in_june_2021(write_trip_csv: TripCsvWriter) -> None:
    path = write_trip_csv(
        H_2021_06,
        [trip_row("10961", "141", "31/05/2021,23:52:15", "56", "01/06/2021,00:02:24")],
        bom=True,
        newline="\r\n",
    )
    trips, _ = read_trips(path, month="2021-06")

    assert trips.iloc[0]["end_time"] == utc("2021-06-01 05:02:24")


def test_a_structurally_broken_row_rejects_the_file(write_trip_csv: TripCsvWriter) -> None:
    good = trip_row(NEW_BIKE, "387", "15/11/2026,10:00:00", "438", "15/11/2026,10:12:00")
    path = write_trip_csv(H_2026, [good, good + ",unexpected,fields"])
    with pytest.raises(FileRejectedError, match="structure"):
        read_trips(path, month="2026-11")


# ------------------------------------------------------------------ station codes


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("387", "387"), ("017", "017"), ("17", "017"), ("266-267", "266-267"), ("7-8", "007-008")],
)
def test_current_network_codes_are_padded_like_gbfs_short_names(
    write_trip_csv: TripCsvWriter, raw: str, expected: str
) -> None:
    path = write_trip_csv(
        H_2026, [trip_row(NEW_BIKE, raw, "15/11/2026,10:00:00", raw, "15/11/2026,10:12:00")]
    )
    trips, _ = read_trips(path, month="2026-11")

    assert trips.iloc[0]["start_station"] == expected
    assert trips.iloc[0]["end_station"] == expected


def test_legacy_codes_are_kept_as_published(write_trip_csv: TripCsvWriter) -> None:
    # The old network numbered stations 1..~480; those numbers are not today's stations.
    path = write_trip_csv(
        H_2010, [trip_row(OLD_BIKE, "17", "01/07/2022,07:45:41", "295", "01/07/2022,07:48:33")]
    )
    trips, _ = read_trips(path, month="2022-07")

    assert trips.iloc[0]["start_station"] == "17"


# ------------------------------------------------------------------ quarantine


def test_bad_rows_are_quarantined_with_a_reason(write_trip_csv: TripCsvWriter) -> None:
    rows = [
        trip_row(NEW_BIKE, "387", "15/11/2026,10:00:00", "438", "15/11/2026,10:12:00"),  # valid
        trip_row(NEW_BIKE, "NULL", "15/11/2026,10:00:00", "438", "15/11/2026,10:12:00"),
        trip_row(NEW_BIKE, "", "15/11/2026,10:00:00", "438", "15/11/2026,10:12:00"),
        trip_row(
            NEW_BIKE, "Tag ID defectuosa", "15/11/2026,10:00:00", "438", "15/11/2026,10:12:00"
        ),
        trip_row(NEW_BIKE, "387", "15/11/2026,25:00:00", "438", "15/11/2026,10:12:00"),
        trip_row(NEW_BIKE, "387", "15/11/2026,10:12:00", "438", "15/11/2026,10:00:00"),
        trip_row(NEW_BIKE, "387", "10/11/2026,10:00:00", "438", "15/11/2026,10:00:00"),
    ]
    trips, report = read_trips(write_trip_csv(H_2026, rows), month="2026-11", **RELAXED)

    assert len(trips) == 1
    assert report.rows == 7
    assert report.quarantined == {
        Quarantine.MISSING_STATION: 2,
        Quarantine.INVALID_STATION_CODE: 1,
        Quarantine.UNPARSEABLE_TIMESTAMP: 1,
        Quarantine.NEGATIVE_DURATION: 1,
        Quarantine.IMPLAUSIBLE_DURATION: 1,
    }


def test_a_trip_of_exactly_the_maximum_duration_is_kept(write_trip_csv: TripCsvWriter) -> None:
    row = trip_row(NEW_BIKE, "387", "14/11/2026,10:00:00", "438", "15/11/2026,10:00:00")
    trips, _ = read_trips(write_trip_csv(H_2026, [row]), month="2026-11", max_trip_hours=24)

    assert len(trips) == 1


def test_daylight_saving_gaps_and_repeats_are_quarantined(write_trip_csv: TripCsvWriter) -> None:
    rows = [
        # 30 Oct 2022: clocks went back from 02:00 to 01:00, so 01:30 happened twice.
        trip_row(NEW_BIKE, "001", "30/10/2022,01:30:00", "002", "30/10/2022,02:10:00"),
        # 3 Apr 2022: clocks jumped from 02:00 to 03:00, so 02:30 never happened.
        trip_row(OLD_BIKE, "10", "03/04/2022,02:30:00", "20", "03/04/2022,03:10:00"),
        trip_row(NEW_BIKE, "001", "30/10/2022,12:00:00", "002", "30/10/2022,12:10:00"),
    ]
    trips, report = read_trips(write_trip_csv(H_2022_10, rows), month="2022-10", **RELAXED)

    assert len(trips) == 1
    assert report.quarantined == {Quarantine.AMBIGUOUS_LOCAL_TIME: 2}


def test_too_many_quarantined_rows_reject_the_file(write_trip_csv: TripCsvWriter) -> None:
    rows = [
        trip_row(NEW_BIKE, "387", "15/11/2026,10:00:00", "438", "15/11/2026,10:12:00"),
        trip_row(NEW_BIKE, "NULL", "15/11/2026,10:00:00", "438", "15/11/2026,10:12:00"),
    ]
    with pytest.raises(FileRejectedError, match="quarantined"):
        read_trips(write_trip_csv(H_2026, rows), month="2026-11", max_quarantine_share=0.05)


def test_a_file_whose_arrivals_are_not_in_its_month_is_rejected(
    write_trip_csv: TripCsvWriter,
) -> None:
    # What a day/month swap would look like: every arrival lands outside the labelled month.
    row = trip_row(NEW_BIKE, "387", "11/03/2026,10:00:00", "438", "11/03/2026,10:12:00")
    with pytest.raises(FileRejectedError, match="arrivals"):
        read_trips(write_trip_csv(H_2026, [row]), month="2026-11")


def test_report_round_trips_as_json(write_trip_csv: TripCsvWriter, tmp_path: Path) -> None:
    row = trip_row(NEW_BIKE, "387", "15/11/2026,10:00:00", "438", "15/11/2026,10:12:00")
    _, report = read_trips(write_trip_csv(H_2026, [row]), month="2026-11")

    again = type(report).model_validate_json(report.model_dump_json())
    assert again == report
