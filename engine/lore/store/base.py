"""The storage interface every record store implements."""
from __future__ import annotations

import json
from abc import ABC, abstractmethod
from typing import Any

RECORD_FILES = ["meta.json", "alert.json", "timeline.json", "chat.jsonl", "telemetry.json",
                "runbook.md", "catalog.json", "decisions.json"]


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

    # Parsed reads. Engine code only: agents go through store.timecut.
    def read_json(self, incident_id: str, filename: str) -> Any:
        return json.loads(self.read_text(incident_id, filename))

    def read_jsonl(self, incident_id: str, filename: str) -> list[dict]:
        return [json.loads(line) for line in self.read_text(incident_id, filename).splitlines() if line.strip()]

    def contents_hash_input(self, incident_id: str) -> dict[str, str]:
        """Every record file's text, for cache keys."""
        return {f: self.read_text(incident_id, f) for f in RECORD_FILES if self.exists(incident_id, f)}
