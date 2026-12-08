"""The Onboarding tab: a person and the onboarding agent agree how to read one data source, step by step
(engine/onboarding.py). The model's steps (research, a draft and its questions) run in the background, one at a time
per source; the page looks again while one runs."""
from __future__ import annotations

import threading

from fastapi import Depends, HTTPException
from pydantic import BaseModel

from ..collection import adapters
from ..engine import gateway, onboarding
from .app import app, require_passcode
from .routes_estate import signed_in

try:
    onboarding.added()       # the sources added on the tab, known to the Estate tab too
except Exception:  # noqa: BLE001  (the lake may not be reachable yet; the tab registers them again when opened)
    pass

# The model step running or last run, by source: {what, running, error}.
_jobs: dict[str, dict] = {}
_lock = threading.Lock()


def _run(source: str, what: str, fn, *args) -> None:
    try:
        fn(source, *args)
        _jobs[source].update(running=False, error=None)
    except Exception as e:  # noqa: BLE001
        _jobs[source].update(running=False, error=f"{type(e).__name__}: {e}")


def _start(source: str, what: str, fn, *args) -> dict:
    if gateway.cap_status()["reached"]:
        raise HTTPException(429, "Model-call cap reached. No further model calls will be made.")
    with _lock:
        if _jobs.get(source, {}).get("running"):
            raise HTTPException(409, f"{_jobs[source]['what']} is still running")
        _jobs[source] = {"what": what, "running": True, "error": None}
    threading.Thread(target=_run, args=(source, what, fn, *args), daemon=True).start()
    return {"started": what}


def _known(source: str) -> None:
    onboarding.added()
    if source not in adapters.SOURCES:
        raise HTTPException(404, f"no source {source}")


def _do(fn, *args):
    try:
        return fn(*args)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/api/onboarding")
def onboarding_list() -> dict:
    return {"sources": [{**s, "job": _jobs.get(s["source"])} for s in onboarding.sources()],
            "models": onboarding.models()}


@app.get("/api/onboarding/{source}")
def onboarding_get(source: str) -> dict:
    _known(source)
    return {"source": source, "label": adapters.LABELS[source], "state": onboarding.current(source),
            "pulls": onboarding.pulls(source), "can_pull": source in adapters.FEEDS, "job": _jobs.get(source),
            "models": onboarding.models()}


class NewSource(BaseModel):
    label: str
    about: str = ""


@app.post("/api/onboarding/new", dependencies=[Depends(require_passcode)])
def onboarding_new(body: NewSource) -> dict:
    return {"source": _do(onboarding.add, body.label, body.about)}


@app.post("/api/onboarding/{source}/start", dependencies=[Depends(require_passcode)])
def onboarding_start(source: str, by: str = Depends(signed_in)) -> dict:
    """Start onboarding the source from scratch, and its research."""
    _known(source)
    if _jobs.get(source, {}).get("running"):
        raise HTTPException(409, f"{_jobs[source]['what']} is still running")
    _do(onboarding.start, source, by)
    return _start(source, "research", onboarding.research)


class Correction(BaseModel):
    correction: str | None = None


@app.post("/api/onboarding/{source}/research", dependencies=[Depends(require_passcode)])
def onboarding_research(source: str, body: Correction) -> dict:
    _known(source)
    _do(onboarding.need, source)
    return _start(source, "research", onboarding.research, body.correction)


class Step(BaseModel):
    step: str


@app.post("/api/onboarding/{source}/agree", dependencies=[Depends(require_passcode)])
def onboarding_agree(source: str, body: Step) -> dict:
    _known(source)
    return _do(onboarding.agree, source, body.step)


@app.post("/api/onboarding/{source}/sample/pull", dependencies=[Depends(require_passcode)])
def onboarding_pull(source: str) -> dict:
    _known(source)
    return _do(onboarding.pull_now, source)


class UsePull(BaseModel):
    pull: str


@app.post("/api/onboarding/{source}/sample/use", dependencies=[Depends(require_passcode)])
def onboarding_use(source: str, body: UsePull) -> dict:
    _known(source)
    return _do(onboarding.use_pull, source, body.pull)


class Files(BaseModel):
    files: dict[str, str]


@app.post("/api/onboarding/{source}/sample/files", dependencies=[Depends(require_passcode)])
def onboarding_files(source: str, body: Files) -> dict:
    _known(source)
    return _do(onboarding.add_files, source, body.files)


class Answers(BaseModel):
    answers: dict[str, str] = {}
    note: str | None = None


@app.post("/api/onboarding/{source}/mapping", dependencies=[Depends(require_passcode)])
def onboarding_mapping(source: str, body: Answers) -> dict:
    """The next draft: the first from the sample and the research, each next one from the person's answers."""
    _known(source)
    st = _do(onboarding.need, source)
    if not st["sample"]["agreed"]:
        raise HTTPException(400, "agree the sample first")
    return _start(source, "mapping", onboarding.draft, body.answers, body.note)


@app.post("/api/onboarding/{source}/test", dependencies=[Depends(require_passcode)])
def onboarding_test(source: str) -> dict:
    _known(source)
    return _do(onboarding.test, source)


@app.post("/api/onboarding/{source}/approve", dependencies=[Depends(require_passcode)])
def onboarding_approve(source: str, by: str = Depends(signed_in)) -> dict:
    _known(source)
    return _do(onboarding.approve, source, by)
