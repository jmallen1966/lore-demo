"""Where an incident's files are in the lake, and reading them. One folder per incident under `incidents/`: `inputs/`
holds the records exactly as pulled (the ticket, each linked record, pull.json); `replay/` holds what Lore made from
them. A new source is one more file in inputs/."""
from __future__ import annotations

import json

from . import lake

ZONE = "incidents/"
MADE = ("replay.json", "similarity.json", "graph.json", "replay.md")   # what Lore makes, kept in replay/
MADE_KINDS = ("suggestion-", "match-", "review-")   # the merge's records, one per time made (runbook_merge.py), also in replay/


def folder(number: str) -> str:
    return f"{ZONE}{number}/"


def key(number: str, name: str = "ticket.json") -> str:
    """Where one of the incident's files is kept: what Lore made in replay/, everything else in inputs/."""
    made = name in MADE or name.startswith(MADE_KINDS)
    return f"{folder(number)}{'replay' if made else 'inputs'}/{name}"


def ticket(number: str) -> dict | None:
    """The incident's ticket as pulled; None when the incident is not in the lake."""
    body = lake.get(key(number))
    return json.loads(body) if body else None


def replayed(number: str) -> bool:
    """Whether the incident's replay for people has been written."""
    return lake.get(key(number, "replay.md")) is not None


def numbers() -> list[str]:
    """Every incident in the lake, by number."""
    return sorted({k[len(ZONE):].split("/", 1)[0] for k in lake.keys(ZONE) if "/" in k[len(ZONE):]})


def ingested() -> list[dict]:
    """Every incident in the lake, oldest first: its number, when it opened and its short description."""
    rows = []
    for n in numbers():
        rec = ticket(n) or {}
        rows.append({"number": n, "opened_at": rec.get("opened_at"), "short_description": rec.get("short_description")})
    return sorted(rows, key=lambda r: r.get("opened_at") or "")
