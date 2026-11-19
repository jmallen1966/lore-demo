"""The data lake explorer: read-only browsing of the lake (folders, files, contents)."""
from __future__ import annotations

from fastapi import HTTPException

from ..storage import lake
from .app import app

MAX_BYTES = 2_000_000


@app.get("/api/lake/list")
def lake_list(prefix: str = "") -> dict:
    try:
        return {**lake.list_dir(prefix), "where": lake.where(), "info": lake.info()}
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/api/lake/object")
def lake_object(key: str, full: bool = False) -> dict:
    """An object's text: the first 2 MB for viewing, or all of it with full=true (for copying)."""
    if not key or ".." in key or key.startswith("/") or key.endswith("/"):
        raise HTTPException(400, "bad key")
    body = lake.get(key)
    if body is None:
        raise HTTPException(404, "no such object")
    truncated = not full and len(body) > MAX_BYTES
    return {"key": key, "uri": lake.where() + key, "size": len(body.encode()), "truncated": truncated,
            "text": body if full else body[:MAX_BYTES]}
