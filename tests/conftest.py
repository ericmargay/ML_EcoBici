"""Shared fixtures.

Tests never touch the network (pytest-socket enforces it, see pyproject.toml). Recorded responses
live in tests/fixtures/; see tests/fixtures/README.md for where each one came from.
"""

from __future__ import annotations

import codecs
from pathlib import Path

import pytest

from tests.helpers import TripCsvWriter

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def fixtures_dir() -> Path:
    return FIXTURES


@pytest.fixture
def write_trip_csv(tmp_path: Path) -> TripCsvWriter:
    """Write a trip file with exact control over the bytes: BOM, line endings, quoting.

    Fixture files on disk would be "fixed" by editors and pre-commit hooks (line endings, BOM),
    so the byte-level quirks are built here, explicitly.
    """

    def write(
        header: str,
        rows: list[str],
        *,
        name: str = "trips.csv",
        bom: bool = False,
        newline: str = "\n",
    ) -> Path:
        text = newline.join([header, *rows]) + newline
        path = tmp_path / name
        path.write_bytes((codecs.BOM_UTF8 if bom else b"") + text.encode("utf-8"))
        return path

    return write
