"""The data lake explorer: read-only browsing of the lake (folders, files, contents)."""
from __future__ import annotations

from fastapi import HTTPException

from ..sources import lake
from .app import app

MAX_BYTES = 2_000_000


@app.get("/api/lake/list")
def lake_list(prefix: str = "") -> dict:
    try:
        return {**lake.list_dir(prefix), "where": lake.where(), "info": lake.info()}
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/api/lake/object")
def lake_object(key: str) -> dict:
    if not key or ".." in key or key.startswith("/") or key.endswith("/"):
        raise HTTPException(400, "bad key")
    body = lake.get(key)
    if body is None:
        raise HTTPException(404, "no such object")
    truncated = len(body) > MAX_BYTES
    return {"key": key, "uri": lake.where() + key, "size": len(body.encode()), "truncated": truncated,
            "text": body[:MAX_BYTES]}
