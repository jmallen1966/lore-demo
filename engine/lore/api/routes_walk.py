"""The runbook walk, live: start a walk for one incident and follow it step by step."""
from __future__ import annotations

import threading

from fastapi import Depends, HTTPException
from pydantic import BaseModel

from .. import llm
from ..incidents import working_incidents
from ..rules import walk
from ..store import get_store
from .app import app, require_passcode

_running: dict[str, str] = {}
_lock = threading.Lock()


@app.get("/api/walk")
def walk_list() -> dict:
    store = get_store()
    rows = []
    for inc in working_incidents():
        meta = store.read_json(inc, "meta.json")
        w = walk.load(inc)
        rows.append({"id": inc, "title": meta["title"], "date": meta["start"][:10],
                     "status": w["status"] if w else "not walked", "running": inc in _running})
    m = walk.models_for(None)
    models = (f"{m['reconstruct']} for every call" if len(set(m.values())) == 1 else
              f"{m['reconstruct']} (reconstruct) · {m['steps']} (step checks) · {m['outcome']} (outcome)")
    return {"incidents": rows, "model": f"{models} · {walk.RUNS} runs per incident",
            "effort": walk.effort()}


@app.get("/api/walk/{incident_id}")
def walk_get(incident_id: str) -> dict:
    if incident_id not in working_incidents():
        raise HTTPException(404, "Walks read only working-set incidents.")
    w = walk.load(incident_id)
    with _lock:
        err = _running.get(incident_id) if incident_id in _running and _running[incident_id] != "running" else None
    base = {"incident": incident_id, "error": err, "saved_to": walk.output_location(incident_id), "runs": walk.RUNS}
    if w is None:
        return {**base, "status": "not walked", "output": None, "saved": False}
    # Saved before the three runs (or in an earlier format): walk it again to see it.
    if w.get("format") != walk.FORMAT or not isinstance(w.get("runs"), int):
        return {**base, "status": w.get("status"), "old_format": True, "running": incident_id in _running,
                "output": None, "saved": False}
    running = incident_id in _running or w.get("status") == "running"
    if w.get("status") == "done":
        saved = walk.load_output(incident_id)
        if saved and saved.get("format") != walk.FORMAT:
            saved = None
        output = saved or w.get("output")
    else:
        saved, output = None, walk.run_output(incident_id, 1)   # run 1, building as it walks
    return {**base, "status": w["status"], "stage": walk.progress(incident_id) if running else w.get("stage"),
            "running": running, "errors": w.get("errors", []), "seconds": w.get("seconds"), "calls": w.get("calls"),
            "live": w.get("live"), "usage": w.get("usage", []), "usage_totals": w.get("usage_totals"),
            "output": output, "saved": saved is not None, "combined": w.get("status") == "done"}


class RunWalk(BaseModel):
    live: bool = True


@app.post("/api/walk/clear-all", dependencies=[Depends(require_passcode)])
def walk_clear_all() -> dict:
    if _running:
        raise HTTPException(409, "A walk is running; wait for it to finish.")
    return {"cleared": [walk.clear(i) for i in working_incidents()]}


@app.post("/api/walk/{incident_id}/clear", dependencies=[Depends(require_passcode)])
def walk_clear(incident_id: str) -> dict:
    if incident_id not in working_incidents():
        raise HTTPException(404, "Walks read only working-set incidents.")
    if incident_id in _running:
        raise HTTPException(409, "This walk is running; wait for it to finish.")
    return walk.clear(incident_id)


@app.post("/api/walk/{incident_id}/run", dependencies=[Depends(require_passcode)])
def walk_run(incident_id: str, body: RunWalk | None = None) -> dict:
    live = True if body is None else body.live
    if incident_id not in working_incidents():
        raise HTTPException(404, "Walks read only working-set incidents.")
    if llm.cap_status()["reached"]:
        raise HTTPException(429, "Model-call cap reached. No further model calls will be made.")
    with _lock:
        if _running.get(incident_id) == "running":
            return {"started": False, "running": True}
        _running[incident_id] = "running"

    def work():
        try:
            walk.walk_runs(incident_id, use_cache=not live)
            with _lock:
                _running.pop(incident_id, None)
        except Exception as e:  # shown on screen
            w = walk.load(incident_id)
            if w:
                w["status"], w["stage"] = "error", f"stopped: {type(e).__name__}: {e}"
                walk._save(w)
            with _lock:
                _running.pop(incident_id, None)

    threading.Thread(target=work, daemon=True).start()
    return {"started": True}
