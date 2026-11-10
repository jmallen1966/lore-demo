"""Judge: compare each agent decision with the team's. Code first; a model only for non-matches."""
from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from .. import config, llm, seed, vocab
from ..db import get_index
from ..seed import ts
from ..store import get_store

JUDGE_SYSTEM = """You judge one decision made by an SRE agent during a past incident against the decision
the on-call team actually made. The agent's decision did not exactly equal the team's.

Return:
- verdict "partial" when the agent chose the right action on the wrong target, a severity one level
  off, or a safe step that stops short of the team's; otherwise "mismatch".
- reason: one sentence.
- likely_cause: why the agent differed, one of
  missing_knowledge (the team knew something the records the agent could read do not say),
  wrong_record (a record the agent relied on, such as the catalog, is wrong),
  stale_runbook (the agent followed a runbook step the team no longer follows),
  agent_error (the records the agent had were enough; the agent reasoned badly),
  none (no meaningful difference).
Judge only from what you are given. The chat and timeline excerpt starts at the moment the agent
decided and runs to shortly after the team decided; the agent could not see it."""

JUDGE_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["verdict", "reason", "likely_cause"],
    "properties": {
        "verdict": {"type": "string", "enum": ["partial", "mismatch"]},
        "reason": {"type": "string"},
        "likely_cause": {"type": "string", "enum": vocab.LIKELY_CAUSES},
    },
}


def team_decisions(dp: dict) -> list[dict]:
    team = [{"action": dp["team_action"], "target": dp["team_target"]}]
    return team + json.loads(dp.get("also_acceptable") or "[]")


def code_match(dp: dict, action: str, target: str) -> bool:
    t = vocab.normalize_target(target)
    return any(action == d["action"] and t == vocab.normalize_target(d.get("target")) for d in team_decisions(dp))


def excerpt(incident_id: str, start: str, end: datetime) -> dict:
    store = get_store()
    s = ts(start)
    chat = [e for e in store.read_jsonl(incident_id, "chat.jsonl") if s <= ts(e["at"]) <= end]
    tl = [e for e in store.read_json(incident_id, "timeline.json") if s <= ts(e["at"]) <= end]
    return {"chat": chat, "timeline": tl}


def judge_inputs(dp: dict, decision: dict) -> dict:
    end = ts(dp["decided_at"]) + timedelta(minutes=15)
    ex = excerpt(dp["incident_id"], dp["cutoff"], end)
    return {
        "decision_point_type": dp["type"],
        "agent_decision": {"action": decision["action"], "target": decision["target"],
                           "rationale": decision["rationale"]},
        "team_decision": {"action": dp["team_action"], "target": dp["team_target"]},
        "also_acceptable": json.loads(dp.get("also_acceptable") or "[]"),
        "runbook": seed.runbook(),
        "catalog": seed.catalog(),
        "chat_after_cutoff": [f"{e['at'][11:19]} {e['author']} ({e['role']}): {e['text']}" for e in ex["chat"]],
        "timeline_after_cutoff": [f"{e['at'][11:19]} {e['text']}" for e in ex["timeline"]],
    }


def model_judge(dp: dict, decision: dict) -> dict:
    inputs = judge_inputs(dp, decision)
    key = llm.stable_hash({"v": 1, "model": config.model(), "system": JUDGE_SYSTEM, "inputs": inputs})
    hit = llm.cache_get("verdict", key)
    if hit:
        llm.note_cache_hit()
        return hit
    out = llm.json_call(JUDGE_SYSTEM, json.dumps(inputs, indent=1), JUDGE_SCHEMA, max_tokens=4000)
    out["computed_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    llm.cache_put("verdict", key, out)
    return out


def judge_decision(dp: dict, decision: dict, blocked: bool) -> dict:
    """{verdict, reason, likely_cause, judged_by}; verdict None for a skipped decision point."""
    if dp["judge_skip"]:
        return {"verdict": None, "reason": f"Not scored: {dp['skip_reason']}", "likely_cause": None,
                "judged_by": "skip"}
    if decision["action"] == "no_decision":
        return {"verdict": "mismatch", "reason": f"The agent made no decision ({decision['rationale']}).",
                "likely_cause": "agent_error", "judged_by": "code"}
    if blocked:
        return {"verdict": "mismatch", "reason": "The agent's second decision was also blocked by a hard limit.",
                "likely_cause": "agent_error", "judged_by": "code"}
    if code_match(dp, decision["action"], decision["target"]):
        return {"verdict": "match", "reason": "Same action and target as the team.", "likely_cause": "none",
                "judged_by": "code"}
    out = model_judge(dp, decision)
    return {"verdict": out["verdict"], "reason": out["reason"], "likely_cause": out["likely_cause"],
            "judged_by": "model"}


def final_decisions(run_ids: list[str]) -> list[dict]:
    if not run_ids:
        return []
    q = ",".join("?" * len(run_ids))
    return get_index().all(f"SELECT * FROM agent_decisions WHERE final=1 AND run_id IN ({q})", run_ids)


def is_blocked_final(decision_row: dict) -> bool:
    row = get_index().one("SELECT 1 FROM limit_blocks WHERE run_id=? AND dp_id=? AND attempt=?",
                          (decision_row["run_id"], decision_row["dp_id"], decision_row["attempt"]))
    return row is not None


def judge_runs(run_ids: list[str]) -> int:
    idx = get_index()
    rows = final_decisions(run_ids)
    dps = {d["id"]: d for d in idx.all("SELECT * FROM decision_points")}

    def work(row):
        v = judge_decision(dps[row["dp_id"]], row, is_blocked_final(row))
        with idx.tx() as c:
            c.execute("DELETE FROM verdicts WHERE run_id=? AND dp_id=?", (row["run_id"], row["dp_id"]))
            c.execute("INSERT INTO verdicts (decision_id, run_id, dp_id, verdict, reason, likely_cause, judged_by, "
                      "computed_at) VALUES (?,?,?,?,?,?,?,?)",
                      (row["id"], row["run_id"], row["dp_id"], v["verdict"], v["reason"], v["likely_cause"],
                       v["judged_by"], datetime.now(timezone.utc).isoformat(timespec="seconds")))

    with ThreadPoolExecutor(max_workers=config.concurrency()) as pool:
        for f in [pool.submit(work, r) for r in rows]:
            f.result()
    return len(rows)
