"""The storage interface every record store implements."""
from __future__ import annotations

from abc import ABC, abstractmethod

RECORD_FILES = ["meta.json", "alert.json", "timeline.json", "chat.jsonl", "telemetry.json",
                "runbook.md", "catalog.json", "ticket.json"]


class RecordStore(ABC):
    name = "base"

    @abstractmethod
    def list_incidents(self) -> list[str]: ...

    @abstractmethod
    def read_text(self, incident_id: str, filename: str) -> str: ...

    @abstractmethod
    def write_text(self, incident_id: str, filename: str, text: str) -> None: ...

    def exists(self, incident_id: str, filename: str) -> bool:
        try:
            self.read_text(incident_id, filename)
            return True
        except FileNotFoundError:
            return False
