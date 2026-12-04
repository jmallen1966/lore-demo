"""The Learn tab: a queue of replays, each a living document worked through with an expert (engine/learn.py). The
AI's walk runs in the background; the screen asks again until it is ready."""
from __future__ import annotations

import threading

from fastapi import Depends, HTTPException
from pydantic import BaseModel

from ..collection import ingest
from ..engine import learn
from .app import app, require_passcode
from .routes_estate import signed_in

# Walks running or failed since the server started, by incident: {state: walking | failed, error}.
_jobs: dict[str, dict] = {}
_lock = threading.Lock()


def _run(number: str) -> None:
    try:
        learn.make_draft(number)
        with _lock:
            _jobs.pop(number, None)
    except Exception as e:  # noqa: BLE001
        with _lock:
            _jobs[number] = {"state": "failed", "error": f"{type(e).__name__}: {e}"[:400]}


@app.get("/api/learn")
def learn_queue() -> dict:
    """The replays waiting for an expert, each with how many of its steps are decided."""
    rows = []
    for t in ingest.ingested():
        n = t["number"]
        if not ingest._summarized(n):
            continue
        rows.append({"number": n, "opened_at": t.get("opened_at"), "short_description": t.get("short_description"),
                     **learn.progress(n), "job": _jobs.get(n)})
    return {"incidents": sorted(rows, key=lambda r: r.get("opened_at") or "")}


@app.get("/api/learn/{number}")
def learn_get(number: str) -> dict:
    return {**learn.view(number), "job": _jobs.get(number)}


@app.post("/api/learn/{number}/walk", dependencies=[Depends(require_passcode)])
def learn_walk(number: str) -> dict:
    with _lock:
        if (_jobs.get(number) or {}).get("state") == "walking":
            return {"job": _jobs[number]}
        _jobs[number] = {"state": "walking", "error": None}
    threading.Thread(target=_run, args=(number,), daemon=True).start()
    return {"job": _jobs[number]}


class Decide(BaseModel):
    step: str
    how: str
    row: dict


@app.post("/api/learn/{number}/decide", dependencies=[Depends(require_passcode)])
def learn_decide(number: str, body: Decide, by: str = Depends(signed_in)) -> dict:
    try:
        return learn.decide(number, body.step, body.how, body.row, by)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


class Chat(BaseModel):
    step: str
    row: dict
    messages: list[dict]


@app.post("/api/learn/{number}/chat", dependencies=[Depends(require_passcode)])
def learn_chat(number: str, body: Chat, by: str = Depends(signed_in)) -> dict:
    return learn.chat(number, body.step, body.row, [{"role": m.get("role", by), "text": m.get("text", "")}
                                                    for m in body.messages])
