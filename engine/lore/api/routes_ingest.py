"""The ingest panel: find tickets, pull and fingerprint the selected ones (a background job with progress), show the
batch, clear to replay."""
from __future__ import annotations

import threading

from fastapi import Depends, HTTPException
from pydantic import BaseModel

from .. import ingest, llm
from .app import app, require_passcode

_job: dict = {"running": False, "stage": None, "done": 0, "total": 0, "result": None, "error": None}
_lock = threading.Lock()


@app.get("/api/ingest")
def ingest_get() -> dict:
    return {"sources": [{"id": k, "label": v["label"], **ingest.source_range(k)} for k, v in ingest.SOURCES.items()],
            "batch": ingest.batch(), "tickets": ingest.tickets(), "job": dict(_job),
            "stages": [{"id": "pull", "label": "Pull", "built": True}]}


@app.get("/api/ingest/find")
def ingest_find(opened_from: str, source: str = "servicenow") -> dict:
    try:
        return {"source": source, "from": opened_from, "tickets": ingest.find(source, opened_from)}
    except ValueError as e:
        raise HTTPException(400, str(e))


class Pull(BaseModel):
    source: str = "servicenow"
    opened_from: str
    numbers: list[str] | None = None


@app.post("/api/ingest/pull", dependencies=[Depends(require_passcode)])
def ingest_pull(body: Pull) -> dict:
    if llm.cap_status()["reached"]:
        raise HTTPException(429, "Model-call cap reached. No further model calls will be made.")
    try:
        ingest.find(body.source, body.opened_from)   # validates the source and date before starting
    except ValueError as e:
        raise HTTPException(400, str(e))
    with _lock:
        if _job["running"]:
            return {"started": False, "running": True}
        _job.update(running=True, done=0, total=len(body.numbers or []), result=None, error=None)

    def progress(done: int, total: int, stage: str = "pulling") -> None:
        _job.update(done=done, total=total, stage=stage)

    def work():
        try:
            _job["result"] = ingest.pull(body.source, body.opened_from, body.numbers, progress)
        except Exception as e:  # shown on screen
            _job["error"] = f"{type(e).__name__}: {e}"
        _job["running"] = False

    threading.Thread(target=work, daemon=True).start()
    return {"started": True}


@app.post("/api/ingest/batch/clear", dependencies=[Depends(require_passcode)])
def ingest_batch_clear() -> dict:
    """Forget the batch and the pull's result note; nothing ingested is touched."""
    if _job["running"]:
        raise HTTPException(409, "A pull is running; wait for it to finish.")
    _job.update(result=None, error=None)
    return ingest.forget_batch()


@app.post("/api/ingest/clear", dependencies=[Depends(require_passcode)])
def ingest_clear() -> dict:
    if _job["running"]:
        raise HTTPException(409, "A pull is running; wait for it to finish.")
    _job.update(result=None, error=None)
    return ingest.clear()


@app.get("/api/ingest/incidents")
def ingest_incidents() -> dict:
    return {"incidents": ingest.ingested()}


class Remove(BaseModel):
    numbers: list[str]


@app.post("/api/ingest/remove", dependencies=[Depends(require_passcode)])
def ingest_remove(body: Remove) -> dict:
    if _job["running"]:
        raise HTTPException(409, "A pull is running; wait for it to finish.")
    try:
        return ingest.remove(body.numbers)
    except ValueError as e:
        raise HTTPException(400, str(e))
