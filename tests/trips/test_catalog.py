"""Parsing the list of monthly files from the open-data page."""

from __future__ import annotations

import pytest

from habra.trips.catalog import CatalogEntry, CatalogError, parse_catalog

BASE = "https://ecobici.cdmx.gob.mx/datos-abiertos/"

# Same structure as the real page: a list of links whose text is the month.
PAGE = """
<html><body>
<h2>Accede a la información histórica de viajes en formato .CSV</h2>
<ul>
  <li><a href="/wp-content/uploads/2026/12/public_data_web_2026-11.csv"
         target="_blank">2026-11</a></li>
  <li><a href="/wp-content/uploads/2026/09/public_data_web_2026-08_2.csv">2026-08</a></li>
  <li><a href="/wp-content/uploads/2022/06/2010-02-feb.csv">2010-02</a></li>
  <li><a href="/aviso-privacidad/">Aviso de privacidad</a></li>
</ul>
</body></html>
"""


def test_links_become_months_with_absolute_urls_sorted_by_month() -> None:
    assert parse_catalog(PAGE, base_url=BASE) == [
        CatalogEntry(
            "2010-02", "https://ecobici.cdmx.gob.mx/wp-content/uploads/2022/06/2010-02-feb.csv"
        ),
        CatalogEntry(
            "2026-08",
            "https://ecobici.cdmx.gob.mx/wp-content/uploads/2026/09/public_data_web_2026-08_2.csv",
        ),
        CatalogEntry(
            "2026-11",
            "https://ecobici.cdmx.gob.mx/wp-content/uploads/2026/12/public_data_web_2026-11.csv",
        ),
    ]


def test_file_names_are_ignored_because_they_are_inconsistent() -> None:
    # The month comes from the link text, never from the file name.
    entries = parse_catalog(PAGE, base_url=BASE)
    assert {e.month for e in entries} == {"2010-02", "2026-08", "2026-11"}


def test_a_csv_link_with_an_unexpected_label_fails_loudly() -> None:
    page = '<li><a href="/x/2026-12.csv">Diciembre 2026</a></li>'
    with pytest.raises(CatalogError, match="Diciembre 2026"):
        parse_catalog(page, base_url=BASE)


def test_two_links_for_the_same_month_fail_loudly() -> None:
    page = '<a href="/a/2026-11.csv">2026-11</a><a href="/b/2026-11-v2.csv">2026-11</a>'
    with pytest.raises(CatalogError, match="2026-11"):
        parse_catalog(page, base_url=BASE)


def test_a_page_without_csv_links_fails_loudly() -> None:
    with pytest.raises(CatalogError, match="no CSV"):
        parse_catalog("<html><body>Mantenimiento</body></html>", base_url=BASE)
