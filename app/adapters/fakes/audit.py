from __future__ import annotations

from app.core.ports.audit import AuditRecord


class InMemoryAuditSink:
    def __init__(self) -> None:
        self.records: list[AuditRecord] = []

    def append(self, record: AuditRecord) -> None:
        self.records.append(record)


class FailingAuditSink:
    """For tests: proves an operation fails when its audit record cannot be written."""

    def append(self, record: AuditRecord) -> None:
        raise OSError("audit store unavailable")
