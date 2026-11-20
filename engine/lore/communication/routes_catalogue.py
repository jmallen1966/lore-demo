"""The incident-type catalogue, at the top of the Virtual runbook tab: the types with their counts, proposing new
types among the incidents no type holds, accepting, renaming, merging and splitting types, placing incidents in
the types they are close to, and rebuilding the graph index."""
from __future__ import annotations

import json

from fastapi import Depends, HTTPException
from pydantic import BaseModel

from ..collection import ingest
from ..engine import catalogue, gateway, incident_types, runbook
from ..storage import graph, lake
from .app import app, require_passcode


def _graph_status() -> dict:
    try:
        return {"reachable": True, "indexed": len(graph.get().numbers()), "name": graph.name()}
    except Exception as e:
        return {"reachable": False, "error": f"{type(e).__name__}: {e}"[:200], "name": graph.name()}


def _incidents(numbers: set[str] | None = None) -> dict:
    """Each ingested incident's details (only the named ones, if given)."""
    out = {}
    for row in ingest.ingested():
        if numbers is not None and row["number"] not in numbers:
            continue
        fp = ingest.fingerprint(row["number"])
        out[row["number"]] = {**row, "statement": (fp.get("statement") or {}).get("text"),
                              "summarized": lake.get(ingest.key(row["number"], "summary.md")) is not None,
                              "folder": f"{ingest.INCIDENTS}{row['number']}/"}
    return out


def _guard(fn):
    try:
        return fn()
    except ValueError as e:
        raise HTTPException(409, str(e))


@app.get("/api/catalogue")
def catalogue_get() -> dict:
    out = catalogue.rows()
    return {**out, "likeness": incident_types.default_threshold(), "graph": _graph_status(),
            "incidents": len(ingest.ingested()), "unplaced_details": _incidents(set(out["unplaced"]))}


@app.get("/api/catalogue/incidents")
def catalogue_incidents(numbers: str) -> dict:
    """The details of the named incidents (comma-separated), and each one's closeness to their shared centre: for a
    group not yet saved as a type."""
    want = [n for n in numbers.split(",") if n]
    if not want:
        raise HTTPException(400, "name at least one incident")
    return {"incidents": _incidents(set(want)), "scores": catalogue.closeness(want)}


class Likeness(BaseModel):
    likeness: float
    everything: bool = False    # regroup all incidents, not only those no type holds


def _with_details(found: dict) -> dict:
    want = {n for p in found["proposals"] for n in p["members"]} | set(found.get("alone", []))
    return {**found, "incidents": _incidents(want)}


@app.post("/api/catalogue/find")
def catalogue_find(body: Likeness) -> dict:
    """Proposed types among the incidents no type holds, or all of them (no model call; nothing is saved)."""
    return _with_details(catalogue.find(body.likeness, body.everything))


@app.post("/api/catalogue/{gid}/split")
def catalogue_split(gid: str, body: Likeness) -> dict:
    """The types inside a type at a tighter likeness (no model call; nothing is saved)."""
    return _with_details(_guard(lambda: catalogue.split(gid, body.likeness)))


class Accept(BaseModel):
    members: list[str]
    likeness: float
    split_from: str | None = None
    base: str | None = None
    chosen_by: str | None = None
    selected: list[str] | None = None


@app.get("/api/catalogue/shortlist")
def catalogue_shortlist(numbers: str) -> dict:
    """The base incident recommended for a group of these incidents, by code (no model call)."""
    return _guard(lambda: catalogue.shortlist([n for n in numbers.split(",") if n]))


@app.post("/api/catalogue/accept", dependencies=[Depends(require_passcode)])
def catalogue_accept(body: Accept) -> dict:
    """Save a proposed type (its label is written by the model)."""
    if gateway.cap_status()["reached"]:
        raise HTTPException(429, "Model-call cap reached. No further model calls will be made.")
    rec = _guard(lambda: catalogue.accept(body.members, body.likeness, body.split_from, body.base, body.chosen_by,
                                          body.selected))
    if rec.get("base"):
        runbook.start(rec["id"])                    # the base genericized into the group's first runbook
    return {k: v for k, v in rec.items() if k != "vector"}


@app.get("/api/catalogue/{gid}/runbook")
def catalogue_runbook(gid: str) -> dict:
    """The group's runbook: being written, failed, or written (the human runbook and the checks)."""
    return _guard(lambda: runbook.status(gid))


@app.post("/api/catalogue/{gid}/runbook", dependencies=[Depends(require_passcode)])
def catalogue_runbook_write(gid: str) -> dict:
    """Write the group's runbook again (nothing is redone if its base and the prompts are unchanged)."""
    if gateway.cap_status()["reached"]:
        raise HTTPException(429, "Model-call cap reached. No further model calls will be made.")
    return _guard(lambda: runbook.start(gid))


class Rename(BaseModel):
    label: str


@app.post("/api/catalogue/{gid}/rename", dependencies=[Depends(require_passcode)])
def catalogue_rename(gid: str, body: Rename) -> dict:
    rec = _guard(lambda: catalogue.rename(gid, body.label))
    return {"id": rec["id"], "label": rec["label"]}


class Merge(BaseModel):
    into: str
    other: str


@app.post("/api/catalogue/merge", dependencies=[Depends(require_passcode)])
def catalogue_merge(body: Merge) -> dict:
    rec = _guard(lambda: catalogue.merge(body.into, body.other))
    return {"id": rec["id"], "count": rec["count"]}


@app.post("/api/catalogue/place", dependencies=[Depends(require_passcode)])
def catalogue_place() -> dict:
    """Add every ingested incident to every type it is close enough to."""
    return catalogue.place()


@app.post("/api/catalogue/rebuild-index", dependencies=[Depends(require_passcode)])
def catalogue_rebuild_index() -> dict:
    try:
        return {**ingest.rebuild_index(), **incident_types.reindex()}
    except Exception as e:
        raise HTTPException(503, f"Could not rebuild the index: {type(e).__name__}: {e}"[:300])
