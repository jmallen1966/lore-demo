"""The structured reply (section 14): content plus display hints and available actions."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class Reply:
    text: str
    views: list[dict[str, Any]] = field(default_factory=list)    # references the UI renders: {"kind", "id"}
    actions: list[dict[str, Any]] = field(default_factory=list)  # pending actions the user may commit
    trace: list[dict[str, Any]] = field(default_factory=list)    # tool names, outcomes and timings; never arguments
    usage: dict[str, int] = field(default_factory=dict)          # the turn's tokens: calls, input, output, cache_read, cache_written, cleared

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
