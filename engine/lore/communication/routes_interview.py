"""The Ask the experts tab: a type's expert interviews, starting one, the expert's next message and the
interviewer's reply, and pausing. Each reply waits for the interviewer (one model call, or a few when it uses its
tools)."""
from __future__ import annotations

from fastapi import Depends, HTTPException
from pydantic import BaseModel

from ..engine import experts, gateway, interview
from .app import app, require_passcode


def _guard(fn):
    try:
        return fn()
    except ValueError as e:
        raise HTTPException(409, str(e))


def _cap():
    if gateway.cap_status()["reached"]:
        raise HTTPException(429, "Model-call cap reached. No further model calls will be made.")


@app.get("/api/experts")
def experts_list() -> dict:
    """The people who can sit an interview, each with their title."""
    return {"experts": experts.people()}


@app.get("/api/interview/{gid}")
def interview_get(gid: str) -> dict:
    """The interview to resume, if any, and the type's earlier interviews by name."""
    s = interview.current(gid)
    return {"current": interview.view(s) if s else None, "sessions": interview.sessions(gid)}


@app.get("/api/interview/{gid}/{sid}")
def interview_one(gid: str, sid: str) -> dict:
    s = interview.load(gid, sid)
    if s is None:
        raise HTTPException(404, "no such interview")
    return interview.view(s)


class Start(BaseModel):
    name: str
    role: str


@app.post("/api/interview/{gid}/start", dependencies=[Depends(require_passcode)])
def interview_start(gid: str, body: Start) -> dict:
    _cap()
    return _guard(lambda: interview.start(gid, body.name, body.role))


class Say(BaseModel):
    text: str


@app.post("/api/interview/{gid}/{sid}/say", dependencies=[Depends(require_passcode)])
def interview_say(gid: str, sid: str, body: Say) -> dict:
    if not body.text.strip():
        raise HTTPException(400, "say something")
    _cap()
    return _guard(lambda: interview.say(gid, sid, body.text))


@app.post("/api/interview/{gid}/{sid}/pause", dependencies=[Depends(require_passcode)])
def interview_pause(gid: str, sid: str) -> dict:
    return interview.view(_guard(lambda: interview.pause(gid, sid)))
