"""Polite, resumable downloads of the monthly files."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from habra.http import USER_AGENT, make_client
from habra.trips.catalog import CatalogEntry
from habra.trips.download import ensure_downloaded

ENTRY = CatalogEntry("2026-11", "https://example.test/uploads/public_data_web_2026-11.csv")
BODY = b"Genero_Usuario,Edad_Usuario\nM,30\n"


class FakeServer:
    """Answers HEAD and GET for one file; can fail the first N requests with a status code."""

    def __init__(self, *, fail_first: int = 0, fail_status: int = 503) -> None:
        self.requests: list[httpx.Request] = []
        self.fail_first = fail_first
        self.fail_status = fail_status

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.fail_first > 0:
            self.fail_first -= 1
            return httpx.Response(self.fail_status, headers={"Retry-After": "7"})
        headers = {
            "Content-Length": str(len(BODY)),
            "Last-Modified": "Thu, 03 Dec 2026 16:22:36 GMT",
        }
        if request.method == "HEAD":
            return httpx.Response(200, headers=headers)
        return httpx.Response(200, headers=headers, content=BODY)


def client_for(server: FakeServer) -> httpx.Client:
    return make_client(transport=httpx.MockTransport(server))


def test_downloads_into_the_month_folder_with_a_provenance_record(tmp_path: Path) -> None:
    server = FakeServer()
    path = ensure_downloaded(ENTRY, tmp_path, client_for(server), sleep=lambda _: None)

    assert path == tmp_path / "month=2026-11" / "public_data_web_2026-11.csv"
    assert path.read_bytes() == BODY
    source = json.loads((path.parent / "_source.json").read_text())
    assert source["url"] == ENTRY.url
    assert source["bytes"] == len(BODY)
    assert len(source["sha256"]) == 64
    assert source["last_modified"] == "Thu, 03 Dec 2026 16:22:36 GMT"
    assert all(r.headers["User-Agent"] == USER_AGENT for r in server.requests)
    assert not list(path.parent.glob("*.part"))


def test_a_file_already_downloaded_is_not_fetched_again(tmp_path: Path) -> None:
    ensure_downloaded(ENTRY, tmp_path, client_for(FakeServer()), sleep=lambda _: None)
    server = FakeServer()
    ensure_downloaded(ENTRY, tmp_path, client_for(server), sleep=lambda _: None)

    assert [r.method for r in server.requests] == ["HEAD"]


def test_a_file_fetched_by_hand_is_adopted_when_the_size_matches(tmp_path: Path) -> None:
    folder = tmp_path / "month=2026-11"
    folder.mkdir()
    (folder / "public_data_web_2026-11.csv").write_bytes(BODY)
    server = FakeServer()

    ensure_downloaded(ENTRY, tmp_path, client_for(server), sleep=lambda _: None)

    assert [r.method for r in server.requests] == ["HEAD"]
    assert (folder / "_source.json").exists()


def test_server_errors_are_retried_after_the_delay_the_server_asks_for(tmp_path: Path) -> None:
    waits: list[float] = []
    server = FakeServer(fail_first=2)

    ensure_downloaded(ENTRY, tmp_path, client_for(server), sleep=waits.append, base_delay=1.0)

    assert waits == [7.0, 7.0]  # Retry-After wins over our own back-off when it is longer


def test_a_missing_file_is_not_retried(tmp_path: Path) -> None:
    waits: list[float] = []
    server = FakeServer(fail_first=5, fail_status=404)

    with pytest.raises(httpx.HTTPStatusError):
        ensure_downloaded(ENTRY, tmp_path, client_for(server), sleep=waits.append)
    assert waits == []
    assert len(server.requests) == 1
