"""Score the extractor's rule set against the answer key: the planted items in seed/incidents.yaml.

The answer key is never shown to the extractor. A model matches extracted rules to key items and
judges the details; the counts are computed in code.
"""
from __future__ import annotations

import json

from .. import config, llm, seed

SYSTEM = """You score a rule set that an extraction agent built from incident records, against an answer key of the
rules the team really follows. You get the proposed rules and the observations (things seen once and
held back from being rules). For each key item, say which extracted rules express it (by id; several
may share it, or none) and, if no rule does, which observation records it (by id, or empty), and judge
the best match:
- applies: does its "when it applies" match the key's scope? true or false, with a short comment.
- why: "correct" if it gives the key's reason in substance; "missing" if the key has a reason and the
  rule has none; "wrong" if the rule gives a reason the key does not support; "not_expected" if the key
  has no reason and the rule correctly gives none.
Then classify every extracted rule that matches no key item: "genuine_practice" (a real practice the
records show, just not on the key), "runbook_restatement" (only repeats the written runbook or policy),
or "unsupported" (not backed by the records as quoted). Be strict and brief."""

SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["key_items", "extra_rules"],
    "properties": {
        "key_items": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["key_id", "matched_rules", "matched_observation", "best_match", "applies_correct",
                         "applies_comment", "why", "comment"],
            "properties": {"key_id": {"type": "integer"},
                           "matched_rules": {"type": "array", "items": {"type": "string"}},
                           "matched_observation": {"type": "string"},
                           "best_match": {"anyOf": [{"type": "string"}, {"type": "null"}]},
                           "applies_correct": {"type": "boolean"}, "applies_comment": {"type": "string"},
                           "why": {"type": "string", "enum": ["correct", "missing", "wrong", "not_expected"]},
                           "comment": {"type": "string"}}}},
        "extra_rules": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["rule_id", "verdict", "comment"],
            "properties": {"rule_id": {"type": "string"},
                           "verdict": {"type": "string", "enum": ["genuine_practice", "runbook_restatement", "unsupported"]},
                           "comment": {"type": "string"}}}},
    },
}


def answer_key() -> list[dict]:
    data = seed.load()
    items = []
    for pid, item in seed.planted_items().items():
        incs = sorted({i["id"] for i in data["incidents"] if i["split"] == "working"
                       for dp in i["decision_points"] if dp.get("planted_item") == pid})
        items.append({"key_id": pid, "rule": item["knowledge"], "kind": item["suggested"],
                      "evidence_in": incs, "what_was_said": data["key_messages"][pid]})
    return items


def score(state: dict) -> dict:
    key = answer_key()
    rules = [{k: r[k] for k in ("id", "rule", "when_applies", "when_not", "why", "kind", "incidents")}
             for r in state["rules"]]
    obs = [{"id": o["id"], "text": o["text"], "incidents": o["incidents"]}
           for o in state["observations"] if not o.get("promoted_to")]
    user = json.dumps({"answer_key": key, "extracted_rules": rules, "observations": obs}, indent=1)
    ck = llm.stable_hash({"v": 2, "model": config.model(), "system": SYSTEM, "user": user})
    out = llm.cache_get("extract_score", ck)
    if out is None:
        out = llm.json_call(SYSTEM, user, SCHEMA, max_tokens=8000)
        llm.cache_put("extract_score", ck, out)
    found = [k for k in out["key_items"] if k["matched_rules"]]
    as_obs = [k for k in out["key_items"] if not k["matched_rules"] and k["matched_observation"]]
    extras = out["extra_rules"]
    return {
        "key": key, "result": out,
        "found": len(found), "key_total": len(key), "as_observation": len(as_obs),
        "applies_correct": sum(1 for k in found if k["applies_correct"]),
        "why_ok": sum(1 for k in found if k["why"] in ("correct", "not_expected")),
        "extra": {v: sum(1 for e in extras if e["verdict"] == v)
                  for v in ("genuine_practice", "runbook_restatement", "unsupported")},
    }
