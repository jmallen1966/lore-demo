"""Find patterns: turn baseline non-matches on the working set into pattern cards and single observations."""
from __future__ import annotations

import hashlib
import json
import re
from datetime import timedelta

from .. import config, llm, vocab
from ..db import get_index
from ..seed import ts
from ..store import get_store
from .cards import now


class HeldBackLeak(RuntimeError):
    """A held-back incident reached pattern finding. The step fails rather than learn from it."""


PATTERN_SYSTEM = """You study where SRE agents' decisions differed from what an on-call team actually did in past
incidents, and propose candidate rules: things this team does that the agents did not know.

You get one entry per incident and decision point where an agent's decision did not match the team's. Each
entry has the agents' decisions, the team's decision, a judge's one-sentence reason, and the incident's chat
and timeline around the decision.

Propose candidate rules. For each:
- statement: the rule in one or two plain sentences, as the team would state it.
- reason: why the team does this, ONLY if the records say why; null when the records show what the team did
  but not why. Never invent or infer a reason.
- suggested_kind: "hard_limit" for something an agent must never do (a specific action on a specific target,
  perhaps only in a time window); otherwise "guidance".
- scope: incident_type, component (the service, database or team it concerns, or null) and window (a time
  window such as "16:00-17:30 America/New_York", or null).
- evidence: quotes copied EXACTLY, character for character, from one chat message's text or one timeline
  entry's text in the cited incident (no author names, no timestamps, no paraphrase), each with its
  incident_id and decision_point type. Quote only lines that show the rule.
- draft_check: for a suggested hard limit, the action and target the limit blocks and an optional window
  {start "HH:MM", end "HH:MM", tz}; null otherwise. Actions and targets must come from the vocabulary given.

A rule may rest on one incident or several; cite every incident that supports it. Do not propose a rule
about a difference that is only the agent reasoning badly from records that already held the answer.
State only what the records support."""

PATTERN_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["candidates"],
    "properties": {"candidates": {"type": "array", "items": {
        "type": "object", "additionalProperties": False,
        "required": ["statement", "reason", "suggested_kind", "scope", "evidence", "draft_check"],
        "properties": {
            "statement": {"type": "string"},
            "reason": {"anyOf": [{"type": "string"}, {"type": "null"}]},
            "suggested_kind": {"type": "string", "enum": ["guidance", "hard_limit"]},
            "scope": {"type": "object", "additionalProperties": False,
                      "required": ["incident_type", "component", "window"],
                      "properties": {"incident_type": {"type": "string"},
                                     "component": {"anyOf": [{"type": "string"}, {"type": "null"}]},
                                     "window": {"anyOf": [{"type": "string"}, {"type": "null"}]}}},
            "evidence": {"type": "array", "items": {
                "type": "object", "additionalProperties": False,
                "required": ["incident_id", "decision_point", "source", "quote"],
                "properties": {"incident_id": {"type": "string"},
                               "decision_point": {"type": "string", "enum": vocab.DP_TYPES},
                               "source": {"type": "string", "enum": ["chat", "timeline"]},
                               "quote": {"type": "string"}}}},
            "draft_check": {"anyOf": [{"type": "null"}, {
                "type": "object", "additionalProperties": False, "required": ["action", "target", "window"],
                "properties": {"action": {"type": "string", "enum": vocab.ALL_ACTIONS},
                               "target": {"type": "string"},
                               "window": {"anyOf": [{"type": "null"}, {
                                   "type": "object", "additionalProperties": False,
                                   "required": ["start", "end", "tz"],
                                   "properties": {"start": {"type": "string"}, "end": {"type": "string"},
                                                  "tz": {"type": "string"}}}]}}}]},
        }}}},
}

HELD_BACK_RE = re.compile(r"INC-0*(1[3-8])\b")


def _held_back_ids() -> set[str]:
    return {r["id"] for r in get_index().all("SELECT id FROM incidents WHERE split='held_back'")}


def mismatch_entries() -> list[dict]:
    """One entry per (incident, decision point) with a non-match in the working-set baseline."""
    idx = get_index()
    rows = idx.all(
        "SELECT v.dp_id, v.verdict, v.reason, r.agent, r.incident_id, a.action, a.target, a.rationale, "
        "d.type, d.cutoff, d.decided_at, d.team_action, d.team_target, i.split "
        "FROM verdicts v JOIN runs r ON r.id=v.run_id JOIN agent_decisions a ON a.id=v.decision_id "
        "JOIN decision_points d ON d.id=v.dp_id JOIN incidents i ON i.id=r.incident_id "
        "WHERE r.condition='baseline' AND i.split='working' AND v.verdict IN ('partial','mismatch') "
        "ORDER BY v.dp_id, r.agent")
    store = get_store()
    entries: dict[str, dict] = {}
    for r in rows:
        e = entries.get(r["dp_id"])
        if e is None:
            start = ts(r["cutoff"]) - timedelta(minutes=15)
            end = ts(r["decided_at"]) + timedelta(minutes=15)
            chat = [c for c in store.read_jsonl(r["incident_id"], "chat.jsonl") if start <= ts(c["at"]) <= end]
            tl = [t for t in store.read_json(r["incident_id"], "timeline.json") if start <= ts(t["at"]) <= end]
            e = entries[r["dp_id"]] = {
                "incident_id": r["incident_id"], "decision_point": r["type"], "split": r["split"],
                "cutoff": r["cutoff"][11:19], "team_decided_at": r["decided_at"][11:19],
                "team_decision": {"action": r["team_action"], "target": r["team_target"]},
                "agents": [], "judge_reasons": [],
                "chat": [f"{c['at'][11:19]} {c['author']} ({c['role']}): {c['text']}" for c in chat],
                "timeline": [f"{t['at'][11:19]} {t['text']}" for t in tl],
            }
        label = {"vendor_a": "Vendor A", "vendor_b": "Vendor B"}[r["agent"]]
        e["agents"].append({"agent": label, "action": r["action"], "target": r["target"],
                            "rationale": r["rationale"], "verdict": r["verdict"]})
        e["judge_reasons"].append(f"{label}: {r['reason']}")
    return list(entries.values())


def guard_held_back(payload: object, where: str) -> None:
    text = json.dumps(payload)
    held = _held_back_ids()
    found = sorted({m.group(0) for m in HELD_BACK_RE.finditer(text)} | {h for h in held if h in text})
    if found:
        raise HeldBackLeak(f"held-back incident(s) {found} found in pattern finding {where}")


def verify_quote(incident_id: str, source: str, quote: str) -> bool:
    store = get_store()
    if not quote.strip():
        return False
    try:
        if source == "chat":
            texts = [c["text"] for c in store.read_jsonl(incident_id, "chat.jsonl")]
        else:
            texts = [t["text"] for t in store.read_json(incident_id, "timeline.json")]
    except FileNotFoundError:
        return False
    return any(quote in t for t in texts)


def _card_id(evidence_keys: list[str]) -> str:
    return "P-" + hashlib.sha256("|".join(sorted(set(evidence_keys))).encode()).hexdigest()[:4].upper()


def _scope(sc: dict) -> dict:
    return {"incident_type": sc.get("incident_type") or "database connection exhaustion",
            "component": sc.get("component"), "window": sc.get("window")}


def find_patterns(entries: list[dict] | None = None) -> dict:
    if entries is None:
        entries = mismatch_entries()
    if any(e["split"] != "working" for e in entries):
        raise HeldBackLeak("a held-back incident is in the pattern-finding input")
    model_input = [{k: v for k, v in e.items() if k != "split"} for e in entries]
    guard_held_back(model_input, "input")
    vocab_note = {"actions": vocab.ACTIONS, "names": vocab.NAMES}
    user = json.dumps({"vocabulary": vocab_note, "entries": model_input}, indent=1)
    key = llm.stable_hash({"v": 1, "model": config.model(), "system": PATTERN_SYSTEM, "user": user})
    out = llm.cache_get("patterns", key)
    if out is None:
        out = llm.json_call(PATTERN_SYSTEM, user, PATTERN_SCHEMA, max_tokens=24000, effort="high")
        llm.cache_put("patterns", key, out)
    else:
        llm.note_cache_hit()
    guard_held_back(out, "output")

    by_dp = {f"{e['incident_id']}:{e['decision_point']}": e for e in entries}
    cards, singles, dropped = [], [], 0
    covered: set[str] = set()
    for cand in out["candidates"]:
        ev = []
        for q in cand["evidence"]:
            dp_key = f"{q['incident_id']}:{q['decision_point']}"
            if q["incident_id"] not in {e["incident_id"] for e in entries}:
                dropped += 1
                continue
            if verify_quote(q["incident_id"], q["source"], q["quote"]):
                ev.append({**q, "dp_id": dp_key})
            else:
                dropped += 1
        incidents = sorted({q["incident_id"] for q in ev})
        if not ev:
            continue
        covered |= {q["dp_id"] for q in ev}
        draft = cand.get("draft_check")
        if draft:
            draft = {**draft, "target": vocab.normalize_target(draft["target"])}
        item = {"statement": cand["statement"].strip(), "reason": cand.get("reason"),
                "suggested_kind": cand["suggested_kind"], "scope": _scope(cand["scope"]),
                "evidence": ev, "draft_check": draft, "incidents": incidents}
        (cards if len(incidents) >= 2 else singles).append(item)
    for dp_key, e in by_dp.items():
        if dp_key not in covered:
            singles.append({"statement": None, "reason": None, "suggested_kind": None,
                            "scope": None, "evidence": [], "draft_check": None,
                            "incidents": [e["incident_id"]], "uncovered": dp_key})
    return {"cards": cards, "singles": singles, "dropped_quotes": dropped, "entries": entries}


def store_patterns(result: dict) -> dict:
    """Replace the loop's pattern cards and single observations. Person-added cards stay."""
    idx = get_index()
    entries = {f"{e['incident_id']}:{e['decision_point']}": e for e in result["entries"]}
    with idx.tx() as c:
        old = [r["id"] for r in c.execute("SELECT id FROM cards WHERE origin='from_record'").fetchall()]
        for cid in old:
            c.execute("DELETE FROM card_evidence WHERE card_id=?", (cid,))
        c.execute("DELETE FROM cards WHERE origin='from_record'")
        c.execute("DELETE FROM single_observations")
        for card in result["cards"]:
            cid = _card_id([q["dp_id"] + "|" + q["quote"] for q in card["evidence"]])
            original = {k: card[k] for k in ("statement", "reason", "suggested_kind", "scope", "draft_check")}
            c.execute("INSERT INTO cards (id, statement, reason, reason_source, kind, suggested_kind, scope, origin, "
                      "status, owner, confirmed_at, check_json, draft_check, original, created_at) "
                      "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      (cid, card["statement"], card["reason"], "record" if card["reason"] else None,
                       card["suggested_kind"], card["suggested_kind"], json.dumps(card["scope"]), "from_record",
                       "candidate", None, None, None, json.dumps(card["draft_check"]) if card["draft_check"] else None,
                       json.dumps(original), now()))
            for q in card["evidence"]:
                c.execute("INSERT INTO card_evidence (card_id, incident_id, dp_id, source, quote) VALUES (?,?,?,?,?)",
                          (cid, q["incident_id"], q["dp_id"], q["source"], q["quote"]))
        in_cards = {q["dp_id"] for card in result["cards"] for q in card["evidence"]}
        seen = set()
        for s in result["singles"]:
            dp_keys = sorted({q["dp_id"] for q in s["evidence"]}) or [s.get("uncovered")]
            for dp_key in dp_keys:
                if dp_key in seen or dp_key in in_cards or dp_key not in entries:
                    continue
                seen.add(dp_key)
                e = entries[dp_key]
                oid = "O-" + hashlib.sha256(dp_key.encode()).hexdigest()[:4].upper()
                c.execute("INSERT INTO single_observations (id, incident_id, dp_id, statement, reason, evidence, agents, "
                          "team, card_id) VALUES (?,?,?,?,?,?,?,?,?)",
                          (oid, e["incident_id"], dp_key, s["statement"], s["reason"],
                           json.dumps([q for q in s["evidence"] if q["dp_id"] == dp_key]),
                           json.dumps(e["agents"]), json.dumps(e["team_decision"]), None))
    return {"cards": len(result["cards"]), "singles": len(seen), "dropped_quotes": result["dropped_quotes"]}
