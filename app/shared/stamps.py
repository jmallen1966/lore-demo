"""Lore names what it writes by the UTC time it wrote it, never by a version number: a mapping's versions, a load's
runs, a replay, a proposal, a pending action. One format and one clock for all of them, so the newest of anything
is the one that sorts last."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

STAMP = "%Y%m%dT%H%M%SZ"


def now() -> str:
    return datetime.now(timezone.utc).strftime(STAMP)


def later_than(stamp: str) -> str:
    """A stamp for now that sorts after the given one, even within the same second; "" means none before."""
    current = now()
    if current > stamp:
        return current
    last = datetime.strptime(stamp, STAMP).replace(tzinfo=timezone.utc)
    return (last + timedelta(seconds=1)).strftime(STAMP)
