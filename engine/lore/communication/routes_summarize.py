"""One incident's replay for people."""
from __future__ import annotations

from fastapi import HTTPException

from ..storage import incidents, lake
from .app import app


@app.get("/api/summarize/incident/{number}")
def summarize_incident(number: str) -> dict:
    """The incident's replay for people, replay.md, as written."""
    text = lake.get(incidents.key(number, "replay.md"))
    if text is None:
        raise HTTPException(404, "not replayed yet")
    return {"incident": number, "summary": text}
