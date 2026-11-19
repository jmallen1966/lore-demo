"""The virtual runbook tab: the saved groups with their briefs and builds, building one in the background (each
part written new or taken from an earlier build), reading a build."""
from __future__ import annotations

import threading

from fastapi import Depends, HTTPException
from pydantic import BaseModel

from ..engine import gateway, virtual_runbook
from .app import app, require_passcode

_job: dict = {"running": False, "group": None, "stage": None, "result": None, "error": None}
_lock = threading.Lock()


@app.get("/api/runbook")
def runbook_get(group: str | None = None, build: str | None = None) -> dict:
    """The saved groups, the build job, and for a named group: its builds (without texts) and one build in full
    (the named one, or the newest)."""
    out = {"groups": virtual_runbook.groups(), "job": dict(_job), "builds": [], "build": None}
    if group:
        out["builds"] = [virtual_runbook.summary(group, n) for n in virtual_runbook.names(group)]
        out["build"] = virtual_runbook.load(group, build)
    return out


class Build(BaseModel):
    brief: str | None = None        # a brief's name; the newest if none
    gates: str | None = None        # a build to take each part from; written new if none
    procedure: str | None = None
    audit: str | None = None


@app.post("/api/runbook/{group}/build", dependencies=[Depends(require_passcode)])
def runbook_build(group: str, body: Build | None = None) -> dict:
    if gateway.cap_status()["reached"]:
        raise HTTPException(429, "Model-call cap reached. No further model calls will be made.")
    body = body or Build()
    with _lock:
        if _job["running"]:
            return {"started": False, "running": True}
        _job.update(running=True, group=group, stage="starting", result=None, error=None)

    def work():
        try:
            r = virtual_runbook.build(group, body.brief, {"gates": body.gates, "procedure": body.procedure,
                                                          "audit": body.audit}, lambda st: _job.update(stage=st))
            _job["result"] = {"name": r["name"]}
        except Exception as e:  # shown on screen
            _job["error"] = f"{type(e).__name__}: {e}"[:300]
        _job["running"] = False
        _job["stage"] = None

    threading.Thread(target=work, daemon=True).start()
    return {"started": True}
