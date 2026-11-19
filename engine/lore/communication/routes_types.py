"""Finding a group, on the Virtual runbook tab: groups of incidents that started alike at a chosen likeness, their
summaries, the saved groups each overlaps, and rebuilding the graph index. Saving a group is the runbook flow's
(routes_runbook)."""
from __future__ import annotations

import json

from fastapi import Depends, HTTPException
from pydantic import BaseModel

from ..collection import ingest
from ..engine import gateway, incident_types
from ..storage import graph, lake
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
    saved = incident_types.saved_groups()
    t = threshold if threshold is not None else (saved[0]["threshold"] if saved else incident_types.default_threshold())
    try:
        groups = incident_types.groups(t) if g["reachable"] else []
    except Exception as e:
        g = {**g, "reachable": False, "error": f"{type(e).__name__}: {e}"[:200]}
        groups = []
    by_id = {s["id"]: s for s in saved}
    for x in groups:   # a group saved earlier carries its id and what it was summarized with
        x["id"] = incident_types.group_id(x["members"])
        x["saved"] = {k: by_id[x["id"]].get(k) for k in ("name", "folder", "selected", "chosen_at", "threshold")} if x["id"] in by_id else None
        # Saved groups that share incidents with this one, which it can be added into instead of saved as new.
        x["overlaps"] = [{"id": s["id"], "label": s["label"], "shared": len(set(s["members"]) & set(x["members"]))}
                         for s in saved if s["id"] != x["id"] and set(s["members"]) & set(x["members"])]
    return {"threshold": t, "groups": groups, "saved": len(saved), "graph": g, "incidents": _incidents()}


class At(BaseModel):
    threshold: float


@app.post("/api/types/summaries", dependencies=[Depends(require_passcode)])
def types_summaries(body: At) -> dict:
    """Write the summaries the groups at this likeness still lack (cached per set of members)."""
    if gateway.cap_status()["reached"]:
        raise HTTPException(429, "Model-call cap reached. No further model calls will be made.")
    try:
        return {"threshold": body.threshold, "groups": incident_types.groups(body.threshold, with_summaries=True)}
    except Exception as e:
        raise HTTPException(503, f"Could not summarize: {type(e).__name__}: {e}"[:300])


@app.post("/api/types/rebuild-index", dependencies=[Depends(require_passcode)])
def types_rebuild_index() -> dict:
    try:
        return {**ingest.rebuild_index(), **incident_types.reindex()}
    except Exception as e:
        raise HTTPException(503, f"Could not rebuild the index: {type(e).__name__}: {e}"[:300])
