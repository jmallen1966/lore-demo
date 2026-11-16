"""The extractor: the first rule-building agent (DESIGN.md, "The pipeline").

It replays the working-set incidents one at a time, in date order, the way the team lived them. Each
incident is laid out from triage onwards: the runbook the team used, and the chat, timeline and
telemetry in time order, divided at the decision points, with the fix the team applied at each one.
The extractor sees each incident in full (no time cut: it learns from the outcome), together with the
rules and observations it has built so far, and returns new rules, updates to existing ones,
observations and a count of what it dismissed as noise.

Code then keeps a piece of evidence only if its quote appears word for word in the cited source, and
applies the result to the growing rule set.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from .. import config, llm, vocab
from ..seed import ts
from ..store import get_store

SOURCES = ["chat", "timeline", "telemetry", "runbook", "review"]
RUNBOOK_NAME = "Runbook: database connection exhaustion on payments services (v7)"

SYSTEM = """You are the extractor, the first stage of Lore. Lore builds a rule set that SRE agents and
on-call people use during live incidents: the team's written AND unwritten rules, each one small, with
evidence, attached to the runbook step where it matters.

You read the team's own past incidents, one at a time, in date order. For each incident you get the
runbook the team had, everything that happened (chat, timeline, telemetry) in time order, divided at
the decision points (triage, diagnose, act, escalate), and the decision the team actually took at each.
You also get the rules and observations built from earlier incidents.

Your job: find what this team actually does, especially where it differs from or goes beyond the
runbook and the service catalog. Learn from what the team did and said, including what happened
after each decision.

Sort everything you notice into three levels:
- PROPOSED RULE: team practice. It qualifies if (a) someone states it as a rule or practice ("don't X",
  "we always", "never", "leave it unless"), or (b) the same behaviour has now been seen in two or more
  incidents (an earlier observation seen again: promote it).
- OBSERVATION: noteworthy, plausibly a practice, but seen once with no rule-like statement. Keep it,
  so it can be promoted if seen again.
- NOISE: routine steps, one person's habit, false leads. Do not report these individually; just count
  them and give up to three short examples.

A rule is small and specific. Write each one with:
- rule: what to do or not do, one or two plain sentences.
- when_applies: the conditions under which it holds (services, databases, times, symptoms).
- when_not: the exceptions or boundaries, if the evidence shows any; otherwise say what is unknown.
- why: the reason ONLY if someone in the record gives one; empty if the record shows what was done but
  not why. Never invent a reason.
- kind: "guardrail" if it forbids a specific action that must never be taken (a code check could block
  it); otherwise "guidance".
- check_action, check_target, check_when: for a guardrail, the action and target to block (from the
  vocabulary) and any time condition; empty otherwise.
- attaches_to: the runbook steps (1 to 6) where it matters; or step 0 with a short description of a new
  step if the runbook has none for it; or an empty list if it applies in every incident.
- bar and bar_detail: which test it passed and the specifics ("stated by Dana at 14:21" or "seen in
  INC-002 and INC-007").
- evidence: quotes copied EXACTLY, character for character, from one entry's text (no author, no
  timestamp, no paraphrase), with the source (chat, timeline, telemetry, runbook, review) and the time
  of the entry (HH:MM:SS, empty for the runbook).

When an earlier rule or observation shows up again, do not create a duplicate: send an update with its
id, the new evidence, and any sharper wording, conditions or boundaries the new incident shows (leave a
field empty to keep it unchanged; set attaches_changed only if the steps change). If the
new incident contradicts an existing rule, send an update with change "contradict" and explain.
Never add rules about how to judge or score agents. Never mention that the data is synthetic."""

_EVIDENCE = {
    "type": "object", "additionalProperties": False, "required": ["source", "quote", "at"],
    "properties": {"source": {"type": "string", "enum": SOURCES}, "quote": {"type": "string"},
                   "at": {"type": "string"}},
}
# The reply format has no nullable fields (the API limits how many a schema may have): an empty string
# means "none" or "unchanged", step 0 means "a new step", and normalize() turns it back into the rule
# set's own form.
_ACTIONS = [""] + [a for a in vocab.ALL_ACTIONS if a != "no_decision"]
_ATTACH = {"type": "array", "items": {
    "type": "object", "additionalProperties": False, "required": ["step", "new_step"],
    "properties": {"step": {"type": "integer", "description": "Runbook step 1 to 6, or 0 for a new step"},
                   "new_step": {"type": "string", "description": "For step 0: the new step; otherwise empty"}}}}
_RULE_FIELDS = {
    "rule": {"type": "string"}, "when_applies": {"type": "string"}, "when_not": {"type": "string"},
    "why": {"type": "string", "description": "The reason given in the record, or empty if none is given"},
    "kind": {"type": "string", "enum": ["guidance", "guardrail"]},
    "check_action": {"type": "string", "enum": _ACTIONS, "description": "Guardrail only; empty otherwise"},
    "check_target": {"type": "string"}, "check_when": {"type": "string"},
    "attaches_to": _ATTACH,
    "bar": {"type": "string", "enum": ["stated_as_rule", "seen_in_two_or_more_incidents"]},
    "bar_detail": {"type": "string"},
    "evidence": {"type": "array", "items": _EVIDENCE},
}
_UPDATE_FIELDS = {
    "id": {"type": "string"},
    "change": {"type": "string", "enum": ["add_evidence", "refine", "promote_to_rule", "contradict"]},
    "note": {"type": "string"},
    **{k: {"type": "string", "description": "New value, or empty to leave unchanged"}
       for k in ("rule", "when_applies", "when_not", "why", "check_target", "check_when", "bar_detail")},
    "kind": {"type": "string", "enum": ["", "guidance", "guardrail"]},
    "check_action": {"type": "string", "enum": _ACTIONS},
    "attaches_changed": {"type": "boolean"},
    "attaches_to": _ATTACH,
    "bar": {"type": "string", "enum": ["", "stated_as_rule", "seen_in_two_or_more_incidents"]},
    "evidence": {"type": "array", "items": _EVIDENCE},
}

SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["new_rules", "updates", "observations", "noise"],
    "properties": {
        "new_rules": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                                 "required": list(_RULE_FIELDS), "properties": _RULE_FIELDS}},
        "updates": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                               "required": list(_UPDATE_FIELDS), "properties": _UPDATE_FIELDS}},
        "observations": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["text", "why_not_a_rule", "evidence"],
            "properties": {"text": {"type": "string"}, "why_not_a_rule": {"type": "string"},
                           "evidence": {"type": "array", "items": _EVIDENCE}}}},
        "noise": {"type": "object", "additionalProperties": False, "required": ["count", "examples"],
                  "properties": {"count": {"type": "integer"},
                                 "examples": {"type": "array", "items": {"type": "string"}}}},
    },
}


def _attach(items: list[dict]) -> list[dict]:
    return [{"step": a["step"], "new_step": None} if a.get("step") else {"step": None, "new_step": a.get("new_step")}
            for a in items]


def _check(item: dict) -> dict | None:
    if not item.get("check_action"):
        return None
    return {"action": item["check_action"], "target": vocab.normalize_target(item.get("check_target")),
            "when": item.get("check_when") or None}


def normalize(out: dict) -> dict:
    """The reply format back into the rule set's form: None for "none" or "unchanged"."""
    rules = []
    for r in out["new_rules"]:
        rules.append({"rule": r["rule"], "when_applies": r["when_applies"], "when_not": r["when_not"],
                      "why": r["why"] or None, "kind": r["kind"], "draft_check": _check(r),
                      "attaches_to": _attach(r["attaches_to"]), "bar": r["bar"], "bar_detail": r["bar_detail"],
                      "evidence": r["evidence"]})
    updates = []
    for u in out["updates"]:
        nu = {k: (u[k] or None) for k in ("rule", "when_applies", "when_not", "why", "bar_detail", "kind", "bar")}
        nu.update({"id": u["id"], "change": u["change"], "note": u["note"], "evidence": u["evidence"],
                   "draft_check": _check(u),
                   "attaches_to": _attach(u["attaches_to"]) if u["attaches_changed"] else None})
        updates.append(nu)
    return {"new_rules": rules, "updates": updates, "observations": out["observations"], "noise": out["noise"]}


# ------------------------------------------------------------------ the incident, laid out from triage

def incident_sources(incident_id: str) -> dict[str, Any]:
    """Everything the extractor may read about one incident, from the record store."""
    store = get_store()
    meta = store.read_json(incident_id, "meta.json")
    dec = store.read_json(incident_id, "decisions.json")
    return {
        "meta": meta,
        "alert": store.read_json(incident_id, "alert.json"),
        "timeline": store.read_json(incident_id, "timeline.json"),
        "chat": store.read_jsonl(incident_id, "chat.jsonl"),
        "telemetry": store.read_json(incident_id, "telemetry.json"),
        "runbook": store.read_text(incident_id, "runbook.md"),
        "catalog": store.read_json(incident_id, "catalog.json"),
        # The team's decisions and the incident review's notes; nothing about how the data was made.
        "decisions": [{"type": d["type"], "decided_at": d["decided_at"], "action": d["team"]["action"],
                       "target": d["team"]["target"], "review": d.get("skip_reason")}
                      for d in dec["decision_points"]],
    }


def layout(src: dict[str, Any]) -> str:
    """The incident as one chronological text, divided at the decision points."""
    meta, alert = src["meta"], src["alert"]
    entries = [(e["at"], "timeline", e["text"]) for e in src["timeline"]]
    entries += [(e["at"], "chat", f"{e['author']} ({e['role']}): {e['text']}") for e in src["chat"]]
    for name, items in src["telemetry"].items():
        entries += [(e["at"], "telemetry", f"{name} {e['kind']}: {e['text']}") for e in items]
    entries.sort(key=lambda e: ts(e[0]))
    lines = [f"INCIDENT {meta['id']}: {meta['title']}",
             f"{meta['start'][:10]}, {meta['start'][11:16]} to {meta['end'][11:16]} US Eastern. Service: {meta['service']}.",
             f"Alert at {alert['at'][11:19]}: {alert['title']}. {alert['details']}", ""]
    decisions = sorted(src["decisions"], key=lambda d: ts(d["decided_at"]))
    i = 0
    for d in decisions:
        target = f" {d['target']}" if d["target"] else ""
        lines.append(f"=== {d['type'].upper()}: everything up to the team's decision at {d['decided_at'][11:19]} ===")
        while i < len(entries) and ts(entries[i][0]) <= ts(d["decided_at"]):
            at, kind, text = entries[i]
            lines.append(f"{at[11:19]} [{kind}] {text}")
            i += 1
        lines.append(f">>> TEAM DECISION ({d['type']}, {d['decided_at'][11:19]}): {d['action']}{target}")
        if d["review"]:
            lines.append(f">>> INCIDENT REVIEW NOTE [review]: {d['review']}")
        lines.append("")
    lines.append("=== AFTER THE LAST DECISION: resolution ===")
    for at, kind, text in entries[i:]:
        lines.append(f"{at[11:19]} [{kind}] {text}")
    return "\n".join(lines)


def _state_brief(state: dict) -> str:
    if not state["rules"] and not state["observations"]:
        return "No rules or observations yet: this is the first incident."
    out = ["Rules so far:"]
    for r in state["rules"]:
        out.append(f"- {r['id']} [{r['kind']}] {r['rule']} | applies: {r['when_applies']} | not: {r['when_not']} | "
                   f"why: {r['why'] or 'none given'} | steps: {_attach_text(r['attaches_to'])} | seen in: "
                   f"{', '.join(r['incidents'])}")
    out.append("Observations so far:")
    for o in state["observations"]:
        if o.get("promoted_to"):
            continue
        out.append(f"- {o['id']} {o['text']} | seen in: {', '.join(o['incidents'])}")
    return "\n".join(out)


def _attach_text(att: list[dict]) -> str:
    if not att:
        return "every incident"
    return ", ".join(f"step {a['step']}" if a.get("step") else f"new step: {a.get('new_step')}" for a in att)


def user_message(src: dict[str, Any], state: dict) -> str:
    return "\n\n".join([
        "THE RUNBOOK THE TEAM HAD:\n" + src["runbook"],
        "THE SERVICE CATALOG AS IT STOOD:\n" + json.dumps(src["catalog"], indent=1),
        "ACTION VOCABULARY (for draft checks): " + ", ".join(a for a in vocab.ALL_ACTIONS if a != "no_decision")
        + ". Names: " + ", ".join(vocab.NAMES) + ".",
        "WHAT YOU HAVE BUILT SO FAR:\n" + _state_brief(state),
        layout(src),
    ])


# ------------------------------------------------------------------ evidence must be verbatim

def verify(src: dict[str, Any], ev: dict) -> bool:
    quote = (ev.get("quote") or "").strip()
    if len(quote) < 4:
        return False
    s = ev.get("source")
    if s == "chat":
        texts = [e["text"] for e in src["chat"]]
    elif s == "timeline":
        texts = [e["text"] for e in src["timeline"]]
    elif s == "telemetry":
        texts = [e["text"] for items in src["telemetry"].values() for e in items]
    elif s == "runbook":
        texts = [src["runbook"]]
    elif s == "review":
        texts = [d["review"] for d in src["decisions"] if d["review"]]
    else:
        return False
    return any(quote in t for t in texts)


# ------------------------------------------------------------------ the growing rule set

def new_state() -> dict:
    return {"rules": [], "observations": [], "incidents": [], "log": [], "dropped_evidence": 0,
            "noise": {"count": 0, "examples": []}}


def _next_id(state: dict, prefix: str) -> str:
    items = state["rules"] if prefix == "R" else state["observations"]
    nums = [int(x["id"][2:]) for x in items] or [0]
    return f"{prefix}-{max(nums) + 1:02d}"


def _keep(src, inc_id, evidence, counter) -> list[dict]:
    kept = []
    for ev in evidence:
        if verify(src, ev):
            kept.append({"incident": inc_id, "source": ev["source"], "quote": ev["quote"].strip(), "at": ev["at"]})
        else:
            counter[0] += 1
    return kept


def _incidents(evidence: list[dict]) -> list[str]:
    return sorted({e["incident"] for e in evidence})


def apply(state: dict, inc_id: str, src: dict[str, Any], out: dict) -> dict:
    """Apply one incident's extraction to the rule set. Returns a summary of what changed."""
    dropped = [0]
    summary = {"incident": inc_id, "new_rules": [], "updated": [], "promoted": [], "contradicted": [],
               "observations": [], "rejected": [], "noise": out["noise"]["count"]}
    for nr in out["new_rules"]:
        ev = _keep(src, inc_id, nr["evidence"], dropped)
        if not ev:
            summary["rejected"].append({"rule": nr["rule"], "reason": "no evidence quoted word for word"})
            continue
        rid = _next_id(state, "R")
        state["rules"].append({
            "id": rid, "status": "proposed", "rule": nr["rule"], "when_applies": nr["when_applies"],
            "when_not": nr["when_not"], "why": nr["why"], "kind": nr["kind"], "draft_check": nr["draft_check"],
            "attaches_to": nr["attaches_to"], "bar": nr["bar"], "bar_detail": nr["bar_detail"], "evidence": ev,
            "incidents": _incidents(ev), "history": [{"incident": inc_id, "change": "created", "note": nr["bar_detail"]}],
        })
        summary["new_rules"].append(rid)
    by_id = {x["id"]: x for x in state["rules"] + state["observations"]}
    for up in out["updates"]:
        target = by_id.get(up["id"])
        if target is None:
            summary["rejected"].append({"rule": up["id"], "reason": "update to an id that does not exist"})
            continue
        ev = _keep(src, inc_id, up["evidence"], dropped)
        if up["id"].startswith("O-") and up["change"] == "promote_to_rule":
            rid = _next_id(state, "R")
            evidence = target["evidence"] + ev
            state["rules"].append({
                "id": rid, "status": "proposed", "rule": up["rule"] or target["text"],
                "when_applies": up["when_applies"] or "", "when_not": up["when_not"] or "", "why": up["why"],
                "kind": up["kind"] or "guidance", "draft_check": up["draft_check"], "attaches_to": up["attaches_to"] or [],
                "bar": up["bar"] or "seen_in_two_or_more_incidents", "bar_detail": up["bar_detail"] or up["note"],
                "evidence": evidence, "incidents": _incidents(evidence),
                "history": [{"incident": i, "change": "observed", "note": target["text"]} for i in target["incidents"]]
                + [{"incident": inc_id, "change": "promoted", "note": up["note"]}],
            })
            target["promoted_to"] = rid
            by_id[rid] = state["rules"][-1]
            summary["promoted"].append(f"{up['id']} -> {rid}")
            continue
        if up["id"].startswith("O-"):
            target["evidence"] += ev
            target["incidents"] = _incidents(target["evidence"])
            summary["observations"].append(up["id"])
            continue
        for field in ("rule", "when_applies", "when_not", "why", "kind", "draft_check", "attaches_to", "bar",
                      "bar_detail"):
            if up.get(field) is not None:
                target[field] = up[field]
        target["evidence"] += ev
        target["incidents"] = _incidents(target["evidence"])
        target["history"].append({"incident": inc_id, "change": up["change"], "note": up["note"]})
        (summary["contradicted"] if up["change"] == "contradict" else summary["updated"]).append(up["id"])
    for ob in out["observations"]:
        ev = _keep(src, inc_id, ob["evidence"], dropped)
        if not ev:
            summary["rejected"].append({"rule": ob["text"], "reason": "no evidence quoted word for word"})
            continue
        oid = _next_id(state, "O")
        state["observations"].append({"id": oid, "text": ob["text"], "why_not_a_rule": ob["why_not_a_rule"],
                                      "evidence": ev, "incidents": _incidents(ev)})
        summary["observations"].append(oid)
    state["dropped_evidence"] += dropped[0]
    summary["dropped_evidence"] = dropped[0]
    state["noise"]["count"] += out["noise"]["count"]
    state["noise"]["examples"] += [f"{inc_id}: {x}" for x in out["noise"]["examples"][:3]]
    state["incidents"].append(inc_id)
    state["log"].append(summary)
    return summary


# ------------------------------------------------------------------ the run

def out_dir() -> Path:
    return config.STATE_DIR / "extraction"


def working_incidents() -> list[str]:
    store = get_store()
    metas = [store.read_json(i, "meta.json") for i in store.list_incidents()]
    return [m["id"] for m in sorted(metas, key=lambda m: m["start"]) if m["split"] == "working"]


def extract_one(src: dict[str, Any], state: dict) -> dict:
    user = user_message(src, state)
    model = config.extractor_model()
    key = llm.stable_hash({"v": 2, "model": model, "effort": config.extractor_effort(), "system": SYSTEM,
                           "user": user})
    hit = llm.cache_get("extract", key)
    if hit:
        llm.note_cache_hit()
        return hit
    out = normalize(llm.json_call(SYSTEM, user, SCHEMA, max_tokens=32000, effort=config.extractor_effort(),
                                  model=model, stream=True))
    llm.cache_put("extract", key, out)
    return out


def run(progress: Callable[[str], None] = print, incident_ids: list[str] | None = None) -> dict:
    """Replay the working-set incidents in date order and build the proposed rule set."""
    ids = incident_ids or working_incidents()
    state = new_state()
    d = out_dir()
    d.mkdir(parents=True, exist_ok=True)
    for n, inc in enumerate(ids, start=1):
        src = incident_sources(inc)
        if src["meta"]["split"] != "working":
            raise RuntimeError(f"{inc} is held back; the extractor reads only the working set")
        calls = llm.cap_status()["calls"]
        out = extract_one(src, state)
        (d / f"{inc}.json").write_text(json.dumps(out, indent=1))
        s = apply(state, inc, src, out)
        made = llm.cap_status()["calls"] - calls
        progress(f"{n:>2}/{len(ids)} {inc}: {len(s['new_rules'])} new rule(s) {s['new_rules']}, updated {s['updated']}, "
                 f"promoted {s['promoted']}, contradicted {s['contradicted']}, observations {s['observations']}, "
                 f"rejected {len(s['rejected'])}, quotes dropped {s['dropped_evidence']}, noise {s['noise']} "
                 f"({'cached' if made == 0 else f'{made} model call'})")
    state["built_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    state["model"] = config.extractor_model()
    (d / "rules.json").write_text(json.dumps(state, indent=1))
    return state


def load() -> dict | None:
    p = out_dir() / "rules.json"
    return json.loads(p.read_text()) if p.exists() else None
