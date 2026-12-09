"""The list of monthly trip files on the Ecobici open-data page.

The page links one CSV per month. The file names follow at least a dozen conventions
(2010-05-may.csv, ecobici_2022_10.csv, public_data_web_2026-08_2.csv, ...), but the text of each
link has always been the month as YYYY-MM. So the month comes from the link text, and anything
unexpected on the page stops us instead of being guessed around.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import urljoin

import httpx

from habra.http import Sleep, send, with_retries

MONTH = re.compile(r"\d{4}-(0[1-9]|1[0-2])")


class CatalogError(ValueError):
    """The page no longer looks the way this parser expects."""


@dataclass(frozen=True, order=True)
class CatalogEntry:
    month: str  # YYYY-MM
    url: str


class _CsvLinks(HTMLParser):
    """Collects (href, link text) for every <a> whose href ends in .csv."""

    def __init__(self) -> None:
        super().__init__()
        self.links: list[tuple[str, str]] = []
        self._href: str | None = None
        self._text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        href = dict(attrs).get("href") or ""
        if tag == "a" and href.lower().endswith(".csv"):
            self._href, self._text = href, []

    def handle_data(self, data: str) -> None:
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._href is not None:
            self.links.append((self._href, "".join(self._text).strip()))
            self._href = None


def parse_catalog(html: str, *, base_url: str) -> list[CatalogEntry]:
    """Months and absolute URLs of the CSV files linked from the page, sorted by month."""
    parser = _CsvLinks()
    parser.feed(html)
    if not parser.links:
        raise CatalogError("no CSV links found on the page; has its layout changed?")

    entries: dict[str, CatalogEntry] = {}
    for href, label in parser.links:
        if not MONTH.fullmatch(label):
            raise CatalogError(f"CSV link {href!r} is labelled {label!r}; expected YYYY-MM")
        if label in entries:
            raise CatalogError(f"two links for {label}: {entries[label].url} and {href}")
        entries[label] = CatalogEntry(label, urljoin(base_url, href))
    return sorted(entries.values())


def fetch_catalog(
    client: httpx.Client, url: str, *, sleep: Sleep = time.sleep
) -> list[CatalogEntry]:
    response = with_retries(lambda: send(client, "GET", url), sleep=sleep)
    return parse_catalog(response.text, base_url=url)
