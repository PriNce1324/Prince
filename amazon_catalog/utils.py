"""Small shared text/time helpers."""

from __future__ import annotations

import re
from datetime import datetime, timezone

_WS_RE = re.compile(r"\s+")


def clean_text(value: object) -> str:
    """Collapse all whitespace runs into single spaces and trim."""
    if value is None:
        return ""
    return _WS_RE.sub(" ", str(value)).strip()


def truncate(text: str, limit: int) -> str:
    """Trim text to *limit* characters without cutting mid-word where possible."""
    text = clean_text(text)
    if limit <= 0 or len(text) <= limit:
        return text
    cut = text[: max(1, limit - 1)].rstrip()
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip(" ,;:-") + "…"


def utc_now_iso() -> str:
    """Current UTC time as an ISO-8601 string (e.g. 2026-12-09T15:30:00Z)."""
    return (
        datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )
