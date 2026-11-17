"""The incident types page: groups of incidents that started alike at a chosen likeness, their summaries, and the
group chosen for the next steps."""
from __future__ import annotations

import json

from fastapi import Depends, HTTPException
from pydantic import BaseModel

from .. import graph, incident_types, ingest, llm
from ..sources import lake
from .app import app, require_passcode


def _graph_status() -> dict:
    try:
        return {"reachable": True, "indexed": len(graph.get().numbers()), "name": graph.name()}
    except Exception as e:
        return {"reachable": False, "error": f"{type(e).__name__}: {e}"[:200], "name": graph.name()}


def _incidents() -> dict:
    out = {}
    for row in ingest.ingested():
        t = json.loads(lake.get(ingest.key(row["number"])) or "{}")
        tr = t.get("trigger") or {}
        out[row["number"]] = {**row, "statement": tr.get("statement"), "signature": tr.get("signature"),
                              "summarized": lake.get(ingest.key(row["number"], "summary.json")) is not None,
                              "folder": f"{ingest.INCIDENTS}{row['number']}/"}
    return out


@app.get("/api/types")
def types_get(threshold: float | None = None) -> dict:
    g = _graph_status()
    chosen = incident_types.chosen()
    t = threshold if threshold is not None else (chosen or {}).get("threshold", incident_types.default_threshold())
    try:
        groups = incident_types.groups(t) if g["reachable"] else []
    except Exception as e:
        g = {**g, "reachable": False, "error": f"{type(e).__name__}: {e}"[:200]}
        groups = []
    return {"threshold": t, "groups": groups, "chosen": chosen, "graph": g, "incidents": _incidents()}


class At(BaseModel):
    threshold: float


@app.post("/api/types/summaries", dependencies=[Depends(require_passcode)])
def types_summaries(body: At) -> dict:
    """Write the summaries the groups at this likeness still lack (cached per set of members)."""
    if llm.cap_status()["reached"]:
        raise HTTPException(429, "Model-call cap reached. No further model calls will be made.")
    try:
        return {"threshold": body.threshold, "groups": incident_types.groups(body.threshold, with_summaries=True)}
    except Exception as e:
        raise HTTPException(503, f"Could not summarize: {type(e).__name__}: {e}"[:300])


class Choose(BaseModel):
    threshold: float
    members: list[str]
    selected: list[str] | None = None


@app.post("/api/types/choose", dependencies=[Depends(require_passcode)])
def types_choose(body: Choose) -> dict:
    try:
        rec = incident_types.choose(body.threshold, body.members, body.selected)
    except ValueError as e:
        raise HTTPException(409, str(e))
    except Exception as e:
        raise HTTPException(503, f"Could not save the group: {type(e).__name__}: {e}"[:300])
    if llm.cap_status()["reached"]:
        raise HTTPException(429, "Model-call cap reached. No further model calls will be made.")
    from .routes_summarize import start
    return {**rec, **start(rec)}


@app.post("/api/types/rebuild-index", dependencies=[Depends(require_passcode)])
def types_rebuild_index() -> dict:
    try:
        return ingest.rebuild_index()
    except Exception as e:
        raise HTTPException(503, f"Could not rebuild the index: {type(e).__name__}: {e}"[:300])
