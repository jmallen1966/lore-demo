"""The Estate tab: each source's state, what needs a person (adapter versions to approve; matches and conflicts once
the sources are joined), and what changed with each load (collection/adapters.py, engine/adapter_builder.py)."""
from __future__ import annotations

import json
import threading

import yaml
from fastapi import Depends, HTTPException
from pydantic import BaseModel

from ..collection import adapters, estate as feeds
from ..engine import adapter_builder, gateway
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


def _pull(source: str) -> None:
    """Pull the source's feed into the lake, then load it through its adapter (the AI writes a new version only when
    the load calls for it)."""
    try:
        feeds.seed(only=[adapters.FEEDS[source]])
        _pulls[source]["state"] = "loading"
        adapter_builder.load(source)
        _pulls[source]["state"] = "done"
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
        for v in versions:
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
    return {"sources": sources, "needs": needs, "changes": changes}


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
def estate_decide(source: str, name: str, body: Decision) -> dict:
    if source not in adapters.SOURCES:
        raise HTTPException(404, f"no source {source}")
    try:
        return {"when": adapters.decide(source, name, body.decision)}
    except ValueError as e:
        raise HTTPException(400, str(e))
