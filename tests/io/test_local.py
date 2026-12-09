"""Local implementations of the storage and messaging interfaces."""

from __future__ import annotations

import gzip
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from habra.io.blobs import InvalidKeyError, LocalBlobStore
from habra.io.messaging import LocalPublisher


def test_blobs_round_trip_and_list_by_prefix(tmp_path: Path) -> None:
    store = LocalBlobStore(tmp_path)
    store.put("raw/a/dt=2026-12-09/x.json.gz", b"one", content_type="application/gzip")
    store.put("raw/a/dt=2026-12-10/y.json.gz", b"two", content_type="application/gzip")
    store.put("other/z", b"three", content_type="text/plain")

    assert store.get("raw/a/dt=2026-12-09/x.json.gz") == b"one"
    assert store.exists("other/z")
    assert not store.exists("other/missing")
    assert store.list("raw/a/") == [
        "raw/a/dt=2026-12-09/x.json.gz",
        "raw/a/dt=2026-12-10/y.json.gz",
    ]


def test_a_put_replaces_atomically_and_leaves_no_temporary_files(tmp_path: Path) -> None:
    store = LocalBlobStore(tmp_path)
    store.put("k/v", b"old", content_type="text/plain")
    store.put("k/v", b"new", content_type="text/plain")

    assert store.get("k/v") == b"new"
    assert [p.name for p in (tmp_path / "k").iterdir()] == ["v"]


@pytest.mark.parametrize("key", ["", "/abs", "a/../b", "a//b", "a\\b", "./a"])
def test_keys_cannot_escape_the_root(tmp_path: Path, key: str) -> None:
    with pytest.raises(InvalidKeyError):
        LocalBlobStore(tmp_path).put(key, b"x", content_type="text/plain")


def test_messages_are_appended_as_json_lines_per_topic_and_day(tmp_path: Path) -> None:
    publisher = LocalPublisher(tmp_path, clock=lambda: datetime(2026, 12, 9, 23, 59, tzinfo=UTC))
    first = publisher.publish("gbfs.station_status", b'{"n": 1}', attributes={"feed": "status"})
    second = publisher.publish("gbfs.station_status", b'{"n": 2}', attributes={"feed": "status"})

    path = tmp_path / "gbfs.station_status" / "dt=2026-12-09.jsonl.gz"
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        lines = stream.read().splitlines()
    messages = [json.loads(line) for line in lines]
    assert [m["data"] for m in messages] == [{"n": 1}, {"n": 2}]
    assert [m["message_id"] for m in messages] == [first, second]
    assert messages[0]["attributes"] == {"feed": "status"}


def test_topics_cannot_be_paths(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="topic"):
        LocalPublisher(tmp_path).publish("../x", b"{}", attributes={})
