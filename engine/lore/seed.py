"""Timestamp helpers. (The seed files that made the synthetic data are read by nothing; DESIGN.md, "No
answer key".)"""
from __future__ import annotations

from datetime import datetime
from typing import Any


def ts(value: Any) -> datetime:
    """Parse a timestamp from a record (ISO 8601 with offset)."""
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(str(value))


def iso(value: Any) -> str:
    return ts(value).isoformat()
