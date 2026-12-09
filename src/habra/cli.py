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


# ---------------------------------------------------------------- live feeds

gbfs_app = typer.Typer(no_args_is_help=True, help="Live GBFS feeds: discovery and the collector.")
app.add_typer(gbfs_app, name="gbfs")


@gbfs_app.command("discover")
def gbfs_discover(system: SystemOption = "ecobici_cdmx") -> None:
    """Compare the feed URLs pinned in system.yaml with the live discovery file."""
    from habra.gbfs.models import DiscoveryFeed
    from habra.http import send, with_retries

    config = load_system(system)
    with make_client() as client:
        response = with_retries(lambda: send(client, "GET", str(config.gbfs.discovery_url)))
    live = DiscoveryFeed.model_validate_json(response.content).feed_urls(config.gbfs.language)
    changed = False
    for name, schedule in config.gbfs.feeds.items():
        same = live.get(name) == str(schedule.url)
        changed |= not same
        typer.echo(f"{'ok' if same else 'CHANGED':8} {name:20} {live.get(name, '(not published)')}")
    for name in sorted(set(live) - set(config.gbfs.feeds)):
        typer.echo(f"{'unused':8} {name:20} {live[name]}")
    if changed:
        raise typer.Exit(code=1)


@gbfs_app.command("collect")
def gbfs_collect(
    system: SystemOption = "ecobici_cdmx",
    once: Annotated[
        bool, typer.Option(help="Fetch the feeds due this minute and exit (for a scheduler).")
    ] = False,
    data_root: DataDirOption = None,
) -> None:
    """Record the live feeds: raw snapshots under raw/, validated ones under published/."""
    import signal
    import threading
    from datetime import UTC, datetime

    from habra.gbfs.collector import Collector, run_loop
    from habra.io.blobs import LocalBlobStore
    from habra.io.messaging import LocalPublisher
    from habra.logs import configure_logging

    configure_logging()
    config = load_system(system)
    root = data_root or data_dir()
    with make_client(timeout_seconds=20.0) as client:
        collector = Collector(
            config, client, LocalBlobStore(root), LocalPublisher(root / "published")
        )
        if once:
            results = collector.poll(collector.due_feeds(datetime.now(UTC)))
            if not all(result.ok for result in results):
                raise typer.Exit(code=1)
            return
        stop = threading.Event()
        signal.signal(signal.SIGTERM, lambda *_: stop.set())
        signal.signal(signal.SIGINT, lambda *_: stop.set())
        run_loop(collector, sleep=stop.wait, should_stop=stop.is_set)


# ---------------------------------------------------------------- preview site

web_app = typer.Typer(no_args_is_help=True, help="The preview site: its static data.")
app.add_typer(web_app, name="web")


@web_app.command("export")
def web_export(
    first: Annotated[str, typer.Option("--from", help="First month of the demand table, YYYY-MM.")],
    last: Annotated[str, typer.Option("--to", help="Last month of the demand table, YYYY-MM.")],
    out: Annotated[Path, typer.Option(help="Folder the site serves its data from.")] = Path(
        "web/public/data"
    ),
    system: SystemOption = "ecobici_cdmx",
    data_root: DataDirOption = None,
) -> None:
    """Summarise the demand table into the files the site reads (system.json, profiles.json)."""
    from habra.trips.build import demand_path
    from habra.web.export import export_site_data

    config = load_system(system)
    demand_file = demand_path(data_root or data_dir(), config, first, last)
    typer.echo(export_site_data(config, demand_file=demand_file, out_dir=out))
