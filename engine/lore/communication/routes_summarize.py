"""Summaries: a saved group's newest brief, and one incident's summary. Writing them is the runbook flow's
(routes_runbook, virtual_runbook.update)."""
from __future__ import annotations

from fastapi import HTTPException

from ..engine import summarize
from .app import app


@app.get("/api/summarize")
def summarize_get(group: str | None = None) -> dict:
    """The newest brief of a saved group, when one is named."""
    return {"brief": summarize.brief(group) if group else None, "model": summarize.model()}


@app.get("/api/summarize/incident/{number}")
def summarize_incident(number: str) -> dict:
    """The incident's summary as people read it, laid out by code from replay.json: the narrative, the guardrails,
    the forks and the table of acts."""
    from ..engine import source_extract
    rep = source_extract.load(number)
    text = source_extract.summary_text(rep) if rep else None
    if text is None:
        raise HTTPException(404, "not replayed yet")
    return {"incident": number, "summary": text}
