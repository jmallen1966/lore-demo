"""Ingest (DESIGN.md, "Ingest: replaying flows into the lake").

Records move through zones in the lake, one stage at a time, from the ingest panel:
  1. Pull: the tickets opened in a date range, copied as they are from the source into the landing zone,
     keyed by ticket number; pulling again updates what is there, never duplicates.
  2. Vectorize: landing -> vector zone (not built yet).
  3. Incident types (not built yet).
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

from .sources import lake, servicenow

LANDING = "servicenow/landing/"
VECTOR = "servicenow/vector/"
SOURCES = {"servicenow": {"label": "ServiceNow (faux)", "list": servicenow.list_incidents}}


def source_range(source: str = "servicenow") -> dict:
    """The earliest and latest opened dates the source holds, to start the date pickers."""
    recs = SOURCES[source]["list"]("0000-01-01", "9999-12-31")
    dates = [r["opened_at"][:10] for r in recs]
    return {"from": min(dates) if dates else "", "to": max(dates) if dates else "", "tickets": len(recs)}


def pull(source: str, opened_from: str, opened_to: str) -> dict:
    """Copy the tickets opened in the range from the source into the landing zone, as they are."""
    if source not in SOURCES:
        raise ValueError(f"unknown source {source}")
    if not opened_from or not opened_to or opened_from > opened_to:
        raise ValueError("choose a from date on or before the to date")
    new, updated, unchanged = [], [], []
    for rec in SOURCES[source]["list"](opened_from, opened_to):
        key = f"{LANDING}{rec['number']}.json"
        body = json.dumps(rec, indent=1) + "\n"
        before = lake.get(key)
        if before == body:
            unchanged.append(rec["number"])
            continue
        lake.put(key, body)
        (updated if before is not None else new).append(rec["number"])
    return {"source": source, "from": opened_from, "to": opened_to, "new": new, "updated": updated,
            "unchanged": unchanged, "pulled_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}


def tickets() -> list[dict]:
    """Every ticket ingest holds, with the zones it is in (landing, vector)."""
    zones = {"landing": LANDING, "vector": VECTOR}
    found: dict[str, dict] = {}
    for zone, prefix in zones.items():
        for key in lake.keys(prefix):
            if not key.endswith(".json"):
                continue
            number = key[len(prefix):-5]
            row = found.setdefault(number, {"number": number, "zones": []})
            row["zones"].append(zone)
            if zone == "landing" or "short_description" not in row:
                rec = json.loads(lake.get(key) or "{}")
                row.update({k: rec.get(k) for k in ("opened_at", "short_description", "cmdb_ci", "priority", "state")})
                row["landing_key"] = f"{LANDING}{number}.json"
    return sorted(found.values(), key=lambda r: r.get("opened_at") or "")
