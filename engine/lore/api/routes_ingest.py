"""The ingest panel: pull tickets from a source into the landing zone, and list what ingest holds."""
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
            "tickets": ingest.tickets(), "job": dict(_job),
            "models": {"trigger": ingest.trigger_model(), "embed": ingest.embed.model_name()},
            "stages": [{"id": "pull", "label": "Pull", "built": True},
                       {"id": "vectorize", "label": "Vectorize", "built": True},
                       {"id": "types", "label": "Find incident types", "built": False}]}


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
    try:
        return ingest.pull(body.source, body.opened_from, body.numbers)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/ingest/vectorize", dependencies=[Depends(require_passcode)])
def ingest_vectorize() -> dict:
    if llm.cap_status()["reached"]:
        raise HTTPException(429, "Model-call cap reached. No further model calls will be made.")
    with _lock:
        if _job["running"]:
            return {"started": False, "running": True}
        _job.update(running=True, stage="vectorize", done=0, total=0, result=None, error=None)

    def progress(done: int, total: int) -> None:
        _job.update(done=done, total=total)

    def work():
        try:
            _job["result"] = ingest.vectorize(progress)
        except Exception as e:  # shown on screen
            _job["error"] = f"{type(e).__name__}: {e}"
        _job["running"] = False

    threading.Thread(target=work, daemon=True).start()
    return {"started": True}


class Clear(BaseModel):
    zone: str


@app.post("/api/ingest/clear", dependencies=[Depends(require_passcode)])
def ingest_clear(body: Clear) -> dict:
    if _job["running"]:
        raise HTTPException(409, "A stage is running; wait for it to finish.")
    try:
        return ingest.clear(body.zone)
    except ValueError as e:
        raise HTTPException(400, str(e))
