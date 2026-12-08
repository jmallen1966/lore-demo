"""What the faux sources share (DESIGN.md, "Ingest", "The faux sources").

Each faux source (ServiceNow, ITSI, PagerDuty, Slack) is a folder in the lake behind a small API that answers what
the real one would, built by code from the demo incidents' recorded inputs (data/records/incidents/<id>/) and
response facts (data/faux/<id>.json). Here is the reading, seeding and naming they all do the same way; each
source keeps only how its own records follow from the others.
"""
from __future__ import annotations

import json
import re
from typing import Callable

from .. import config
from ..storage import lake


def read(prefix: str, id: str) -> dict | None:
    """One record of a faux source, as its API answers "get one": None when there is none."""
    body = lake.get(f"{prefix}{id}.json")
    return json.loads(body) if body else None


def facts(incident_id: str) -> dict | None:
    """The incident's response facts (data/faux/<id>.json); None for an incident without them."""
    f = config.FAUX_DIR / f"{incident_id}.json"
    return json.loads(f.read_text()) if f.exists() else None


def incidents(facts_file: str | None = None) -> list[str]:
    """The demo incidents' ids, in order: those with a ticket, or, given a facts file's suffix (".json",
    ".itsi.json"), those with that file under data/faux."""
    root = config.RECORDS_DIR / "incidents"
    has = (lambda i: (config.FAUX_DIR / f"{i}{facts_file}").exists()) if facts_file \
        else (lambda i: (root / i / "ticket.json").exists())
    return sorted(p.name for p in root.iterdir() if has(p.name))


def seed(prefix: str, name: str, ids: list[str], build: Callable[[str], dict],
         key: Callable[[dict], str], dated: Callable[[dict], str]) -> dict:
    """Build each incident's record and write it into the source's folder in the lake, as `<prefix><key>.json`
    dated by when its data was created. Returns how many were written, under `name`, and the folder."""
    folder = None
    for incident_id in ids:
        rec = build(incident_id)
        where = lake.put(f"{prefix}{key(rec)}.json", json.dumps(rec, indent=1) + "\n", data_date=dated(rec))
        folder = where.rsplit("/", 1)[0]
    return {name: len(ids), "at": folder}


def person(name: str) -> str:
    """A person as the facts and chat name them, less the role in brackets: "Marco (database engineer)" -> "Marco"."""
    return re.sub(r"\s*\(.*\)$", "", name or "").strip()
