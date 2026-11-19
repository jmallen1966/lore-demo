"""The Virtual runbook tab: the saved groups, one saved group with the incidents that could join it, the one flow that
saves a group and brings its virtual runbook up to date (in the background), and reading the builds."""
from __future__ import annotations

import threading

from fastapi import Depends, HTTPException
from pydantic import BaseModel

from ..engine import gateway, incident_types, virtual_runbook
from .app import app, require_passcode
from .routes_types import _incidents

_job: dict = {"running": False, "group": None, "stage": None, "result": None, "error": None}
_lock = threading.Lock()


@app.get("/api/runbook")
def runbook_get(group: str | None = None, build: str | None = None) -> dict:
    """The saved groups and the flow's job; for a named group, its builds (without texts), one build in full (the
    named one, or the newest), and whether the newest is up to date."""
    out = {"groups": virtual_runbook.groups(), "job": dict(_job), "builds": [], "build": None, "fresh": None}
    if group and incident_types.saved(group):
        out["builds"] = [virtual_runbook.summary(group, n) for n in virtual_runbook.names(group)]
        out["build"] = virtual_runbook.load(group, build)
        out["fresh"] = virtual_runbook.freshness(group)
    return out


@app.get("/api/runbook/{group}/group")
def runbook_group(group: str, threshold: float | None = None) -> dict:
    """A saved group as saved (without its vector), the ingested incidents that could join it, and the details of
    every incident either holds."""
    rec = incident_types.saved(group)
    if rec is None:
        raise HTTPException(404, "no such saved group")
    sugg = incident_types.suggestions(group, threshold)
    inc = _incidents()
    want = set(rec["members"]) | {s["number"] for s in sugg}
    return {"group": {k: v for k, v in rec.items() if k != "vector"}, "suggestions": sugg,
            "incidents": {n: inc[n] for n in want if n in inc}}


class Flow(BaseModel):
    selected: list[str]                 # the incidents the runbook is to be built from
    group: str | None = None            # a saved group to update with them
    threshold: float | None = None      # or a group found at a likeness: its members, to save as new or add `into`
    members: list[str] | None = None
    into: str | None = None
    rebuild: bool = False               # a new build even when the newest is up to date


@app.post("/api/runbook/flow", dependencies=[Depends(require_passcode)])
def runbook_flow(body: Flow) -> dict:
    """Save the group (new, or a saved one with its incidents changed), then bring its virtual runbook up to date in
    the background: summaries, brief, gates, procedure, audit, joined. Only what changed is written again."""
    if gateway.cap_status()["reached"]:
        raise HTTPException(429, "Model-call cap reached. No further model calls will be made.")
    with _lock:
        if _job["running"]:
            return {"started": False, "running": True}
        _job.update(running=True, group=body.group or body.into, stage="saving the group", result=None, error=None)
    try:
        if body.group:
            rec = incident_types.add_to(body.group, body.selected)
        elif body.threshold is not None and body.members:
            rec = incident_types.choose(body.threshold, body.members, body.selected, body.into)
        else:
            raise ValueError("name a saved group, or a group found at a likeness")
    except Exception as e:
        _job.update(running=False, stage=None)
        raise HTTPException(409 if isinstance(e, ValueError) else 503, f"{e}"[:300])
    _job["group"] = rec["id"]

    def work():
        try:
            _job["result"] = virtual_runbook.update(rec["id"], body.rebuild, lambda st: _job.update(stage=st))
        except Exception as e:  # shown on screen
            _job["error"] = f"{type(e).__name__}: {e}"[:300]
        _job["running"] = False
        _job["stage"] = None

    threading.Thread(target=work, daemon=True).start()
    return {"started": True, "group": rec["id"]}
