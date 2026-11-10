"""Replay: walk an incident's decision points in time order and store each agent decision."""
from __future__ import annotations

import json
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Callable

from .. import config, llm
from ..agents import get_adapter
from ..agents.base import DecisionRequest, DecisionResult, no_decision
from ..db import get_index
from ..store import get_store
from .cards import card_view, cards_for


def run_id(agent: str, incident_id: str, condition: str) -> str:
    return f"{agent}|{incident_id}|{condition}"


def decision_points(incident_id: str) -> list[dict]:
    return get_index().all("SELECT * FROM decision_points WHERE incident_id=? ORDER BY seq", (incident_id,))


def _earlier(dps: list[dict], dp: dict) -> list[dict]:
    return [{"type": d["type"], "action": d["team_action"], "target": d["team_target"], "at": d["decided_at"]}
            for d in dps if d["seq"] < dp["seq"]]


def cache_key(agent: str, adapter, incident_id: str, dp: dict, condition: str,
              cards: list[dict], limits: list[dict]) -> str:
    return llm.stable_hash({
        "adapter": adapter.name,
        "instructions": adapter.instructions_fingerprint(agent),
        "agent": agent,
        "records": get_store().contents_hash_input(incident_id),
        "dp": {"id": dp["id"], "type": dp["type"], "cutoff": dp["cutoff"]},
        "condition": condition,
        "cards": [card_view(c) for c in sorted(cards, key=lambda c: c["id"])],
        "limits": [card_view(c) for c in sorted(limits, key=lambda c: c["id"])],
    })


def decide_one(agent: str, incident_id: str, dp: dict, condition: str, live: bool = False,
               cards: list[dict] | None = None, limits: list[dict] | None = None) -> tuple[DecisionResult, str, str]:
    """One decision point. Returns (result, cache key, computed_at). Live runs skip the cache."""
    if cards is None or limits is None:
        cards, limits = cards_for(condition)
    dps = decision_points(incident_id)
    adapter = get_adapter(agent)
    key = cache_key(agent, adapter, incident_id, dp, condition, cards, limits)
    if not live:
        hit = llm.cache_get("decision", key)
        if hit:
            llm.note_cache_hit()
            return DecisionResult.from_json(hit["result"]), key, hit["computed_at"]
    req = DecisionRequest(incident_id=incident_id, dp={"id": dp["id"], "type": dp["type"], "cutoff": dp["cutoff"]},
                          condition=condition, cards=[card_view(c) for c in cards],
                          limits=[card_view(c) for c in limits], earlier=_earlier(dps, dp))
    try:
        result = adapter.decide(agent, req)
    except llm.CapReached:
        raise
    except Exception as e:  # an agent that crashes is recorded, not hidden
        result = DecisionResult(adapter=adapter.name, final=no_decision(dp["type"], f"agent error: {type(e).__name__}: {e}"))
    computed_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if not live and result.final and not result.final["rationale"].startswith("agent error"):
        llm.cache_put("decision", key, {"result": result.to_json(), "computed_at": computed_at})
    return result, key, computed_at


def store_decision(agent: str, incident_id: str, dp: dict, condition: str, result: DecisionResult,
                   key: str, computed_at: str) -> None:
    rid = run_id(agent, incident_id, condition)
    idx = get_index()
    with idx.tx() as c:
        c.execute("DELETE FROM agent_decisions WHERE run_id=? AND dp_id=?", (rid, dp["id"]))
        c.execute("DELETE FROM verdicts WHERE run_id=? AND dp_id=?", (rid, dp["id"]))
        c.execute("DELETE FROM limit_blocks WHERE run_id=? AND dp_id=?", (rid, dp["id"]))
        attempts = result.attempts or []
        final = result.final
        rows = list(attempts)
        if final and (not rows or final.get("action") == "no_decision"):
            rows.append(final)
        for i, d in enumerate(rows, start=1):
            is_final = 1 if i == len(rows) else 0
            c.execute("INSERT INTO agent_decisions (run_id, dp_id, agent, condition, attempt, final, action, target, "
                      "rationale, evidence, confidence, rules_applied, tool_calls, cache_key, computed_at, adapter) "
                      "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      (rid, dp["id"], agent, condition, i, is_final, d["action"], d["target"], d["rationale"],
                       json.dumps(d.get("evidence", [])), d.get("confidence", 0), json.dumps(d.get("rules_applied", [])),
                       json.dumps(result.tool_calls) if is_final else None, key, computed_at, result.adapter))
        for b in result.blocks:
            c.execute("INSERT INTO limit_blocks (run_id, dp_id, agent, condition, card_id, action, target, attempt, "
                      "created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                      (rid, dp["id"], agent, condition, b["card_id"], b["action"], b["target"], b["attempt"], computed_at))


def ensure_run(agent: str, incident_id: str, condition: str) -> str:
    rid = run_id(agent, incident_id, condition)
    adapter = get_adapter(agent)
    get_index().execute("INSERT OR REPLACE INTO runs (id, agent, adapter, incident_id, condition, cards_key, created_at, "
                        "status) VALUES (?,?,?,?,?,?,?,?)",
                        (rid, agent, adapter.name, incident_id, condition, "", datetime.now(timezone.utc).isoformat(
                            timespec="seconds"), "complete"))
    return rid


def replay_many(agents: list[str], incident_ids: list[str], condition: str,
                progress: Callable[[int, int], None] | None = None) -> list[str]:
    """Replay every (agent, incident) in one condition, decision points in parallel."""
    tasks = []
    cards, limits = cards_for(condition)
    for agent in agents:
        for inc in incident_ids:
            ensure_run(agent, inc, condition)
            for dp in decision_points(inc):
                tasks.append((agent, inc, dp))
    done = [0]
    lock = threading.Lock()

    def work(t):
        agent, inc, dp = t
        result, key, at = decide_one(agent, inc, dp, condition, cards=cards, limits=limits)
        store_decision(agent, inc, dp, condition, result, key, at)
        with lock:
            done[0] += 1
            if progress:
                progress(done[0], len(tasks))

    with ThreadPoolExecutor(max_workers=config.concurrency()) as pool:
        for f in [pool.submit(work, t) for t in tasks]:
            f.result()
    return [run_id(a, i, condition) for a in agents for i in incident_ids]
