"""Retry waits: rate limits wait for the provider's window, other errors back off briefly."""

from __future__ import annotations

from app.ai.orchestration.orchestrator import MAX_PROVIDER_WAIT_SECONDS, retry_delay
from app.ai.providers.base import ProviderError, ProviderErrorKind, parse_retry_after, retry_after_from_text


def _err(kind: ProviderErrorKind, retry_after: float | None = None) -> ProviderError:
    return ProviderError(kind, "x", retry_after_seconds=retry_after)


def test_transient_errors_back_off_briefly() -> None:
    assert [retry_delay(_err(ProviderErrorKind.UNAVAILABLE), a) for a in range(5)] == [1, 2, 4, 8, 8]


def test_rate_limits_use_the_provider_hint() -> None:
    assert retry_delay(_err(ProviderErrorKind.QUOTA_OR_RATE_LIMIT, 37), 0) == 38
    assert retry_delay(_err(ProviderErrorKind.QUOTA_OR_RATE_LIMIT, 0.2), 3) == 8  # never shorter than backoff
    assert retry_delay(_err(ProviderErrorKind.QUOTA_OR_RATE_LIMIT, 3000), 0) == MAX_PROVIDER_WAIT_SECONDS


def test_rate_limits_without_hint_wait_for_a_per_minute_window() -> None:
    waits = [retry_delay(_err(ProviderErrorKind.QUOTA_OR_RATE_LIMIT), a) for a in range(4)]
    assert waits == [15, 30, 60, 60]


def test_parsers() -> None:
    assert parse_retry_after("37s") == 37 and parse_retry_after("12") == 12 and parse_retry_after(" 1.5s ") == 1.5
    assert parse_retry_after("Wed, 21 Oct 2026 07:28:00 GMT") is None and parse_retry_after(None) is None
    assert parse_retry_after("99999") is None
    assert retry_after_from_text("Please retry in 41.5s.") == 41.5 and retry_after_from_text("nope") is None
