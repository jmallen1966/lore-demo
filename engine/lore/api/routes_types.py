"""The incident types page: find types from the graph index, list them, show a type's incidents."""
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


@app.get("/api/types")
def types_get() -> dict:
    rec = incident_types.current()
    ingested = ingest.ingested()
    members = {m for t in (rec or {}).get("types", []) for m in t["members"]}
    incidents = {}
    for row in ingested:
        t = json.loads(lake.get(ingest.key(row["number"])) or "{}")
        incidents[row["number"]] = {**row, "statement": (t.get("trigger") or {}).get("statement"),
                                    "signature": (t.get("trigger") or {}).get("signature"),
                                    "folder": f"{ingest.INCIDENTS}{row['number']}/"}
    return {"types": rec, "incidents": incidents, "graph": _graph_status(),
            "not_in_types": [n for n in incidents if rec and n not in members],
            "default_threshold": incident_types.default_threshold()}


class Find(BaseModel):
    threshold: float | None = None


@app.post("/api/types/find", dependencies=[Depends(require_passcode)])
def types_find(body: Find) -> dict:
    if llm.cap_status()["reached"]:
        raise HTTPException(429, "Model-call cap reached. No further model calls will be made.")
    if body.threshold is not None and not 0 <= body.threshold <= 1:
        raise HTTPException(400, "the threshold is a similarity between 0 and 1")
    try:
        return incident_types.find_types(body.threshold)
    except Exception as e:
        raise HTTPException(503, f"Could not find types: {type(e).__name__}: {e}"[:300])


@app.post("/api/types/rebuild-index", dependencies=[Depends(require_passcode)])
def types_rebuild_index() -> dict:
    try:
        return ingest.rebuild_index()
    except Exception as e:
        raise HTTPException(503, f"Could not rebuild the index: {type(e).__name__}: {e}"[:300])
