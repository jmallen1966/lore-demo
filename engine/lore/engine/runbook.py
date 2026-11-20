"""The runbook of an incident type, from its incidents' replays. Three steps: the replays merged in code (this
module, so far), then the acts matched into one branching sequence (a model names which acts are the same step;
code draws the forks and joins), then that sequence rendered for people as a table and a summary. The branched
sequence is the machine's runbook; the table and the summary are the human's.

The merge puts the type's replays together, by code alone, with no judgement: each incident keeps its own numbered
sequence of acts (incidents happened on different days, so their acts are never put on one clock), the incidents
listed in the order they opened; every act gets a type-wide address, `<incident>#<act>`, that everything after it
cites; signals, identifiers and envelope are pooled by incident, each item labelled with the incident it came from.

The runbook goes by role, never by name (prompts/rules.md). In each incident, every person's name is replaced, in
code, by the roles that incident's records state for them (every distinct one, in source order: "payments-sre
primary on-call / SRE"), or by "a responder" where none is stated. Roles are taken per incident, never borrowed
from another. Systems keep their names. The names stay in each incident's replay and summary.md, the evidence.
Citations are left as they are: they are keys into the records. Kept in the type's folder as `replays.json`.
"""
from __future__ import annotations

import json
import re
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


NO_ROLE = "a responder"
KEYS = ("cite", "role_cite", "mentions", "address", "id")        # references into the records, left as they are


def roles(rep: dict) -> dict[str, str]:
    """Each person the incident names, and the role its records state for them."""
    out = {}
    for p in rep.get("people") or []:
        name = p.get("name")
        if not isinstance(name, str) or not name.strip():
            continue
        stated = []
        for b in p.get("by_source") or []:
            r = b.get("role")
            if isinstance(r, str) and r.strip() and r.strip() not in stated:
                stated.append(r.strip())
        out[name.strip()] = " / ".join(stated) or NO_ROLE
    return out


def _by_role(v, swap):
    """Every name in a value replaced by its role, references aside."""
    if isinstance(v, str):
        return swap(v)
    if isinstance(v, list):
        return [_by_role(x, swap) for x in v]
    if isinstance(v, dict):
        return {k: (x if k in KEYS else _by_role(x, swap)) for k, x in v.items()}
    return v


def _swapper(names: dict[str, str]):
    if not names:
        return lambda text: text
    lower = {n.lower(): r for n, r in names.items()}         # a name typed in lower case is still the name
    pattern = re.compile(r"(?<![\w@])@?(" + "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True)) + r")\b",
                         re.I)
    return lambda text: pattern.sub(lambda m: lower[m.group(1).lower()], text)


def names_left(doc: dict, names: set[str]) -> list[str]:
    """Any person's name still in the document outside its references: the check that the merge went by role."""
    def strip(v):
        if isinstance(v, dict):
            return {k: strip(x) for k, x in v.items() if k not in KEYS}
        if isinstance(v, list):
            return [strip(x) for x in v]
        return v
    text = json.dumps(strip(doc), ensure_ascii=False)
    return sorted(n for n in names if re.search(rf"(?<!\w){re.escape(n)}\b", text, re.I))


def merge(numbers: list[str]) -> dict:
    """These incidents' replays as one document. An incident with no replay is listed under `not_merged`."""
    reps, missing = [], []
    for n in numbers:
        rep = source_extract.load(n, source_extract.REPLAY)
        (reps.append(rep) if rep and rep.get("timeline") else missing.append(n))
    reps.sort(key=lambda r: (_opened(r), r["incident"]))
    every_name: set[str] = set()
    cast = []
    for i, rep in enumerate(reps):
        names = roles(rep)
        every_name |= set(names)
        cast.append({"incident": rep["incident"], "roles": sorted(set(names.values()))})
        reps[i] = _by_role({k: v for k, v in rep.items() if k != "people"}, _swapper(names))

    def pooled(field: str) -> list[dict]:
        return [{"incident": rep["incident"], **x} for rep in reps for x in rep.get(field) or [] if isinstance(x, dict)]

    out = {
        "incidents": [r["incident"] for r in reps], "not_merged": missing,
        "from": {r["incident"]: r.get("stamp") for r in reps},
        "sequences": [{"incident": r["incident"], "clock": r.get("clock"), "manifests": r.get("manifests"),
                       "acts": [{"address": address(r["incident"], a["act"]), **a} for a in r["timeline"]]}
                      for r in reps],
        "roles": cast,
        "signals": pooled("signals"), "identifiers": pooled("identifiers"), "envelope": pooled("envelope"),
        "made_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    out["names_left"] = names_left(out, every_name)
    return out


def merge_type(gid: str) -> dict:
    """The saved type's selected incidents' replays merged, kept in the type's folder."""
    group = incident_types.saved(gid)
    if group is None:
        raise ValueError(f"no saved group {gid}")
    out = {"group": gid, **merge(group["selected"])}
    lake.put(incident_types.key(gid, MERGED), json.dumps(out, indent=1) + "\n")
    return out
