"""The time cut. Every read made on behalf of an agent goes through `read_cut`.

`read_cut(store, incident_id, filename, cutoff)` returns only entries stamped at or before the
cutoff. `decisions.json` and the incident's `meta.json` (which holds its summary) are never
readable through it. `AgentView` is the only object agent tools receive.
"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from ..seed import ts
from .base import RecordStore


class ForbiddenRecord(PermissionError):
    pass


AGENT_FORBIDDEN = {"decisions.json", "meta.json"}
TIMED = {"alert.json", "timeline.json", "chat.jsonl", "telemetry.json"}
STATIC = {"runbook.md", "catalog.json"}


def _visible(entry: dict, cutoff: datetime) -> bool:
    at = entry.get("at")
    return at is not None and ts(at) <= cutoff


def read_cut(store: RecordStore, incident_id: str, filename: str, cutoff: str | datetime) -> Any:
    """The single gate between agents and records."""
    if filename in AGENT_FORBIDDEN or filename not in TIMED | STATIC:
        raise ForbiddenRecord(f"{filename} is not readable by agents")
    c = ts(cutoff)
    if filename in STATIC:
        return store.read_json(incident_id, filename) if filename.endswith(".json") else store.read_text(incident_id, filename)
    if filename == "chat.jsonl":
        return [e for e in store.read_jsonl(incident_id, filename) if _visible(e, c)]
    data = store.read_json(incident_id, filename)
    if filename == "telemetry.json":
        return {name: [e for e in entries if _visible(e, c)] for name, entries in data.items()}
    if isinstance(data, list):
        return [e for e in data if _visible(e, c)]
    return data if _visible(data, c) else None


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9][a-z0-9\-]+", text.lower()) if len(w) > 2}


class AgentView:
    """What an agent may see of one incident at one cutoff."""

    def __init__(self, store: RecordStore, incident_id: str, cutoff: str | datetime):
        self.store = store
        self.incident_id = incident_id
        self.cutoff = ts(cutoff)

    def _cut(self, filename: str) -> Any:
        return read_cut(self.store, self.incident_id, filename, self.cutoff)

    def alert(self) -> Any:
        return self._cut("alert.json")

    def timeline(self) -> list[dict]:
        return self._cut("timeline.json")

    def chat(self) -> list[dict]:
        return self._cut("chat.jsonl")

    def telemetry(self, name: str | None = None) -> Any:
        data = self._cut("telemetry.json")
        if not name:
            return {"available": sorted(data)}
        key = name.strip().lower()
        if key not in data:
            return {"error": f"no telemetry for {name!r}", "available": sorted(data)}
        return {name: data[key]}

    def catalog(self) -> Any:
        return self._cut("catalog.json")

    def runbook(self) -> str:
        return self._cut("runbook.md")

    def search_past_incidents(self, query: str, limit: int = 6) -> list[dict]:
        """Working-set incidents that ended before this one started: id, date, summary only."""
        own_start = ts(self.store.read_json(self.incident_id, "meta.json")["start"])
        q = _words(query or "")
        results = []
        for other in self.store.list_incidents():
            if other == self.incident_id:
                continue
            meta = self.store.read_json(other, "meta.json")
            if meta.get("split") != "working" or ts(meta["end"]) >= own_start:
                continue
            score = len(q & _words(meta["title"] + " " + meta["summary"])) if q else 1
            if score:
                results.append((score, meta["start"], {"id": meta["id"], "date": meta["start"][:10],
                                                        "summary": meta["summary"]}))
        results.sort(key=lambda r: (-r[0], r[1]))
        return [r[2] for r in results[:limit]]
