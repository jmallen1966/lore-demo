"""The AuditSink port: append a record. Records hold names, ids, outcomes and times; never argument values."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class AuditRecord:
    time: str
    user_id: str
    calling_agent: str
    channel: str
    operation: str
    outcome: str                                  # ok, denied, invalid, failed, unknown
    target_ids: tuple[str, ...] = ()
    trace_id: str = ""
    event: str = ""                               # the operation's audit event name
    detail: dict[str, int | str] = field(default_factory=dict)   # counts and codes only


class AuditSink(Protocol):
    def append(self, record: AuditRecord) -> None: ...
