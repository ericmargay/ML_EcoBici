"""Read one Ecobici monthly trip file into clean trips, without ever loading rider attributes.

Ecobici has published one CSV per month since February 2010. Over those years the column names,
date formats, encodings and line endings changed many times (docs/data/ecobici-trip-history.md
lists every variant). Two things never changed: the ORDER of the nine columns, and one row per
trip. So this module maps columns by position, checks each header name against the spellings
seen in the published files, and fails loudly on a spelling it has not seen before.

Privacy: the first two columns (the rider's gender and age) are never read from disk; `usecols`
skips them. The bike id is read only to tell the two fleets apart, and is then dropped.

Rows that cannot be trusted are not fixed by guessing: they are quarantined with a reason and
counted in the file's report. A file is rejected as a whole if its structure is broken, if too
many rows are quarantined, or if its arrivals do not fall in the month it is labelled with.
"""

from __future__ import annotations

import csv
import re
from collections import Counter
from collections.abc import Sequence
from datetime import datetime
from enum import StrEnum
from pathlib import Path

import pandas as pd
from pydantic import BaseModel, ConfigDict

LOCAL_TZ = "America/Mexico_City"


class HeaderError(ValueError):
    """The header does not match any layout seen in the published files."""


class FileRejectedError(ValueError):
    """The file was read, but it fails a whole-file quality rule."""


class Quarantine(StrEnum):
    """Why a row was set aside. The first rule that fails, in this order, is the one recorded."""

    MISSING_STATION = "missing_station"
    INVALID_STATION_CODE = "invalid_station_code"
    UNPARSEABLE_TIMESTAMP = "unparseable_timestamp"
    # A local time that happened twice (clocks went back) or never (clocks went forward).
    # Mexico City dropped daylight saving time after 30 October 2022.
    AMBIGUOUS_LOCAL_TIME = "ambiguous_local_time"
    NEGATIVE_DURATION = "negative_duration"
    IMPLAUSIBLE_DURATION = "implausible_duration"


# Position in the file -> (our name, header spellings seen in the published files, normalised).
COLUMNS: tuple[tuple[str, frozenset[str]], ...] = (
    ("rider_gender", frozenset({"genero_usuario"})),
    ("rider_age", frozenset({"edad_usuario"})),
    ("bike_id", frozenset({"bici"})),
    ("start_station", frozenset({"ciclo_estacion_retiro", "ce_retiro"})),
    ("start_date", frozenset({"fecha_retiro"})),
    ("start_time", frozenset({"hora_retiro"})),
    ("end_station", frozenset({"ciclo_estacion_arribo", "ciclo_estacionarribo", "ce_arribo"})),
    ("end_date", frozenset({"fecha_arribo"})),
    # June 2021 labels the arrival time "Hora_Retiro", a second time.
    ("end_time", frozenset({"hora_arribo", "hora_retiro"})),
)
# Extra columns after the ninth that have been published, and are ignored: a second bike id
# (2020-08) and the empty name left by a trailing comma (2019-03).
EXTRA_COLUMNS_SEEN = frozenset({"bikeid", ""})

# Everything except the rider's gender and age (positions 0 and 1).
READ_POSITIONS = (2, 3, 4, 5, 6, 7, 8)
READ_NAMES = [COLUMNS[position][0] for position in READ_POSITIONS]

TIMESTAMP_FORMATS = (
    "%d/%m/%Y %H:%M:%S",  # most files since 2016-08 (the hour may lack its leading zero)
    "%d/%m/%y %H:%M:%S",  # 2022-09: rows of the old fleet use two-digit years
    "%d/%m/%Y %I:%M:%S %p",  # 2016-12: a 12-hour clock
    "ISO8601",  # 2010-02 .. 2016-07: 2010-02-16 12:42:32.160000
)
MISSING_VALUES = frozenset({"", "null", "nan", "none", "na"})
STATION_CODE = r"\d{1,4}(?:-\d{1,4})?"
# The fleet introduced with the 2022 renewal carries 7-digit bike ids; the old one, 3 to 5 digits.
CURRENT_FLEET_BIKE_ID = r"\d{7}"

TRIP_COLUMNS = ["network", "start_station", "start_time", "end_station", "end_time"]


class FileReport(BaseModel):
    """What happened to one file. Stored next to the demand table it fed."""

    model_config = ConfigDict(frozen=True)

    month: str
    file_name: str
    rows: int
    valid_trips: int
    quarantined: dict[Quarantine, int]
    trips_by_network: dict[str, int]
    arrivals_in_file_month_share: float
    first_departure: datetime | None
    last_arrival: datetime | None


# ------------------------------------------------------------------ header


def normalise_header(name: str) -> str:
    """'"Fecha Arribo"' -> 'fecha_arribo'; 'Genero_usuario' -> 'genero_usuario'."""
    return name.strip().strip('"').strip().lower().replace(" ", "_")


def read_header(path: Path) -> list[str]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return next(csv.reader(stream), [])


def field_counts(path: Path) -> Counter[int]:
    """How many rows have how many comma-separated fields (header excluded, blank lines skipped).

    pandas does not complain about rows with extra fields when `usecols` is set, so the structure
    is checked here, on raw bytes, without interpreting any value. No published file quotes a
    comma inside a field; if one ever does, this check rejects the file and a person looks at it.
    """
    counts: Counter[int] = Counter()
    with path.open("rb") as stream:
        next(stream, None)
        for line in stream:
            if line.strip():
                counts[line.count(b",") + 1] += 1
    return counts


def check_header(header: Sequence[str]) -> None:
    """Raise HeaderError unless every column is where the published files have always had it."""
    names = [normalise_header(name) for name in header]
    if len(names) < len(COLUMNS):
        raise HeaderError(f"expected at least {len(COLUMNS)} columns, found {len(names)}: {header}")
    for position, (ours, spellings) in enumerate(COLUMNS):
        if names[position] not in spellings:
            raise HeaderError(
                f"column {position + 1} is {header[position]!r}, expected one of "
                f"{sorted(spellings)} for {ours}. A new layout? Add it to COLUMNS with a test."
            )
    unknown = [
        header[i] for i in range(len(COLUMNS), len(names)) if names[i] not in EXTRA_COLUMNS_SEEN
    ]
    if unknown:
        raise HeaderError(f"unexpected extra columns {unknown}")


# ------------------------------------------------------------------ values


def _clean(values: pd.Series) -> pd.Series:
    return values.fillna("").astype("str").str.strip().str.strip('"').str.strip()


def _pad_number(match: re.Match[str]) -> str:
    return match.group(0).zfill(3)


def classify_network(bike_id: pd.Series) -> pd.Series:
    """'current' for the fleet introduced in 2022, 'legacy' for the original one.

    In August and September 2022 both fleets appear in the same file, so this is decided per trip.
    """
    is_current = _clean(bike_id).str.fullmatch(CURRENT_FLEET_BIKE_ID)
    return pd.Series("legacy", index=bike_id.index, dtype="str").mask(is_current, "current")


def normalise_station_codes(raw: pd.Series, network: pd.Series) -> pd.Series:
    """Current-network codes are zero-padded to three digits per number, like GBFS short_name
    ('17' and '017' are the same station). Legacy codes are kept as published: the old network
    numbered its stations differently, so '17' there is not today's '017'."""
    codes = _clean(raw)
    pad = (network == "current") & codes.str.fullmatch(STATION_CODE)
    return codes.mask(pad, codes.str.replace(r"\d+", _pad_number, regex=True))


def parse_local_timestamps(date: pd.Series, time: pd.Series) -> pd.Series:
    """Naive local timestamps; NaT where no published format matches."""
    text = (_clean(date) + " " + _clean(time)).str.strip()
    parsed = pd.Series(pd.NaT, index=text.index, dtype="datetime64[us]")
    for fmt in TIMESTAMP_FORMATS:
        todo = parsed.isna() & (text != "")
        if not todo.any():
            break
        parsed[todo] = pd.to_datetime(text[todo], format=fmt, errors="coerce")
    return parsed


def local_to_utc(local: pd.Series, tz: str = LOCAL_TZ) -> pd.Series:
    """NaT where the local time is ambiguous or does not exist (daylight saving changes)."""
    utc: pd.Series = local.dt.tz_localize(tz, ambiguous="NaT", nonexistent="NaT").dt.tz_convert(
        "UTC"
    )
    return utc


# ------------------------------------------------------------------ the file


def read_trips(
    path: Path,
    *,
    month: str,
    max_trip_hours: int = 24,
    max_quarantine_share: float = 0.05,
    min_arrivals_in_month_share: float = 0.98,
) -> tuple[pd.DataFrame, FileReport]:
    """Clean trips of one monthly file (columns TRIP_COLUMNS, times in UTC) and its report."""
    header = read_header(path)
    check_header(header)
    wrong = {n: rows for n, rows in field_counts(path).items() if n != len(header)}
    if wrong:
        raise FileRejectedError(
            f"{path.name}: broken CSV structure: the header has {len(header)} fields, "
            f"but some rows have another count {{fields: rows}} = {wrong}"
        )
    try:
        raw = pd.read_csv(
            path,
            header=0,
            usecols=list(READ_POSITIONS),
            dtype=str,
            keep_default_na=False,
            na_filter=False,
            encoding="utf-8-sig",
            index_col=False,
            on_bad_lines="error",
            engine="c",
        )
    except pd.errors.ParserError as error:
        raise FileRejectedError(f"{path.name}: broken CSV structure: {error}") from error
    raw.columns = READ_NAMES

    network = classify_network(raw["bike_id"])
    start_code = _clean(raw["start_station"])
    end_code = _clean(raw["end_station"])
    start_local = parse_local_timestamps(raw["start_date"], raw["start_time"])
    end_local = parse_local_timestamps(raw["end_date"], raw["end_time"])
    start_utc = local_to_utc(start_local)
    end_utc = local_to_utc(end_local)
    duration = end_utc - start_utc

    reason = pd.Series(pd.NA, index=raw.index, dtype="object")

    def flag(mask: pd.Series, why: Quarantine) -> None:
        reason[reason.isna() & mask] = why

    is_missing = start_code.str.lower().isin(MISSING_VALUES) | end_code.str.lower().isin(
        MISSING_VALUES
    )
    flag(is_missing, Quarantine.MISSING_STATION)
    flag(
        ~(start_code.str.fullmatch(STATION_CODE) & end_code.str.fullmatch(STATION_CODE)),
        Quarantine.INVALID_STATION_CODE,
    )
    flag(start_local.isna() | end_local.isna(), Quarantine.UNPARSEABLE_TIMESTAMP)
    flag(start_utc.isna() | end_utc.isna(), Quarantine.AMBIGUOUS_LOCAL_TIME)
    flag(duration < pd.Timedelta(0), Quarantine.NEGATIVE_DURATION)
    flag(duration > pd.Timedelta(hours=max_trip_hours), Quarantine.IMPLAUSIBLE_DURATION)

    valid = reason.isna()
    trips = pd.DataFrame(
        {
            "network": network[valid],
            "start_station": normalise_station_codes(start_code[valid], network[valid]),
            "start_time": start_utc[valid],
            "end_station": normalise_station_codes(end_code[valid], network[valid]),
            "end_time": end_utc[valid],
        }
    ).reset_index(drop=True)

    report = _report(path, month, raw, trips, reason, end_local[valid])
    _check_file(report, max_quarantine_share, min_arrivals_in_month_share)
    return trips, report


def _report(
    path: Path,
    month: str,
    raw: pd.DataFrame,
    trips: pd.DataFrame,
    reason: pd.Series,
    valid_end_local: pd.Series,
) -> FileReport:
    year, month_number = (int(part) for part in month.split("-"))
    in_month = (valid_end_local.dt.year == year) & (valid_end_local.dt.month == month_number)
    has_trips = not trips.empty
    return FileReport(
        month=month,
        file_name=path.name,
        rows=len(raw),
        valid_trips=len(trips),
        quarantined={Quarantine(str(k)): int(v) for k, v in reason.value_counts().items()},
        trips_by_network={str(k): int(v) for k, v in trips["network"].value_counts().items()},
        arrivals_in_file_month_share=float(in_month.mean()) if has_trips else 0.0,
        first_departure=trips["start_time"].min().to_pydatetime() if has_trips else None,
        last_arrival=trips["end_time"].max().to_pydatetime() if has_trips else None,
    )


def _check_file(
    report: FileReport, max_quarantine_share: float, min_arrivals_in_month_share: float
) -> None:
    name = report.file_name
    if report.valid_trips == 0:
        raise FileRejectedError(f"{name}: no valid trips in {report.rows} rows")
    quarantined = sum(report.quarantined.values())
    if quarantined / report.rows > max_quarantine_share:
        raise FileRejectedError(
            f"{name}: {quarantined} of {report.rows} rows quarantined "
            f"(limit {max_quarantine_share:.0%}): {dict(report.quarantined)}"
        )
    if report.arrivals_in_file_month_share < min_arrivals_in_month_share:
        raise FileRejectedError(
            f"{name}: only {report.arrivals_in_file_month_share:.1%} of arrivals fall in "
            f"{report.month}; files are cut by arrival month, so the dates may be misread"
        )
