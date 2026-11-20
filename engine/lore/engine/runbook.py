"""The runbook of an incident type, from its incidents' replays. Three steps: the replays merged in code (this
module, so far), then the acts matched into one branching sequence (a model names which acts are the same step;
code draws the forks and joins), then that sequence rendered for people as a table and a summary. The branched
sequence is the machine's runbook; the table and the summary are the human's.

The merge puts the type's replays together, by code alone, with no judgement: each incident keeps its own numbered
sequence of acts (incidents happened on different days, so their acts are never put on one clock), the incidents
listed in the order they opened; every act gets a type-wide address, `<incident>#<act>`, that everything after it
cites; people are pooled by exact name, and signals, identifiers and envelope by incident, each item labelled with
the incidents it came from. Kept in the type's folder as `replays.json`.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

from ..storage import lake
from . import incident_types, source_extract

MERGED = "replays.json"


def address(number: str, act: int) -> str:
    """An act's type-wide address."""
    return f"{number}#{act}"


def _opened(rep: dict) -> str:
    """When the incident began, for ordering incidents: its first act's time (on its own clock)."""
    first = (rep.get("timeline") or [{}])[0].get("at")
    t = source_extract._instant(first)
    return t.astimezone(timezone.utc).isoformat() if t else "~"      # an incident with no time goes last


def merge(numbers: list[str]) -> dict:
    """These incidents' replays as one document. An incident with no replay is listed under `not_merged`."""
    reps, missing = [], []
    for n in numbers:
        rep = source_extract.load(n, source_extract.REPLAY)
        (reps.append(rep) if rep and rep.get("timeline") else missing.append(n))
    reps.sort(key=lambda r: (_opened(r), r["incident"]))

    people: dict[str, dict] = {}
    for rep in reps:
        for p in rep.get("people") or []:
            name = p.get("name") if isinstance(p.get("name"), str) else json.dumps(p.get("name"))
            entry = people.setdefault(name, {"name": name, "incidents": [], "by_incident": []})
            entry["incidents"].append(rep["incident"])
            entry["by_incident"].append({"incident": rep["incident"], "by_source": p.get("by_source") or []})

    def pooled(field: str) -> list[dict]:
        return [{"incident": rep["incident"], **x} for rep in reps for x in rep.get(field) or [] if isinstance(x, dict)]

    return {
        "incidents": [r["incident"] for r in reps], "not_merged": missing,
        "from": {r["incident"]: r.get("stamp") for r in reps},
        "sequences": [{"incident": r["incident"], "clock": r.get("clock"), "manifests": r.get("manifests"),
                       "acts": [{"address": address(r["incident"], a["act"]), **a} for a in r["timeline"]]}
                      for r in reps],
        "people": list(people.values()),
        "signals": pooled("signals"), "identifiers": pooled("identifiers"), "envelope": pooled("envelope"),
        "made_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}


def merge_type(gid: str) -> dict:
    """The saved type's selected incidents' replays merged, kept in the type's folder."""
    group = incident_types.saved(gid)
    if group is None:
        raise ValueError(f"no saved group {gid}")
    out = {"group": gid, **merge(group["selected"])}
    lake.put(incident_types.key(gid, MERGED), json.dumps(out, indent=1) + "\n")
    return out
