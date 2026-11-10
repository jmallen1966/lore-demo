"""Evaluate: both agents on the held-back incidents in all three conditions; card effect; autonomy."""
from __future__ import annotations

import json
from collections import defaultdict
from typing import Callable

from .. import llm, vocab
from ..agents.instructions import AGENTS
from ..db import get_index
from . import judge, replay, scoring
from .cards import card_view, cards_for, confirmed_cards

THRESHOLDS = {"shadow_below": 0.70, "sampled_above": 0.90}
DP_TYPES = ["triage", "diagnose", "act", "escalate"]


def cards_key(condition: str) -> str:
    cards, limits = cards_for(condition)
    return llm.stable_hash({"cards": [card_view(c) for c in cards], "limits": [card_view(c) for c in limits]})


def held_back_ids() -> list[str]:
    return [r["id"] for r in get_index().all("SELECT id FROM incidents WHERE split='held_back' ORDER BY id")]


def run_condition(condition: str, incident_ids: list[str], progress: Callable | None = None, stage: str = "") -> None:
    runs = replay.replay_many(AGENTS, incident_ids, condition,
                              (lambda d, t: progress(d, t, stage)) if progress else None)
    key = cards_key(condition)
    for rid in runs:
        get_index().execute("UPDATE runs SET cards_key=? WHERE id=?", (key, rid))
    judge.judge_runs(runs)


def run_evaluation(progress: Callable[[int, int, str], None] | None = None) -> dict:
    """Baseline, limits only and with cards on the held-back six, both agents."""
    ids = held_back_ids()
    for cond in vocab.CONDITIONS:
        run_condition(cond, ids, progress, f"{cond} on held-back incidents")
    scoring.compute_scores()
    return evaluation_summary()


# ------------------------------------------------------------------ results

def _verdicts(split: str, condition: str) -> dict[tuple[str, str], dict]:
    rows = get_index().all(
        "SELECT r.agent, v.dp_id, v.verdict, a.rules_applied, a.action, a.target, r.id AS run_id "
        "FROM verdicts v JOIN runs r ON r.id=v.run_id JOIN agent_decisions a ON a.id=v.decision_id "
        "JOIN incidents i ON i.id=r.incident_id WHERE r.condition=? AND i.split=? AND r.status='complete'",
        (condition, split))
    return {(r["agent"], r["dp_id"]): r for r in rows}


def card_effects() -> dict[str, dict]:
    """Per rule card and agent, on the held-back set."""
    base = _verdicts("held_back", "baseline")
    cards_v = _verdicts("held_back", "with_cards")
    blocks = get_index().all(
        "SELECT b.card_id, b.agent, b.dp_id, b.condition, b.attempt FROM limit_blocks b "
        "JOIN incidents i ON i.id = substr(b.dp_id, 1, 7) WHERE i.split='held_back'")
    out: dict[str, dict] = {}
    for card in get_index().all("SELECT id FROM cards"):
        cid = card["id"]
        per_agent = {}
        for agent in AGENTS:
            to_match, from_match = [], []
            for (a, dp_id), v in cards_v.items():
                if a != agent or v["verdict"] is None:
                    continue
                b = base.get((agent, dp_id))
                if not b or b["verdict"] is None:
                    continue
                applied = cid in json.loads(v["rules_applied"] or "[]")
                blocked_first = any(x["card_id"] == cid and x["agent"] == agent and x["dp_id"] == dp_id
                                    and x["condition"] == "with_cards" and x["attempt"] == 1 for x in blocks)
                if b["verdict"] != "match" and v["verdict"] == "match" and (applied or blocked_first):
                    to_match.append(dp_id)
                if b["verdict"] == "match" and v["verdict"] != "match" and applied:
                    from_match.append(dp_id)
            n_blocked = sum(1 for x in blocks if x["card_id"] == cid and x["agent"] == agent)
            per_agent[agent] = {"to_match": sorted(to_match), "from_match": sorted(from_match), "blocked": n_blocked,
                                "blocked_by_condition": {c: sum(1 for x in blocks if x["card_id"] == cid and
                                                                x["agent"] == agent and x["condition"] == c)
                                                         for c in ("limits_only", "with_cards")}}
        tm = sum(len(v["to_match"]) for v in per_agent.values())
        fm = sum(len(v["from_match"]) for v in per_agent.values())
        bl = sum(v["blocked"] for v in per_agent.values())
        agents_to = sum(1 for v in per_agent.values() if v["to_match"])
        evaluated = bool(cards_v)
        line = None
        if evaluated:
            parts = [f"Changed {tm} decision{'s' if tm != 1 else ''} to a match across {agents_to} agent{'s' if agents_to != 1 else ''}"]
            if fm:
                parts.append(f"changed {fm} away from a match")
            parts.append(f"blocked {bl} action{'s' if bl != 1 else ''}")
            line = "; ".join(parts) + "."
        out[cid] = {"per_agent": per_agent, "to_match": tm, "from_match": fm, "blocked": bl, "line": line,
                    "evaluated": evaluated}
    return out


def _rates(split: str) -> dict:
    rows = scoring.compute_scores()
    out: dict = defaultdict(dict)
    for r in rows:
        if r["split"] == split:
            out[f"{r['agent']}|{r['condition']}"][r["dp_type"]] = {"rate": r["rate"], "n": r["n"], "points": r["points"]}
    return out


def evaluation_summary() -> dict:
    idx = get_index()
    held = _rates("held_back")
    runs = idx.all("SELECT r.condition, r.cards_key, COUNT(*) n FROM runs r JOIN incidents i ON i.id=r.incident_id "
                   "WHERE i.split='held_back' AND r.status='complete' GROUP BY r.condition, r.cards_key")
    current = {c: cards_key(c) for c in vocab.CONDITIONS}
    stale = sorted({r["condition"] for r in runs if r["cards_key"] and r["cards_key"] != current[r["condition"]]})
    done = {r["condition"] for r in runs}
    per_dp = idx.all(
        "SELECT r.agent, r.condition, v.dp_id, v.verdict, a.action, a.target, d.team_action, d.team_target, "
        "a.rules_applied FROM verdicts v JOIN runs r ON r.id=v.run_id JOIN agent_decisions a ON a.id=v.decision_id "
        "JOIN decision_points d ON d.id=v.dp_id JOIN incidents i ON i.id=r.incident_id WHERE i.split='held_back' "
        "ORDER BY v.dp_id, r.agent, r.condition")
    for r in per_dp:
        r["rules_applied"] = json.loads(r["rules_applied"] or "[]")
    return {"rates": held, "conditions_run": sorted(done), "stale_conditions": stale,
            "confirmed_cards": [c["id"] for c in confirmed_cards()], "decisions": per_dp,
            "effects": card_effects()}


def autonomy(rate: float | None) -> str | None:
    if rate is None:
        return None
    if rate < THRESHOLDS["shadow_below"]:
        return "shadow"
    if rate <= THRESHOLDS["sampled_above"]:
        return "supervised"
    return "sampled review"


def scorecard_data() -> dict:
    held = _rates("held_back")
    working = _rates("working")
    blocks = get_index().all(
        "SELECT b.agent, b.condition, d.type FROM limit_blocks b JOIN decision_points d ON d.id=b.dp_id "
        "JOIN incidents i ON i.id=d.incident_id WHERE i.split='held_back'")
    rows = []
    for agent in AGENTS:
        for t in DP_TYPES + ["all"]:
            cells = {c: held.get(f"{agent}|{c}", {}).get(t) for c in vocab.CONDITIONS}
            wb = working.get(f"{agent}|baseline", {}).get(t)
            if cells["with_cards"]:
                basis, rate = "held-back, with rule cards", cells["with_cards"]["rate"]
            elif wb:
                basis, rate = "working-set baseline (no evaluation yet)", wb["rate"]
            else:
                basis, rate = None, None
            n_blocked = {c: sum(1 for b in blocks if b["agent"] == agent and b["condition"] == c and
                                (t == "all" or b["type"] == t)) for c in ("limits_only", "with_cards")}
            rows.append({"agent": agent, "dp_type": t, "conditions": cells, "working_baseline": wb,
                         "blocked": n_blocked, "autonomy": autonomy(rate), "autonomy_basis": basis})
    return {"rows": rows, "thresholds": THRESHOLDS,
            "note": "Autonomy thresholds are placeholders for this demo: under 70% shadow, 70% to 90% supervised, "
                    "above 90% sampled review."}
