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


def _run(job: str, number: str, make) -> None:
    try:
        make(number)
        with _lock:
            _jobs.pop(job, None)
    except Exception as e:  # noqa: BLE001
        with _lock:
            _jobs[job] = {"state": "failed", "error": f"{type(e).__name__}: {e}"[:400]}


def _start(job: str, number: str, make) -> dict:
    with _lock:
        if (_jobs.get(job) or {}).get("state") == "walking":
            return {"job": _jobs[job]}
        _jobs[job] = {"state": "walking", "error": None}
    threading.Thread(target=_run, args=(job, number, make), daemon=True).start()
    return {"job": _jobs[job]}


@app.get("/api/learn")
def learn_queue() -> dict:
    """The replays waiting for an expert, each with how many of its steps are decided."""
    rows = []
    est = learn.estate()
    for t in ingest.ingested():
        n = t["number"]
        if not ingest._summarized(n):
            continue
        tv = learn.things_view(n, est)
        rows.append({"number": n, "opened_at": t.get("opened_at"), "short_description": t.get("short_description"),
                     **learn.progress(n), "things": tv["total"], "things_placed": tv["placed"],
                     "job": _jobs.get(n) or _jobs.get(f"{n}:things")})
    return {"incidents": sorted(rows, key=lambda r: r.get("opened_at") or "")}


@app.get("/api/learn/{number}")
def learn_get(number: str) -> dict:
    return {**learn.view(number), "job": _jobs.get(number), "things": learn.things_view(number),
            "things_job": _jobs.get(f"{number}:things")}


@app.post("/api/learn/{number}/walk", dependencies=[Depends(require_passcode)])
def learn_walk(number: str) -> dict:
    return _start(number, number, learn.make_draft)


@app.post("/api/learn/{number}/things/walk", dependencies=[Depends(require_passcode)])
def learn_things_walk(number: str) -> dict:
    return _start(f"{number}:things", number, learn.make_things)


class DecideThing(BaseModel):
    key: str
    how: str
    pick: str


@app.post("/api/learn/{number}/things/decide", dependencies=[Depends(require_passcode)])
def learn_things_decide(number: str, body: DecideThing, by: str = Depends(signed_in)) -> dict:
    """A name decided; a match to a thing on the estate adds the name as its alias, so the estate is built again."""
    try:
        d = learn.decide_thing(number, body.key, body.how, body.pick, by)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    if d.get("alias"):
        from .routes_estate import start_build
        start_build()
    return d


class ThingChat(BaseModel):
    key: str
    suggestion: dict | None = None
    messages: list[dict]


@app.post("/api/learn/{number}/things/chat", dependencies=[Depends(require_passcode)])
def learn_things_chat(number: str, body: ThingChat, by: str = Depends(signed_in)) -> dict:
    try:
        return learn.chat_thing(number, body.key, body.suggestion,
                                [{"role": m.get("role", by), "text": m.get("text", "")} for m in body.messages])
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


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
