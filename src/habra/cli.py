"""Command line entry point: `habra --help`.

Commands are thin: they read options, build the objects, and call one function that a test can
call too.
"""

from __future__ import annotations

import typer

from habra import __version__

app = typer.Typer(no_args_is_help=True)


@app.callback()
def main() -> None:
    """¿Habrá bici? platform commands."""


@app.command()
def version() -> None:
    """Print the version."""
    typer.echo(__version__)
