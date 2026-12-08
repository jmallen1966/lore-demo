"""The Learn tab: a queue of replays, each a living document worked through with an expert (engine/learn.py). The
AI's walk runs in the background; the screen asks again until it is ready."""
from __future__ import annotations

import threading

from fastapi import Depends, HTTPException
from pydantic import BaseModel

from ..collection import ingest
from ..engine import learn, references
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
        rv = references.view(n, est)
        rows.append({"number": n, "opened_at": t.get("opened_at"), "short_description": t.get("short_description"),
                     **learn.progress(n), "refs": {k: rv[k] for k in ("stage", "names", "count", "to_confirm", "to_place")},
                     "job": _jobs.get(n) or _jobs.get(f"{n}:refs")})
    return {"incidents": sorted(rows, key=lambda r: r.get("opened_at") or "")}


@app.get("/api/learn/{number}")
def learn_get(number: str) -> dict:
    return {**learn.view(number), "job": _jobs.get(number), "refs": references.view(number),
            "refs_job": _jobs.get(f"{number}:refs")}


@app.post("/api/learn/{number}/walk", dependencies=[Depends(require_passcode)])
def learn_walk(number: str) -> dict:
    return _start(number, number, learn.make_draft)


def _next_ai(number: str) -> None:
    """The AI works the references' next step as soon as it opens: the things once the ids are confirmed, where
    they go once every thing is confirmed."""
    v = references.view(number)
    if v["stage"] == 2 and not v["grouped"]:
        _start(f"{number}:refs", number, references.make_groups)
    elif v["stage"] == 3 and not v["placing_made"]:
        _start(f"{number}:refs", number, references.make_places)


@app.post("/api/learn/{number}/refs/walk", dependencies=[Depends(require_passcode)])
def learn_refs_walk(number: str) -> dict:
    _next_ai(number)
    return {"job": _jobs.get(f"{number}:refs")}


def _do(number: str, f, *a):
    try:
        out = f(number, *a)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    _next_ai(number)
    return out


class Ids(BaseModel):
    picks: dict[str, str] = {}


@app.post("/api/learn/{number}/refs/ids", dependencies=[Depends(require_passcode)])
def learn_refs_ids(number: str, body: Ids, by: str = Depends(signed_in)) -> dict:
    return _do(number, references.confirm_ids, body.picks, by)


class Thing(BaseModel):
    gkey: str


@app.post("/api/learn/{number}/refs/agree", dependencies=[Depends(require_passcode)])
def learn_refs_agree(number: str, body: Thing, by: str = Depends(signed_in)) -> dict:
    return _do(number, references.agree_group, body.gkey, by)


class Move(BaseModel):
    keys: list[str]
    to: str


@app.post("/api/learn/{number}/refs/move", dependencies=[Depends(require_passcode)])
def learn_refs_move(number: str, body: Move, by: str = Depends(signed_in)) -> dict:
    return _do(number, references.move_names, body.keys, body.to, by)


class Place(BaseModel):
    gkey: str
    how: str
    pick: str


@app.post("/api/learn/{number}/refs/place", dependencies=[Depends(require_passcode)])
def learn_refs_place(number: str, body: Place, by: str = Depends(signed_in)) -> dict:
    """A thing placed; names added as aliases on a graph thing mean the estate is built again."""
    d = _do(number, references.decide_place, body.gkey, body.how, body.pick, by)
    if d.get("aliases"):
        from .routes_estate import start_build
        start_build()
    return d


class ThingChat(BaseModel):
    gkey: str
    suggestion: dict | None = None
    messages: list[dict]


@app.post("/api/learn/{number}/refs/chat", dependencies=[Depends(require_passcode)])
def learn_refs_chat(number: str, body: ThingChat, by: str = Depends(signed_in)) -> dict:
    try:
        return references.chat(number, body.gkey, body.suggestion,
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
