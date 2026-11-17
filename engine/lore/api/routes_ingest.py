"""The ingest panel: pull tickets from a source into the landing zone, and list what ingest holds."""
from __future__ import annotations

from fastapi import Depends, HTTPException
from pydantic import BaseModel

from .. import ingest
from .app import app, require_passcode


@app.get("/api/ingest")
def ingest_get() -> dict:
    return {"sources": [{"id": k, "label": v["label"], **ingest.source_range(k)} for k, v in ingest.SOURCES.items()],
            "tickets": ingest.tickets(),
            "stages": [{"id": "pull", "label": "Pull", "built": True},
                       {"id": "vectorize", "label": "Vectorize", "built": False},
                       {"id": "types", "label": "Find incident types", "built": False}]}


class Pull(BaseModel):
    source: str = "servicenow"
    opened_from: str
    opened_to: str


@app.post("/api/ingest/pull", dependencies=[Depends(require_passcode)])
def ingest_pull(body: Pull) -> dict:
    try:
        return ingest.pull(body.source, body.opened_from, body.opened_to)
    except ValueError as e:
        raise HTTPException(400, str(e))
