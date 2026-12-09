"""End to end, offline: one command turns a month of trip files into the demand table."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest
from typer.testing import CliRunner

from habra.cli import app
from habra.trips.demand import CONTRACT, read_demand_metadata
from tests.helpers import trip_row

SYSTEMS = Path(__file__).parents[1] / "systems"
HEADER = (
    "Genero_Usuario,Edad_Usuario,Bici,Ciclo_Estacion_Retiro,Fecha_Retiro,Hora_Retiro,"
    "Ciclo_EstacionArribo,Fecha_Arribo,Hora_Arribo"
)


def test_build_demand_offline_writes_the_table_and_its_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HABRA_SYSTEMS_DIR", str(SYSTEMS))
    month = tmp_path / "raw" / "trips" / "ecobici_cdmx" / "month=2026-11"
    month.mkdir(parents=True)
    rows = [
        trip_row("6219281", "387", "31/10/2026,23:52:44", "438", "01/11/2026,00:00:02"),
        trip_row("6219282", "17", "15/11/2026,08:01:00", "266-267", "15/11/2026,08:20:00"),
        trip_row("6219283", "017", "15/11/2026,08:03:00", "387", "15/11/2026,08:30:00"),
    ]
    (month / "public_data_web_2026-11.csv").write_text("\n".join([HEADER, *rows]) + "\n")

    result = CliRunner().invoke(
        app,
        [
            "trips",
            "build-demand",
            "--from",
            "2026-11",
            "--to",
            "2026-11",
            "--offline",
            "--data-root",
            str(tmp_path),
        ],
    )

    assert result.exit_code == 0, result.output
    table_path = tmp_path / "processed/ecobici_cdmx/demand/demand_5min_2026-11_2026-11.parquet"
    table = pd.read_parquet(table_path)
    # Station 017 left twice in the 08:00-08:05 interval (UTC 14:00); "17" was padded to "017".
    row = table[(table["station_code"] == "017")].iloc[0]
    assert row["departures"] == 2
    assert row["interval_start"] == pd.Timestamp("2026-11-15 14:00", tz="UTC")
    # The 31 October departure is outside the November window; its arrival is inside.
    assert table["departures"].sum() == 2
    assert table["arrivals"].sum() == 3
    metadata = read_demand_metadata(table_path)
    assert metadata["contract"] == CONTRACT
    assert metadata["provenance"]["months"] == ["2026-11"]
    assert (table_path.with_suffix(".report.json")).exists()


def test_a_missing_month_is_a_clear_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HABRA_SYSTEMS_DIR", str(SYSTEMS))
    result = CliRunner().invoke(
        app,
        [
            "trips",
            "build-demand",
            "--from",
            "2026-11",
            "--to",
            "2026-11",
            "--offline",
            "--data-root",
            str(tmp_path),
        ],
    )
    assert result.exit_code != 0
    assert "month=2026-11" in str(result.exception)
