"""Summaries: a saved group's newest brief, and one incident's summary. Writing them is the runbook flow's
(routes_runbook, virtual_runbook.update)."""
from __future__ import annotations

from fastapi import HTTPException

from ..collection import ingest
from ..engine import summarize
from ..storage import lake
from .app import app


@app.get("/api/summarize")
def summarize_get(group: str | None = None) -> dict:
    """The newest brief of a saved group, when one is named."""
    return {"brief": summarize.brief(group) if group else None, "model": summarize.model()}


@app.get("/api/summarize/incident/{number}")
def summarize_incident(number: str) -> dict:
    """The incident's summary as people read it: summary.md, the narrative and the table of acts."""
    text = lake.get(ingest.key(number, "summary.md"))
    if text is None:
        raise HTTPException(404, "not replayed yet")
    return {"incident": number, "summary": text}
