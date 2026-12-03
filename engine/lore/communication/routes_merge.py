"""The merge queue (engine/runbook_merge.py): incidents waiting to be merged, each with its suggested runbook; the
match against the runbook a person chooses; the merge on their approval; the runbooks with their health; agreement."""
from __future__ import annotations

from fastapi import Depends, HTTPException
from pydantic import BaseModel

from ..engine import gateway, runbook_merge
from .app import app, require_passcode


def _checked(fn, *a):
    try:
        return fn(*a)
    except ValueError as e:
        raise HTTPException(400, str(e))


def _cap() -> None:
    if gateway.cap_status()["reached"]:
        raise HTTPException(429, "Model-call cap reached. No further model calls will be made.")


@app.get("/api/merge")
def merge_get() -> dict:
    """The queue, the runbooks with their health, and how often people kept what the AI suggested."""
    return {"queue": runbook_merge.queue(),
            "runbooks": [{"id": r["id"], "label": r.get("label"), "updated_at": r.get("updated_at"),
                          "health": runbook_merge.health(r)} for r in runbook_merge.runbooks()],
            "agreement": runbook_merge.agreement()}


@app.get("/api/merge/runbook/{rid}")
def merge_runbook(rid: str) -> dict:
    rb = runbook_merge.load(rid)
    if rb is None:
        raise HTTPException(404, f"no runbook {rid}")
    return {"runbook": rb, "health": runbook_merge.health(rb)}


@app.get("/api/merge/incident/{number}")
def merge_incident(number: str) -> dict:
    """One queued incident: its graph and its newest suggestion and match."""
    g = runbook_merge._graph(number)
    if g is None:
        raise HTTPException(404, f"{number}: no graph yet")
    return {"incident": number, "graph": g, "suggestion": runbook_merge._latest(number, "suggestion"),
            "match": runbook_merge._latest(number, "match")}


@app.post("/api/merge/incident/{number}/prepare", dependencies=[Depends(require_passcode)])
def merge_prepare(number: str) -> dict:
    """The suggestion and the match made again (out of date, or asked for)."""
    _cap()
    return _checked(runbook_merge.prepare, number)


@app.post("/api/merge/incident/{number}/approve", dependencies=[Depends(require_passcode)])
def merge_approve(number: str) -> dict:
    """Merge as suggested and matched, in one click."""
    return _checked(runbook_merge.approve, number)


class Match(BaseModel):
    runbook: str | None = None


@app.post("/api/merge/incident/{number}/match", dependencies=[Depends(require_passcode)])
def merge_match(number: str, body: Match) -> dict:
    _cap()
    m = _checked(runbook_merge.match, number, body.runbook)
    rb = runbook_merge.load(body.runbook) if body.runbook else None
    return {"match": m, "runbook": rb}


class Into(BaseModel):
    runbook: str | None = None


@app.post("/api/merge/incident/{number}/into", dependencies=[Depends(require_passcode)])
def merge_into(number: str, body: Into) -> dict:
    """Merge into the runbook chosen instead of the one suggested (or a new one)."""
    _cap()
    return _checked(runbook_merge.merge_into, number, body.runbook)


class Merge(BaseModel):
    runbook: str | None = None
    nodes: dict[str, str | None] = {}
    reason: str = ""


@app.post("/api/merge/incident/{number}/merge", dependencies=[Depends(require_passcode)])
def merge_apply(number: str, body: Merge) -> dict:
    return _checked(runbook_merge.merge, number, body.runbook, body.nodes, body.reason)


# ------------------------------------------------------------------ the graph view: runbooks as FalkorDB holds them

@app.get("/api/graph/runbooks")
def graph_runbooks() -> dict:
    from ..storage import runbook_graph
    return {"runbooks": runbook_graph.get().list()}


@app.get("/api/graph/runbook/{rid}")
def graph_runbook(rid: str) -> dict:
    from ..storage import runbook_graph
    rb = runbook_graph.get().read(rid)
    if not rb["nodes"]:
        raise HTTPException(404, f"no runbook {rid}")
    return rb
