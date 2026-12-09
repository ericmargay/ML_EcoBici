"""The package itself."""

from __future__ import annotations

import tomllib
from pathlib import Path

from typer.testing import CliRunner

import habra
from habra.cli import app


def test_version_matches_pyproject() -> None:
    pyproject = tomllib.loads((Path(__file__).parents[1] / "pyproject.toml").read_text())
    assert habra.__version__ == pyproject["project"]["version"]


def test_the_cli_reports_its_version() -> None:
    result = CliRunner().invoke(app, ["version"])
    assert result.exit_code == 0
    assert result.output.strip() == habra.__version__
