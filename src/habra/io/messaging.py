"""Messaging: publish a message to a topic, like Pub/Sub.

Messages are JSON documents (bytes) plus string attributes, which is what a Pub/Sub message is.
The local publisher appends them to a gzipped JSON-lines file per topic and day: a minute of
Ecobici station status is about 160 KB as JSON and 8 KB compressed. Read them back with
`gzip.open` or `zcat`.
"""

from __future__ import annotations

import gzip
import json
import uuid
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol


class Publisher(Protocol):
    def publish(self, topic: str, data: bytes, *, attributes: Mapping[str, str]) -> str:
        """Publish one message; returns its id."""
        ...


class LocalPublisher:
    """Appends to <root>/<topic>/dt=YYYY-MM-DD.jsonl.gz (UTC date of publication).

    Each append adds a gzip member; gzip readers treat consecutive members as one stream.
    """

    def __init__(self, root: Path, *, clock: Callable[[], datetime] = lambda: datetime.now(UTC)):
        self.root = root
        self.clock = clock

    def publish(self, topic: str, data: bytes, *, attributes: Mapping[str, str]) -> str:
        if not topic or "/" in topic or topic.startswith("."):
            raise ValueError(f"invalid topic {topic!r}")
        message_id = uuid.uuid4().hex
        published_at = self.clock()
        line = json.dumps(
            {
                "message_id": message_id,
                "published_at": published_at.isoformat(),
                "attributes": dict(attributes),
                "data": json.loads(data),
            },
            ensure_ascii=False,
        )
        path = self.root / topic / f"dt={published_at:%Y-%m-%d}.jsonl.gz"
        path.parent.mkdir(parents=True, exist_ok=True)
        with gzip.open(path, "at", encoding="utf-8") as out:
            out.write(line + "\n")
        return message_id
