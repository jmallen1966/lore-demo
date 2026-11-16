"""FastAPI app: exposes the engine and serves the built interface on the same port."""
from __future__ import annotations

import json
import threading
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .. import config, llm, vocab
from ..agents import adapter_name
from ..agents.instructions import AGENTS, LABEL
from ..db import get_index
from ..loop import cards as cards_mod
from ..loop import judge, replay
from ..seed import ts
from ..store import get_store

app = FastAPI(title="Lore demo (synthetic data)")


def is_local_host(host: str) -> bool:
    return host in ("127.0.0.1", "localhost", "::1")


def require_passcode(x_demo_passcode: str | None = Header(default=None)) -> None:
    """Endpoints that change cards or start model calls need the passcode when exposed."""
    host = config.env("HOST", "127.0.0.1")
    if is_local_host(host):
        return
    if x_demo_passcode != config.env("DEMO_PASSCODE"):
        raise HTTPException(401, "Passcode required.")


@app.exception_handler(llm.CapReached)
def _cap(request: Request, exc: llm.CapReached):
    return JSONResponse({"error": "cap_reached", "detail": str(exc) + " No further model calls will be made."},
                        status_code=429)


# ------------------------------------------------------------------ status

@app.get("/api/status")
def status() -> dict:
    return {
        "synthetic": True,
        "model": config.model(),
        "store": get_store().name,
        "usage": llm.cap_status(),
        "agents": [{"id": a, "label": LABEL[a], "adapter": adapter_name(a),
                    "adapter_label": "Claude Managed Agents" if adapter_name(a) == "managed" else "Loop adapter"}
                   for a in AGENTS],
        "passcode_required": not is_local_host(config.env("HOST", "127.0.0.1")),
        "evaluation": EVAL_JOB.snapshot(),
    }


# ------------------------------------------------------------------ incidents and replay

def _rates_by(rows: list[dict]) -> dict:
    out: dict = {}
    for r in rows:
        if r["verdict"] is None:
            continue
        a = out.setdefault(r["agent"], {"points": 0.0, "n": 0})
        a["points"] += {"match": 1, "partial": 0.5}.get(r["verdict"], 0)
        a["n"] += 1
    return {k: {**v, "rate": v["points"] / v["n"] if v["n"] else None} for k, v in out.items()}


@app.get("/api/incidents")
def incidents() -> list[dict]:
    idx = get_index()
    incs = idx.all("SELECT id, title, start, end, service, split FROM incidents ORDER BY id")
    rows = idx.all("SELECT r.incident_id, r.agent, v.verdict FROM verdicts v JOIN runs r ON r.id=v.run_id "
                   "WHERE r.condition='baseline' AND r.status='complete'")
    n_dps = {r["incident_id"]: r["n"] for r in
             idx.all("SELECT incident_id, COUNT(*) n FROM decision_points GROUP BY incident_id")}
    for inc in incs:
        inc["decision_points"] = n_dps.get(inc["id"], 0)
        inc["baseline"] = _rates_by([r for r in rows if r["incident_id"] == inc["id"]])
    return incs


def _card_brief(card_id: str | None) -> dict | None:
    if not card_id:
        return None
    c = cards_mod.get_card(card_id)
    return {"id": c["id"], "statement": c["statement"], "kind": c["kind"]} if c else {"id": card_id}


@app.get("/api/replay/{incident_id}")
def replay_view(incident_id: str, agent: str = "vendor_a", condition: str = "baseline") -> dict:
    idx = get_index()
    inc = idx.one("SELECT id, title, start, end, service, split FROM incidents WHERE id=?", (incident_id,))
    if not inc:
        raise HTTPException(404, "no such incident")
    rid = replay.run_id(agent, incident_id, condition)
    run = idx.one("SELECT * FROM runs WHERE id=?", (rid,))
    dps = replay.decision_points(incident_id)
    decisions = idx.all("SELECT * FROM agent_decisions WHERE run_id=? ORDER BY dp_id, attempt", (rid,))
    verdicts = {v["dp_id"]: v for v in idx.all("SELECT * FROM verdicts WHERE run_id=?", (rid,))}
    blocks = idx.all("SELECT * FROM limit_blocks WHERE run_id=? ORDER BY attempt", (rid,))
    timeline = get_store().read_json(incident_id, "timeline.json")
    out = []
    for dp in dps:
        attempts = [_decision_json(d) for d in decisions if d["dp_id"] == dp["id"]]
        dblocks = [{**b, "card": _card_brief(b["card_id"])} for b in blocks if b["dp_id"] == dp["id"]]
        out.append({
            "id": dp["id"], "type": dp["type"], "cutoff": dp["cutoff"], "decided_at": dp["decided_at"],
            "team": {"action": dp["team_action"], "target": dp["team_target"]},
            "also_acceptable": json.loads(dp["also_acceptable"] or "[]"),
            "judge_skip": bool(dp["judge_skip"]), "skip_reason": dp["skip_reason"],
            "attempts": attempts,
            "final": next((a for a in attempts if a["final"]), None),
            "blocks": dblocks,
            "verdict": verdicts.get(dp["id"]),
        })
    return {"incident": inc, "agent": agent, "condition": condition, "run": run,
            "adapter": (run or {}).get("adapter") or adapter_name(agent),
            "decision_points": out, "timeline": timeline}


def _decision_json(d: dict) -> dict:
    return {"attempt": d["attempt"], "final": bool(d["final"]), "action": d["action"], "target": d["target"],
            "rationale": d["rationale"], "evidence": json.loads(d["evidence"] or "[]"),
            "confidence": d["confidence"], "rules_applied": json.loads(d["rules_applied"] or "[]"),
            "computed_at": d["computed_at"], "adapter": d["adapter"],
            "tool_calls": json.loads(d["tool_calls"]) if d.get("tool_calls") else None}


@app.get("/api/evidence/{incident_id}/{dp_type}")
def evidence(incident_id: str, dp_type: str) -> dict:
    """Raw records for one decision point, each entry flagged hidden if after the cutoff."""
    dp = get_index().one("SELECT * FROM decision_points WHERE incident_id=? AND type=?", (incident_id, dp_type))
    if not dp:
        raise HTTPException(404, "no such decision point")
    store, cutoff = get_store(), ts(dp["cutoff"])

    def mark(e: dict) -> dict:
        return {**e, "hidden": ts(e["at"]) > cutoff}

    alert = store.read_json(incident_id, "alert.json")
    tel = store.read_json(incident_id, "telemetry.json")
    return {
        "cutoff": dp["cutoff"],
        "alert": mark(alert),
        "timeline": [mark(e) for e in store.read_json(incident_id, "timeline.json")],
        "chat": [mark(e) for e in store.read_jsonl(incident_id, "chat.jsonl")],
        "telemetry": {k: [mark(e) for e in v] for k, v in sorted(tel.items())},
    }


class LiveRequest(BaseModel):
    agent: str
    condition: str = "baseline"


@app.post("/api/replay/{incident_id}/{dp_type}/live", dependencies=[Depends(require_passcode)])
def run_live(incident_id: str, dp_type: str, body: LiveRequest) -> dict:
    """Replay one decision point without the cache. Does not overwrite the stored result."""
    if body.agent not in AGENTS or body.condition not in vocab.CONDITIONS:
        raise HTTPException(400, "bad agent or condition")
    dp = get_index().one("SELECT * FROM decision_points WHERE incident_id=? AND type=?", (incident_id, dp_type))
    if not dp:
        raise HTTPException(404, "no such decision point")
    result, key, computed_at = replay.decide_one(body.agent, incident_id, dp, body.condition, live=True)
    final = result.final
    blocked_final = bool(final.get("blocked")) if final else False
    verdict = judge.judge_decision(dp, final, blocked_final)
    return {"live": True, "computed_at": computed_at, "adapter": result.adapter,
            "attempts": result.attempts, "final": final, "tool_calls": result.tool_calls,
            "blocks": [{**b, "card": _card_brief(b["card_id"])} for b in result.blocks],
            "verdict": verdict, "usage": llm.cap_status()}


# ------------------------------------------------------------------ evaluation job (filled in by milestone 5)

class EvalJob:
    def __init__(self):
        self.lock = threading.Lock()
        self.state: dict[str, Any] = {"running": False, "done": 0, "total": 0, "error": None, "finished_at": None}

    def snapshot(self) -> dict:
        with self.lock:
            return dict(self.state)

    def update(self, **kw) -> None:
        with self.lock:
            self.state.update(kw)


EVAL_JOB = EvalJob()

from . import routes_cards  # noqa: E402,F401  (cards, evaluate, limits, scorecard)
from . import routes_extract  # noqa: E402,F401  (the extractor, live)
from . import routes_walk  # noqa: E402,F401  (the runbook walk, live)


# ------------------------------------------------------------------ the built interface

if config.WEB_DIST.exists():
    app.mount("/assets", StaticFiles(directory=config.WEB_DIST / "assets"), name="assets")


@app.get("/{path:path}", include_in_schema=False)
def spa(path: str):
    index = config.WEB_DIST / "index.html"
    if path.startswith("api/"):
        raise HTTPException(404, "not found")
    if not index.exists():
        return JSONResponse({"error": "The interface is not built. Run make serve."}, status_code=503)
    return FileResponse(index)
