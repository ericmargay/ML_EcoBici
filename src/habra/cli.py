"""Command line entry point: `habra --help`.

Commands are thin: they read options, build the objects, and call one function that a test can
call too.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from habra import __version__
from habra.config import data_dir, load_system
from habra.http import make_client

app = typer.Typer(no_args_is_help=True)


@app.callback()
def main() -> None:
    """¿Habrá bici? platform commands."""


@app.command()
def version() -> None:
    """Print the version."""
    typer.echo(__version__)


trips_app = typer.Typer(no_args_is_help=True, help="Trip history: catalog and demand table.")
app.add_typer(trips_app, name="trips")

SystemOption = Annotated[str, typer.Option(help="Folder name under systems/.")]
DataDirOption = Annotated[
    Path | None, typer.Option(help="Data root (default: $HABRA_DATA_DIR or ./data).")
]


@trips_app.command("catalog")
def trips_catalog(system: SystemOption = "ecobici_cdmx") -> None:
    """List the monthly trip files published by the system."""
    from habra.trips.catalog import fetch_catalog

    config = load_system(system)
    if config.trip_history is None:
        raise typer.BadParameter(f"{system} publishes no trip history")
    with make_client() as client:
        for entry in fetch_catalog(client, str(config.trip_history.catalog_url)):
            typer.echo(f"{entry.month}  {entry.url}")


@trips_app.command("build-demand")
def trips_build_demand(
    first: Annotated[str, typer.Option("--from", help="First month, YYYY-MM.")],
    last: Annotated[str, typer.Option("--to", help="Last month, YYYY-MM.")],
    system: SystemOption = "ecobici_cdmx",
    offline: Annotated[
        bool, typer.Option(help="Use only files already in the data folder.")
    ] = False,
    data_root: DataDirOption = None,
) -> None:
    """Download the months (unless --offline) and build the demand table."""
    from habra.trips.build import build_demand_table

    config = load_system(system)
    root = data_root or data_dir()
    if offline:
        build_demand_table(
            config, first=first, last=last, data_root=root, client=None, echo=typer.echo
        )
        return
    with make_client(timeout_seconds=120.0) as client:
        build_demand_table(
            config, first=first, last=last, data_root=root, client=client, echo=typer.echo
        )
