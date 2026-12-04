"""The Estate tab: each source's state, what needs a person (adapter versions to approve; matches and conflicts once
the sources are joined), and what changed with each load (collection/adapters.py, engine/adapter_builder.py)."""
from __future__ import annotations

import json
import threading

import yaml
from fastapi import Depends, Header, HTTPException
from pydantic import BaseModel

from ..collection import adapters, estate as feeds
from ..engine import adapter_builder, estate_build, gateway
from ..storage import lake
from .app import app, require_passcode


def _report(source: str, stamp: str) -> dict | None:
    base, _ = adapters.SOURCES[source]
    body = lake.get(f"{base}/mapped-{stamp}/load-report.json")
    return json.loads(body) if body else None


def _summary(r: dict) -> dict:
    """A load in a few numbers: what it made, whether it is clean, and what moved since the load before."""
    since = r.get("since_last")
    return {"ok": r["ok"], "why": r["why"], "adapter": r.get("adapter"), "pull": r.get("pull"),
            "nodes": sum(r["counts"]["nodes"].values()), "edges": sum(r["counts"]["edges"].values()),
            "by_type": r["counts"]["nodes"],
            "new": since["new"]["count"] if since else None, "gone": since["gone"]["count"] if since else None}


def _changes(adapter_text: str) -> list[str]:
    try:
        return list((yaml.safe_load(adapter_text) or {}).get("changes") or [])
    except yaml.YAMLError:
        return []


# Pulls running or finished since the server started, by source: {state: pulling | loading | done | failed, error}.
_pulls: dict[str, dict] = {}
_lock = threading.Lock()


# The estate build (engine/estate_build.py): one at a time; asked for again while it runs, it runs once more after.
_build: dict = {"state": None, "stage": None, "error": None, "again": False}


def _run_build() -> None:
    while True:
        try:
            estate_build.build(lambda st: _build.update(stage=st))
            _build.update(state="done", stage=None, error=None)
        except Exception as e:  # noqa: BLE001
            _build.update(state="failed", stage=None, error=f"{type(e).__name__}: {e}")
        with _lock:
            if not _build["again"]:
                return
            _build.update(again=False, state="running", stage=None)


def start_build() -> bool:
    """Start a build, or ask the running one to run once more. True when one was started."""
    with _lock:
        if _build["state"] == "running":
            _build["again"] = True
            return False
        _build.update(state="running", stage=None, error=None, again=False)
    threading.Thread(target=_run_build, daemon=True).start()
    return True


def _pull(source: str) -> None:
    """Pull the source's feed into the lake, then load it through its adapter (the AI writes a new version only when
    the load calls for it)."""
    try:
        feeds.seed(only=[adapters.FEEDS[source]])
        _pulls[source]["state"] = "loading"
        report = adapter_builder.load(source)
        _pulls[source]["state"] = "done"
        if report["ok"]:          # a clean load goes on into the estate
            start_build()
    except Exception as e:  # noqa: BLE001
        _pulls[source].update(state="failed", error=f"{type(e).__name__}: {e}")


class Pull(BaseModel):
    sources: list[str] | None = None


@app.post("/api/estate/pull", dependencies=[Depends(require_passcode)])
def estate_pull(body: Pull) -> dict:
    """Pull and load the sources named (default: all), each in the background; one at a time per source."""
    if gateway.cap_status()["reached"]:
        raise HTTPException(429, "Model-call cap reached. No further model calls will be made.")
    names = body.sources or list(adapters.SOURCES)
    bad = [s for s in names if s not in adapters.SOURCES]
    if bad:
        raise HTTPException(404, f"no source {', '.join(bad)}")
    started = []
    with _lock:
        for s in names:
            if _pulls.get(s, {}).get("state") in ("pulling", "loading"):
                continue
            _pulls[s] = {"state": "pulling", "error": None}
            threading.Thread(target=_pull, args=(s,), daemon=True).start()
            started.append(s)
    return {"started": started}


@app.get("/api/estate")
def estate() -> dict:
    sources, needs, changes = [], [], []
    for s, label in adapters.LABELS.items():
        pulls, loads = adapters.pulls(s), adapters.loads(s)
        versions, decided = adapters.adapter_versions(s), adapters.decisions(s)
        reports = {st: _report(s, st) for st in loads}
        last = reports[loads[-1]] if loads else None
        adapter = versions[-1] if versions else None
        sources.append({"source": s, "label": label, "pull": pulls[-1] if pulls else None,
                        "adapter": adapter, "adapter_state": decided.get(adapter, "proposed") if adapter else None,
                        "load": loads[-1] if loads else None, "last": _summary(last) if last else None,
                        "pulling": dict(_pulls[s]) if s in _pulls else None})
        for v in versions[-1:]:   # only the newest waits; an older one nobody decided on is superseded by it
            if v not in decided:
                text = lake.get(f"adapters/{s}/{v}") or ""
                ch = _changes(text)
                needs.append({"kind": "adapter", "source": s, "label": label, "adapter": v,
                              "first": len(versions) == 1 or v == versions[0],
                              "change": ch[0] if ch else None})
        for st, r in reports.items():
            if r:
                changes.append({"source": s, "label": label, "load": st, **_summary(r),
                                "new_adapter": r.get("new_adapter", False)})
    changes.sort(key=lambda c: c["load"], reverse=True)
    needs += estate_build.needs()
    last = estate_build.last_build()
    return {"sources": sources, "needs": needs, "changes": changes,
            "build": {**{k: v for k, v in _build.items() if k != "again"},
                      "last": (last or {}).get("summary")}}


@app.post("/api/estate/build", dependencies=[Depends(require_passcode)])
def estate_build_now() -> dict:
    if gateway.cap_status()["reached"]:
        raise HTTPException(429, "Model-call cap reached. No further model calls will be made.")
    return {"started": start_build()}


@app.get("/api/estate/graph")
def estate_graph_get() -> dict:
    from ..storage import estate_graph
    last = estate_build.last_build()
    return {**estate_graph.get().read(), "build": (last or {}).get("summary"),
            "running": _build["state"] == "running"}


class EstateDecision(BaseModel):
    kind: str
    key: str
    value: str
    about: str | None = None


def signed_in(x_lore_user: str | None = Header(default=None)) -> str:
    """Who is signed in: the name the sign-in screen sends with every request (a named sign-in, for now)."""
    name = (x_lore_user or "").strip()
    if not name:
        raise HTTPException(401, "Sign in first: your name goes with every decision.")
    return name


@app.post("/api/estate/decide", dependencies=[Depends(require_passcode)])
def estate_decide_match(body: EstateDecision, by: str = Depends(signed_in)) -> dict:
    """A person settles an unsure match (same | different) or a disagreement (a choice), adds an alias to a thing, or
    verifies a card (or takes it back); the estate is rebuilt, with no new model calls for what hasn't changed."""
    try:
        when_ = estate_build.decide(body.kind, body.key, body.value, body.about, by)
    except ValueError as e:
        raise HTTPException(400, str(e))
    start_build()
    return {"when": when_}


@app.get("/api/estate/load/{source}/{stamp}")
def estate_load(source: str, stamp: str) -> dict:
    if source not in adapters.SOURCES:
        raise HTTPException(404, f"no source {source}")
    r = _report(source, stamp)
    if r is None:
        raise HTTPException(404, f"no load {stamp} for {source}")
    return r


@app.get("/api/estate/adapter/{source}/{name}")
def estate_adapter(source: str, name: str) -> dict:
    """An adapter version: its text, what it changed and why, and the load it made (what it does to the estate)."""
    if source not in adapters.SOURCES or name not in adapters.adapter_versions(source):
        raise HTTPException(404, f"no adapter {name} for {source}")
    text = lake.get(f"adapters/{source}/{name}") or ""
    try:
        a = yaml.safe_load(text) or {}
    except yaml.YAMLError:
        a = {}
    made = next((st for st in reversed(adapters.loads(source))
                 if (_report(source, st) or {}).get("adapter") == name), None)
    return {"source": source, "label": adapters.LABELS[source], "adapter": name, "text": text,
            "changes": a.get("changes") or [], "learnt": a.get("learnt") or [],
            "state": adapters.decisions(source).get(name, "proposed"),
            "load": made, "report": _report(source, made) if made else None}


class Decision(BaseModel):
    decision: str


@app.post("/api/estate/adapter/{source}/{name}/decide", dependencies=[Depends(require_passcode)])
def estate_decide(source: str, name: str, body: Decision, by: str = Depends(signed_in)) -> dict:
    if source not in adapters.SOURCES:
        raise HTTPException(404, f"no source {source}")
    try:
        return {"when": adapters.decide(source, name, body.decision, by)}
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/api/estate/trust")
def estate_trust() -> dict:
    """Which source is trusted for each kind of fact, then the fallbacks; and the sources to choose from."""
    return {"table": estate_build.trust(), "sources": adapters.LABELS}


class Trust(BaseModel):
    table: list[dict]


@app.post("/api/estate/trust", dependencies=[Depends(require_passcode)])
def estate_trust_save(body: Trust) -> dict:
    """Save a new trust table (kept as its own file, named by time) and rebuild the estate with it; no model calls
    unless the sources changed."""
    try:
        when_ = estate_build.save_trust(body.table)
    except ValueError as e:
        raise HTTPException(400, str(e))
    start_build()
    return {"when": when_}
