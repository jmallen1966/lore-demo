"""The Virtual runbook tab: the saved types, one type with its incidents (each one's closeness, whether its newest
build read it, the other types it is also in) and those that could join it, the one flow that brings a type's
virtual runbook up to date (in the background), and reading the builds."""
from __future__ import annotations

import threading

from fastapi import Depends, HTTPException
from pydantic import BaseModel

from ..engine import catalogue, gateway, incident_types, lifecycle, virtual_runbook
from .app import app, require_passcode
from .routes_catalogue import _incidents

_job: dict = {"running": False, "group": None, "stage": None, "result": None, "error": None}
_lock = threading.Lock()


@app.get("/api/runbook")
def runbook_get(group: str | None = None, build: str | None = None) -> dict:
    """The saved groups and the flow's job; for a named group, its builds (without texts), one build in full (the
    named one, or the newest), and whether the newest is up to date."""
    out = {"groups": virtual_runbook.groups(), "job": dict(_job), "builds": [], "build": None, "fresh": None}
    if group and incident_types.saved(group):
        names = virtual_runbook.names(group)
        labels = lifecycle.states(group)
        out["builds"] = [{**virtual_runbook.summary(group, n),
                          "labels": {a: labels.get(n, {}).get(a, "draft") for a in lifecycle.ARTEFACTS}} for n in names]
        out["build"] = virtual_runbook.load(group, build)
        if out["build"]:
            out["build"]["labels"] = {a: labels.get(out["build"]["name"], {}).get(a, "draft") for a in lifecycle.ARTEFACTS}
        out["current"] = {a: lifecycle.current(group, a, names) for a in lifecycle.ARTEFACTS}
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
    want = set(rec["members"]) | {s["number"] for s in sugg}
    built: list[str] = []
    names = virtual_runbook.names(group)
    if names:
        b = virtual_runbook._get(group, names[0], "brief") or {}
        built = b.get("of") or b.get("incidents") or []
    others = [t for t in catalogue.types() if t["id"] != group]
    return {"group": {k: v for k, v in rec.items() if k != "vector"}, "suggestions": sugg,
            "scores": catalogue.scores(group), "built": built,
            "shared": {n: [t["label"] for t in others if n in t["members"]] for n in rec["members"]},
            "others": [{"id": t["id"], "label": t["label"]} for t in others],
            "incidents": _incidents(want)}


class Flow(BaseModel):
    group: str                          # the type to build
    selected: list[str]                 # the incidents the runbook is to be built from
    rebuild: bool = False               # a new build even when the newest is up to date


@app.post("/api/runbook/flow", dependencies=[Depends(require_passcode)])
def runbook_flow(body: Flow) -> dict:
    """Save which of the type's incidents to build from, then bring its virtual runbook up to date in the
    background: summaries, brief, gates, procedure, audit, joined. Only what changed is written again."""
    if gateway.cap_status()["reached"]:
        raise HTTPException(429, "Model-call cap reached. No further model calls will be made.")
    with _lock:
        if _job["running"]:
            return {"started": False, "running": True}
        _job.update(running=True, group=body.group, stage="saving the group", result=None, error=None)
    try:
        rec = incident_types.add_to(body.group, body.selected)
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
