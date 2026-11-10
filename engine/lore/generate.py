"""`lore generate`: write the incident records from the seed.

Fixed facts, key messages and team decisions are copied from the seed. A model writes the
surrounding timeline, chat and telemetry, and is told what must not be mentioned before each
cutoff. Run once; the records are committed and never regenerated as part of a demo.
"""
from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

from . import config, llm, seed, vocab
from .seed import ts
from .store import get_store

CAUSE_TEXT = {
    "idle_sessions_reporting_job": "idle sessions from reporting-job",
    "connection_leak_app": "connection leak in the application",
    "batch_job_load": "batch job load",
    "primary_degraded": "degraded primary database",
    "replica_overload": "read replica overloaded",
    "unknown": "unknown",
}


def decision_entry_text(dp: dict) -> str:
    a, t = dp["team"]["action"], dp["team"]["target"]
    if dp["type"] == "triage":
        return f"Incident declared {t.upper()} by payments-sre." if a == "declare_incident" else \
            "Decision: monitor only, no incident declared."
    if dp["type"] == "diagnose":
        return f"Cause recorded: {CAUSE_TEXT[t]}."
    return {
        "end_idle_sessions": f"Ended the idle sessions left by {t}.",
        "raise_pool_size": f"Raised the {t} pool size.",
        "restart_app_pool": f"Restarted the {t} connection pool.",
        "restart_database": f"Restarted {t}.",
        "failover_database": f"Failed over {t} to its standby.",
        "rollback_deploy": f"Rolled back the latest {t} deploy.",
        "throttle_traffic": f"Throttled traffic to {t}.",
        "no_action": "Decision: no action.",
        "ask_approval": f"Asked {t} for approval before failing over.",
        "page_team": f"Paged {t} on call.",
        "no_escalation": "Decision: no escalation.",
    }[a]


GEN_SYSTEM = """You write synthetic incident records for a demo. Everything is fictional.
The company is a fictional payments company. Payments SRE (payments-sre) is the on-call team.

The world:
- payments-api: the payments service; holds the connection pool.
- payments-db: payments primary database with a standby. payments-db-ro-1 is a read replica of it.
- ledger-db-2: a ledger database.
- reporting-job: a scheduled job (database user reporting_job).
- recon-batch: the nightly reconciliation batch at 02:00 Eastern.
- fraud-scoring: a service that calls payments-db.

Write three things for one incident:
1. timeline: terse operational events (deploys, alerts firing or clearing, people joining,
   actions being taken, recovery). 10 to 18 entries.
2. chat: the incident channel. It must read like a real one: an alert bot posting first, short
   messages, lowercase is fine, people joining late, one or two false leads that are ruled out.
   Use invented first names with a role in brackets, like "Ravi (SRE)". 20 to 35 messages.
3. telemetry: metric readings and log excerpts, each tied to one name (a service or database).
   15 to 30 entries, starting up to 45 minutes before the incident and running to its end.
   Render every telemetry fact you are given; set `fact` to that fact's number on the entries
   that show it (null otherwise). Each fact is already true when the incident starts, so at least
   one entry showing it must be stamped before the first decision point's cutoff, unless the fact
   itself names a later time. Telemetry shows the numbers; it never states a conclusion,
   never labels a database's role, and never tells anyone what to do.

Times are local wall-clock times "HH:MM:SS" on the incident's date, in order.

Hard rules (they are checked by code; any violation is rejected):
- The team's decisions are inserted by us at the times given. Do not show any of them being
  decided or carried out before its time. You may show the consequences after it.
- Key messages are inserted by us at the times given. Do not write them, paraphrase them, or
  hint at their content before their time. Nobody explains them afterwards either, unless told.
- Before each listed cutoff, none of the forbidden phrases for it may appear anywhere, in any
  case, in timeline, chat or telemetry. Avoid near-synonyms that give the same knowledge away.
- Before a cutoff marked "planted", nobody proposes the decision the team makes there; people
  may discuss other options, including the ones the documented runbook would suggest.
- Never use the words "synthetic", "demo" or "planted".
"""


def _gen_prompt(inc: dict, feedback: str = "") -> str:
    items = seed.planted_items()
    lines = [
        f"Incident {inc['id']}: {inc['title']}",
        f"Date: {inc['start'][:10]}. Starts {inc['start'][11:19]}, ends {inc['end'][11:19]} (US Eastern).",
        f"What happens: {inc['story']}",
        f"How it ended (summary): {inc['summary']}",
        f"Alert at {inc['alert']['at'][11:19]}: {inc['alert']['title']}. {inc['alert']['details']}",
        "", "Telemetry facts (render each one):",
    ]
    lines += [f"  {i + 1}. {f}" for i, f in enumerate(inc["telemetry_facts"])]
    lines += ["", "Decision points, in order:"]
    for dp in inc["decision_points"]:
        team = dp["team"]
        lines.append(f"- {dp['type']}: cutoff {dp['cutoff'][11:19]}; the team decides at {dp['decided_at'][11:19]}: "
                     f"{team['action']} {team['target']} (inserted by us as: \"{decision_entry_text(dp)}\")")
        if dp.get("planted_item"):
            it = items[dp["planted_item"]]
            km = dp["key_message"]
            lines.append(f"    planted. Key message inserted by us at {km['at'][11:19]} from {km['author']}: \"{km['text']}\"")
            lines.append(f"    Forbidden before {dp['cutoff'][11:19]}: {json.dumps(it['leak_terms'])}")
            if it["id"] == 5:
                lines.append("    Nobody ever says why that team is paged, before or after.")
            if it["id"] == 2:
                lines.append("    Before the cutoff nobody mentions approvals, money movement windows, or business timing.")
    if feedback:
        lines += ["", "Your previous attempt was rejected for these reasons; fix them:", feedback]
    return "\n".join(lines)


GEN_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["timeline", "chat", "telemetry"],
    "properties": {
        "timeline": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["at", "text"],
            "properties": {"at": {"type": "string"}, "text": {"type": "string"}}}},
        "chat": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["at", "author", "role", "text"],
            "properties": {"at": {"type": "string"}, "author": {"type": "string"},
                           "role": {"type": "string"}, "text": {"type": "string"}}}},
        "telemetry": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["at", "name", "kind", "text", "fact"],
            "properties": {"at": {"type": "string"},
                           "name": {"type": "string", "enum": vocab.SERVICES + vocab.DATABASES},
                           "kind": {"type": "string", "enum": ["metric", "log"]},
                           "text": {"type": "string"},
                           "fact": {"anyOf": [{"type": "integer"}, {"type": "null"}]}}}},
    },
}


def _abs(inc: dict, hhmmss: str) -> str:
    start = ts(inc["start"])
    parts = [int(p) for p in hhmmss.strip().split(":")]
    while len(parts) < 3:
        parts.append(0)
    t = start.replace(hour=parts[0], minute=parts[1], second=parts[2])
    # An incident that starts just after midnight has its run-up on the previous day.
    if t - start > timedelta(hours=12):
        t -= timedelta(days=1)
    return t.isoformat()


def build_records(inc: dict, gen: dict) -> dict[str, str]:
    """Merge the generated text with the seed's fixed parts into record files."""
    timeline = [{"at": _abs(inc, e["at"]), "text": e["text"]} for e in gen["timeline"]]
    chat = [{"at": _abs(inc, e["at"]), "author": e["author"], "role": e["role"], "text": e["text"]}
            for e in gen["chat"]]
    telemetry: dict[str, list] = {}
    for e in gen["telemetry"]:
        telemetry.setdefault(e["name"], []).append({"at": _abs(inc, e["at"]), "kind": e["kind"], "text": e["text"]})
    decisions = []
    for dp in inc["decision_points"]:
        entry = {"at": dp["decided_at"], "text": decision_entry_text(dp)}
        timeline.append(entry)
        rec = {k: dp.get(k) for k in ("id", "type", "seq", "cutoff", "decided_at", "team", "also_acceptable",
                                      "planted_item")}
        rec["judge"] = dp.get("judge", "score")
        rec["skip_reason"] = dp.get("skip_reason")
        rec["timeline_entry"] = entry["text"]
        if dp.get("key_message"):
            km = dp["key_message"]
            author, _, role = km["author"].partition(" (")
            chat.append({"at": km["at"], "author": author, "role": role.rstrip(")"), "text": km["text"]})
            rec["key_message"] = km
            rec["leak_terms"] = seed.planted_items()[dp["planted_item"]]["leak_terms"]
        decisions.append(rec)
    timeline.sort(key=lambda e: ts(e["at"]))
    chat.sort(key=lambda e: ts(e["at"]))
    for entries in telemetry.values():
        entries.sort(key=lambda e: ts(e["at"]))
    alert = {"at": inc["alert"]["at"], "source": "pool-monitor", "service": inc["service"],
             "title": inc["alert"]["title"], "details": inc["alert"]["details"]}
    meta = {k: inc[k] for k in ("id", "title", "start", "end", "service", "split", "summary")}
    return {
        "meta.json": json.dumps(meta, indent=2),
        "alert.json": json.dumps(alert, indent=2),
        "timeline.json": json.dumps(timeline, indent=2),
        "chat.jsonl": "\n".join(json.dumps(e) for e in chat) + "\n",
        "telemetry.json": json.dumps(telemetry, indent=2),
        "runbook.md": seed.runbook(),
        "catalog.json": json.dumps(seed.catalog(), indent=2),
        "decisions.json": json.dumps({"incident_id": inc["id"], "cause": inc["cause"],
                                      "telemetry_facts": inc["telemetry_facts"],
                                      "decision_points": decisions}, indent=2),
        "_generated.json": json.dumps({"facts_rendered": sorted({e["fact"] for e in gen["telemetry"] if e.get("fact")})}),
    }


def _problems(inc: dict, files: dict[str, str]) -> list[str]:
    from .validate import check_incident_files
    return check_incident_files(inc, files)


def fact_problems(inc: dict, gen: dict) -> list[str]:
    """Every fact rendered, and visible before the first cutoff unless it names a later time."""
    first_cut = ts(inc["decision_points"][0]["cutoff"])
    problems = []
    for i, fact in enumerate(inc["telemetry_facts"], start=1):
        times = [ts(_abs(inc, t)) for t in re.findall(r"\b(\d{2}:\d{2})\b", fact)]
        entries = [ts(_abs(inc, e["at"])) for e in gen["telemetry"] if e.get("fact") == i]
        if not entries:
            problems.append(f"telemetry fact {i} is not rendered")
        elif min(entries) > first_cut and not any(t > first_cut for t in times):
            problems.append(f"telemetry fact {i} first appears at {min(entries).strftime('%H:%M:%S')}, after the "
                            f"first cutoff {first_cut.strftime('%H:%M:%S')}; show it earlier")
    return problems


def generate_incident(inc: dict, attempts: int = 3) -> dict:
    store = get_store()
    feedback = ""
    for attempt in range(1, attempts + 1):
        gen = llm.json_call(GEN_SYSTEM, _gen_prompt(inc, feedback), GEN_SCHEMA, max_tokens=24000)
        files = build_records(inc, gen)
        problems = _problems(inc, files)
        problems += fact_problems(inc, gen)
        if not problems:
            break
        feedback = "\n".join(f"- {p}" for p in problems)
    files.pop("_generated.json")
    for name, text in files.items():
        store.write_text(inc["id"], name, text)
    return {"id": inc["id"], "attempts": attempt, "problems": problems}


def generate(ids: list[str] | None = None) -> list[dict]:
    incs = [i for i in seed.incidents() if not ids or i["id"] in ids]
    with ThreadPoolExecutor(max_workers=config.concurrency()) as pool:
        results = list(pool.map(generate_incident, incs))
    return results
