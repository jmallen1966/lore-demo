"""The ingest panel: find tickets, pull and fingerprint the selected ones (a background job with progress), show the
batch, clear the batch, remove incidents."""
from __future__ import annotations

import threading

from fastapi import Depends, HTTPException
from pydantic import BaseModel

from ..collection import ingest
from ..engine import incident_graph
from ..storage import incidents
from . import jobs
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
    return {"source": source, "from": opened_from, "tickets": ingest.find(source, opened_from)}


class Pull(BaseModel):
    source: str = "servicenow"
    opened_from: str
    numbers: list[str] | None = None


@app.post("/api/ingest/pull", dependencies=[Depends(require_passcode), Depends(jobs.require_capacity)])
def ingest_pull(body: Pull) -> dict:
    ingest.find(body.source, body.opened_from)   # validates the source and date before starting
    with _lock:
        if _job["running"]:
            return {"started": False, "running": True}
        _job.update(running=True, done=0, total=len(body.numbers or []), result=None, error=None)

    def progress(done: int, total: int, stage: str = "pulling") -> None:
        _job.update(done=done, total=total, stage=stage)

    def work() -> None:
        _job["result"] = incident_graph.pull(body.source, body.opened_from, body.numbers, progress)

    jobs.start(work, lambda error: _job.update(running=False, error=error))
    return {"started": True}


@app.post("/api/ingest/batch/clear", dependencies=[Depends(require_passcode)])
def ingest_batch_clear() -> dict:
    """Forget the batch and the pull's result note; nothing ingested is touched."""
    if _job["running"]:
        raise HTTPException(409, "A pull is running; wait for it to finish.")
    _job.update(result=None, error=None)
    return ingest.forget_batch()


@app.get("/api/ingest/incidents")
def ingest_incidents() -> dict:
    return {"incidents": incidents.ingested()}


class Remove(BaseModel):
    numbers: list[str]


@app.post("/api/ingest/remove", dependencies=[Depends(require_passcode)])
def ingest_remove(body: Remove) -> dict:
    if _job["running"]:
        raise HTTPException(409, "A pull is running; wait for it to finish.")
    return ingest.remove(body.numbers)
