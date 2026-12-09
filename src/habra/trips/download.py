"""Download the monthly trip files once, politely, and record where each one came from.

Each file lands in <root>/month=YYYY-MM/<original file name>, next to _source.json with the URL,
size, SHA-256 and the server's Last-Modified. A HEAD request decides whether the local copy is
still current, so a rebuild does not download 100 MB again.

These files are copies of public files kept as a disposable local cache. They hold one row per
trip, so they are never committed, uploaded or published (ADR 0003).
"""

from __future__ import annotations

import hashlib
import json
import time
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

import httpx

from habra.http import Sleep, send, with_retries
from habra.trips.catalog import CatalogEntry

SOURCE_RECORD = "_source.json"
CHUNK_BYTES = 1 << 20


def month_folder(root: Path, month: str) -> Path:
    return root / f"month={month}"


def ensure_downloaded(
    entry: CatalogEntry,
    root: Path,
    client: httpx.Client,
    *,
    sleep: Sleep = time.sleep,
    base_delay: float = 10.0,
) -> Path:
    """Return the local path of the month's file, downloading it only if needed."""
    folder = month_folder(root, entry.month)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / PurePosixPath(urlsplit(entry.url).path).name

    head = with_retries(lambda: send(client, "HEAD", entry.url), sleep=sleep, base_delay=base_delay)
    if _local_copy_is_current(target, head):
        if not (folder / SOURCE_RECORD).exists():
            _write_source_record(entry, target, head)  # a file fetched by hand: adopt it
        return target

    with_retries(lambda: _stream_to(client, entry.url, target), sleep=sleep, base_delay=base_delay)
    _write_source_record(entry, target, head)
    return target


def _local_copy_is_current(target: Path, head: httpx.Response) -> bool:
    remote_size = head.headers.get("Content-Length")
    if not target.exists() or remote_size is None or target.stat().st_size != int(remote_size):
        return False
    record_path = target.parent / SOURCE_RECORD
    if not record_path.exists():
        return True
    record = json.loads(record_path.read_text())
    return bool(record.get("last_modified") == head.headers.get("Last-Modified"))


def _stream_to(client: httpx.Client, url: str, target: Path) -> None:
    """Stream into a .part file and rename at the end, so a failed download leaves nothing."""
    partial = target.with_name(target.name + ".part")
    try:
        with client.stream("GET", url) as response:
            response.raise_for_status()
            with partial.open("wb") as out:
                for chunk in response.iter_bytes(CHUNK_BYTES):
                    out.write(chunk)
        partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(CHUNK_BYTES):
            digest.update(chunk)
    return digest.hexdigest()


def _write_source_record(entry: CatalogEntry, target: Path, head: httpx.Response) -> None:
    record = {
        "month": entry.month,
        "url": entry.url,
        "file": target.name,
        "bytes": target.stat().st_size,
        "sha256": _sha256(target),
        "last_modified": head.headers.get("Last-Modified"),
        "etag": head.headers.get("ETag"),
        "recorded_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    (target.parent / SOURCE_RECORD).write_text(json.dumps(record, indent=2) + "\n")
