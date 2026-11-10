"""Reading the hand-written seed."""
from __future__ import annotations

import json
from datetime import datetime
from functools import lru_cache
from typing import Any

import yaml

from . import config


def ts(value: Any) -> datetime:
    """Parse a timestamp from the seed or a record (ISO 8601 with offset)."""
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(str(value))


def iso(value: Any) -> str:
    return ts(value).isoformat()


@lru_cache(maxsize=1)
def load() -> dict:
    data = yaml.safe_load((config.SEED_DIR / "incidents.yaml").read_text())
    for inc in data["incidents"]:
        for k in ("start", "end"):
            inc[k] = iso(inc[k])
        inc["alert"]["at"] = iso(inc["alert"]["at"])
        for i, dp in enumerate(inc["decision_points"]):
            dp["seq"] = i
            dp["id"] = f"{inc['id']}:{dp['type']}"
            dp["cutoff"] = iso(dp["cutoff"])
            dp["decided_at"] = iso(dp["decided_at"])
            dp["team"]["target"] = dp["team"].get("target") or ""
            dp.setdefault("also_acceptable", [])
            if dp.get("key_message"):
                dp["key_message"]["at"] = iso(dp["key_message"]["at"])
                dp["key_message"]["text"] = data["key_messages"][dp["planted_item"]]
    return data


def incidents() -> list[dict]:
    return load()["incidents"]


def incident(incident_id: str) -> dict:
    for inc in incidents():
        if inc["id"] == incident_id:
            return inc
    raise KeyError(incident_id)


def planted_items() -> dict[int, dict]:
    return {p["id"]: p for p in load()["planted_items"]}


def runbook() -> str:
    return (config.SEED_DIR / "runbook.md").read_text()


def catalog() -> dict:
    return json.loads((config.SEED_DIR / "catalog.json").read_text())


def decision_point(dp_id: str) -> dict:
    inc_id, _, _ = dp_id.partition(":")
    for dp in incident(inc_id)["decision_points"]:
        if dp["id"] == dp_id:
            return dp
    raise KeyError(dp_id)
