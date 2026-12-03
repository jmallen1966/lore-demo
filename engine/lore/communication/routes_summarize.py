"""One incident's replay for people."""
from __future__ import annotations

from fastapi import HTTPException

from .app import app


@app.get("/api/summarize/incident/{number}")
def summarize_incident(number: str) -> dict:
    """The incident's replay for people, replay.md, as written."""
    from ..collection import ingest
    from ..storage import lake
    text = lake.get(ingest.key(number, "replay.md"))
    if text is None:
        raise HTTPException(404, "not replayed yet")
    return {"incident": number, "summary": text}
