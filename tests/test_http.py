"""The shared HTTP client: identification, Retry-After, back-off."""

from __future__ import annotations

from datetime import UTC, datetime

import httpx
import pytest

import habra
from habra.http import USER_AGENT, backoff_seconds, is_retryable, retry_after_seconds


def test_user_agent_names_the_version_and_links_to_the_repository() -> None:
    assert USER_AGENT.startswith(f"habra-bici/{habra.__version__} (+https://github.com/")


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("120", 120.0),
        ("Wed, 09 Dec 2026 12:01:30 GMT", 90.0),
        ("Wed, 09 Dec 2026 11:00:00 GMT", 0.0),  # a date in the past means "now"
        ("soon", None),
        (None, None),
    ],
)
def test_retry_after_accepts_seconds_or_an_http_date(
    header: str | None, expected: float | None
) -> None:
    headers = {"Retry-After": header} if header is not None else {}
    response = httpx.Response(503, headers=headers)
    now = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)
    assert retry_after_seconds(response, now=now) == expected


def test_backoff_doubles_and_is_capped_with_at_most_ten_percent_jitter() -> None:
    for attempt, expected in enumerate([10, 20, 40, 60, 60]):
        for _ in range(20):
            delay = backoff_seconds(attempt, base=10, cap=60)
            assert expected <= delay <= expected * 1.1


@pytest.mark.parametrize(
    ("status", "retry"), [(429, True), (503, True), (404, False), (400, False)]
)
def test_only_rate_limits_and_server_errors_are_retried(status: int, retry: bool) -> None:
    request = httpx.Request("GET", "https://example.test")
    error = httpx.HTTPStatusError(
        "x", request=request, response=httpx.Response(status, request=request)
    )
    assert is_retryable(error) is retry
