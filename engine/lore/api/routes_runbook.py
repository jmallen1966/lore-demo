"""The virtual runbook tab: the saved groups, building a group's runbook in the background, reading it."""
from __future__ import annotations

import threading

from fastapi import Depends, HTTPException

from .. import llm, runbook
from .app import app, require_passcode

_job: dict = {"running": False, "group": None, "stage": None, "result": None, "error": None}
_lock = threading.Lock()


@app.get("/api/runbook")
def runbook_get(group: str | None = None) -> dict:
    """The saved groups with their brief and runbook status, the build job, and a group's runbook if named."""
    return {"groups": runbook.groups(), "job": dict(_job), "model": runbook.model(),
            "runbook": runbook.current(group) if group else None}


@app.post("/api/runbook/{group}/build", dependencies=[Depends(require_passcode)])
def runbook_build(group: str) -> dict:
    if llm.cap_status()["reached"]:
        raise HTTPException(429, "Model-call cap reached. No further model calls will be made.")
    with _lock:
        if _job["running"]:
            return {"started": False, "running": True}
        _job.update(running=True, group=group, stage="starting", result=None, error=None)

    def work():
        try:
            r = runbook.build(group, lambda st: _job.update(stage=st))
            _job["result"] = {"version": r["version"], "reused": bool(r.get("reused")), "check": r["check"]}
        except Exception as e:  # shown on screen
            _job["error"] = f"{type(e).__name__}: {e}"[:300]
        _job["running"] = False
        _job["stage"] = None

    threading.Thread(target=work, daemon=True).start()
    return {"started": True}
