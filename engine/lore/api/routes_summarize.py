"""Summarize: run the two passes on the saved group's selected incidents, in the background; read the results."""
from __future__ import annotations

import threading

from fastapi import HTTPException

from .. import summarize
from .app import app

_job: dict = {"running": False, "stage": None, "result": None, "error": None}
_lock = threading.Lock()


def start(group: dict) -> dict:
    """Start summarizing a saved group (called when Summarize selected saves it)."""
    with _lock:
        if _job["running"]:
            return {"started": False, "running": True}
        _job.update(running=True, stage="starting", result=None, error=None)

    def work():
        try:
            _job["result"] = summarize.run(group, lambda s: _job.update(stage=s))
        except Exception as e:  # shown on screen
            _job["error"] = f"{type(e).__name__}: {e}"[:300]
        _job["running"] = False
        _job["stage"] = None

    threading.Thread(target=work, daemon=True).start()
    return {"started": True}


@app.get("/api/summarize")
def summarize_get() -> dict:
    return {"job": dict(_job), "brief": summarize.current_brief(), "model": summarize.model()}


@app.get("/api/summarize/incident/{number}")
def summarize_incident(number: str) -> dict:
    s = summarize.summary(number)
    if s is None:
        raise HTTPException(404, "not summarized yet")
    return s
