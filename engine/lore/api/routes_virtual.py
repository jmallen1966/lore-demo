"""The virtual runbook: one per runbook, built from the combined walks (DESIGN.md, "The virtual runbook")."""
from __future__ import annotations

import threading

from fastapi import Depends, HTTPException
from pydantic import BaseModel

from .. import llm
from ..rules import virtual
from .app import app, require_passcode

_building: dict[str, str] = {}
_lock = threading.Lock()


@app.get("/api/virtual")
def virtual_get(incident: str | None = None) -> dict:
    """The virtual runbook of this incident's runbook (else the first runbook with walks)."""
    runbooks = virtual.overview()
    key = virtual.runbook_of_incident(incident) if incident else (runbooks[0]["key"] if runbooks else None)
    row = next((r for r in runbooks if r["key"] == key), None)
    with _lock:
        state = _building.get(key or "")
    return {"key": key, "title": row["title"] if row else None, "walks": row["walks"] if row else 0,
            "runbooks": runbooks, "building": state == "building",
            "error": state if state and state != "building" else None,
            "doc": virtual.load(key) if key else None, "saved_to": virtual.location(key) if key else None,
            "model": f"{virtual.model()} × {virtual.PASSES} passes · judge {virtual.judge_model()}"}


class Build(BaseModel):
    key: str


@app.post("/api/virtual/build", dependencies=[Depends(require_passcode)])
def virtual_build(body: Build) -> dict:
    if body.key not in {r["key"] for r in virtual.overview()}:
        raise HTTPException(404, "No combined walks for that runbook yet.")
    if llm.cap_status()["reached"]:
        raise HTTPException(429, "Model-call cap reached. No further model calls will be made.")
    with _lock:
        if _building.get(body.key) == "building":
            return {"started": False, "building": True}
        _building[body.key] = "building"

    def work():
        try:
            virtual.build(body.key)
            with _lock:
                _building.pop(body.key, None)
        except Exception as e:  # shown on screen
            with _lock:
                _building[body.key] = f"stopped: {type(e).__name__}: {e}"

    threading.Thread(target=work, daemon=True).start()
    return {"started": True}
