"""The runbook walk (DESIGN.md, "The extractor: walking the runbook").

One incident, seven steps: pick up the runbook (code); gather the information with an id on every
entry (code); reconstruct the situation and the action log (1 call); check each runbook step (1 call
each); reconcile actions against steps (code); decisions and deviations with attribution; fix, outcome
and disposition (1 call). The walk is saved after every step so the screen can follow it live.
"""
from __future__ import annotations

import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .. import config, llm
from ..seed import ts
from .extractor import incident_sources

OUTCOMES = ["followed", "followed_with_condition", "followed_late", "checked_not_needed", "not_applicable", "skipped",
            "done_differently"]
DEVIATIONS = {"followed_with_condition", "followed_late", "skipped", "done_differently"}
DELIBERATE = ["deliberate", "mistake", "unclear", "not_a_deviation"]
NEEDS_EVIDENCE = {"followed", "followed_with_condition", "followed_late", "done_differently"}
MAX_EVIDENCE = 3


def effort() -> str:
    return config.env("LORE_WALK_EFFORT", "medium")


def walks_dir() -> Path:
    return config.STATE_DIR / "extraction" / "walks"


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ------------------------------------------------------------------ 1. the runbook, as steps (code)

def runbook_steps(text: str) -> dict:
    lines = text.strip().splitlines()
    version = re.search(r"\((v\d+)[^)]*\)", lines[0])
    steps, cur = [], None
    for line in lines[1:]:
        m = re.match(r"^(\d+)\.\s+([^.]+)\.\s*(.*)$", line.strip())
        if m:
            cur = {"n": int(m.group(1)), "title": m.group(2).strip(), "text": m.group(3).strip()}
            steps.append(cur)
        elif cur and line.strip():
            cur["text"] += " " + line.strip()
    return {"title": lines[0].strip(), "version": version.group(1) if version else "", "steps": steps}


# ------------------------------------------------------------------ 2. the information, with ids (code)

def entries(src: dict[str, Any]) -> list[dict]:
    items = [{"at": src["alert"]["at"], "source": "alert", "who": "pool-monitor",
              "text": f"{src['alert']['title']}. {src['alert']['details']}"}]
    items += [{"at": e["at"], "source": "timeline", "who": "", "text": e["text"]} for e in src["timeline"]]
    items += [{"at": e["at"], "source": "chat", "who": f"{e['author']} ({e['role']})", "text": e["text"]}
              for e in src["chat"]]
    for name, rows in src["telemetry"].items():
        items += [{"at": e["at"], "source": "telemetry", "who": name, "text": e["text"]} for e in rows]
    for d in src["decisions"]:
        target = f" {d['target']}" if d["target"] else ""
        items.append({"at": d["decided_at"], "source": "decision", "who": "team record",
                      "text": f"{d['type']} decision: {d['action']}{target}"})
        if d["review"]:
            items.append({"at": d["decided_at"], "source": "review", "who": "incident review", "text": d["review"]})
    items.sort(key=lambda e: (ts(e["at"]), ["alert", "timeline", "telemetry", "chat", "decision", "review"].index(e["source"])))
    for i, e in enumerate(items, start=1):
        e["id"] = f"E-{i:03d}"
    return items


def stream_text(items: list[dict]) -> str:
    return "\n".join(f"{e['id']} {e['at'][11:19]} [{e['source']}]{' ' + e['who'] + ':' if e['who'] else ''} {e['text']}"
                     for e in items)


# ------------------------------------------------------------------ model calls

IDS = {"type": "array", "items": {"type": "string"}}

SITUATION_SYSTEM = """You reconstruct what happened in one past incident, from its records, before anyone judges how
the team followed its runbook. Every line of the record has an id (E-001 …). Cite ids for everything;
never invent. Report:
- the situation: what was failing, what the telemetry and chat show about each component involved,
  recent deploys, the payment error rate;
- contradictions: ONLY facts that a written record (the service catalog or the runbook) states wrongly
  about the systems or the people, shown false by the evidence: for example the catalog giving a
  database the wrong role, or a service the wrong owner. The team choosing to act differently from the
  runbook is NOT a contradiction; leave that out. For each: "says" is the record's own words, copied
  exactly (a phrase from the runbook text, or a fragment of the catalog JSON such as
  "name": "x", "role": "y"); what the evidence shows; and which runbook step it affects (0 if none);
- the action log: every action the team took on the systems or to involve people (paging, asking for
  approval, restarting, ending sessions, rolling back, failing over, opening tickets, declaring the
  incident), each with when, who and what. Not discussion, not checks that changed nothing;
- who called each recorded team decision (the decision entries), from the chat around it: a person
  named in the record, a team, or unknown if the record does not say.
Keep every text field to one short sentence."""

SITUATION_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["failing", "components", "deploys", "error_rate", "contradictions", "actions", "decisions"],
    "properties": {
        "failing": {"type": "string"},
        "components": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                       "required": ["name", "observed", "evidence"],
                       "properties": {"name": {"type": "string"}, "observed": {"type": "string"}, "evidence": IDS}}},
        "deploys": {"type": "string"}, "error_rate": {"type": "string"},
        "contradictions": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                           "required": ["record", "says", "evidence_shows", "affects_step", "evidence"],
                           "properties": {"record": {"type": "string", "enum": ["catalog", "runbook"]},
                                          "says": {"type": "string"}, "evidence_shows": {"type": "string"},
                                          "affects_step": {"type": "integer"}, "evidence": IDS}}},
        "actions": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                    "required": ["at", "who", "what", "evidence"],
                    "properties": {"at": {"type": "string"}, "who": {"type": "string"}, "what": {"type": "string"},
                                   "evidence": IDS}}},
        "decisions": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                      "required": ["type", "called_by_kind", "called_by", "evidence"],
                      "properties": {"type": {"type": "string"},
                                     "called_by_kind": {"type": "string", "enum": ["person", "team", "unknown"]},
                                     "called_by": {"type": "string"},
                                     "evidence": IDS}}},
    },
}

STEP_SYSTEM = """You check one step of the team's runbook against what the team actually did in one past incident.
You get the step, the situation and the action log already reconstructed, and the record (every line has
an id). Decide the outcome:
- followed: the team did what the step says, when it applied;
- followed_with_condition: the team did what the step says, but only after meeting a condition the
  runbook does not have (an approval, a wait, a time window);
- followed_late: did it, but late (say how late and cite the evidence);
- checked_not_needed: the step's condition was looked at and did not hold;
- not_applicable: the step's condition did not hold and nobody needed to check;
- skipped: the condition held but the team did not do it;
- done_differently: the condition held and the team did something else instead.
Be brief:
- what: ONE sentence, at most 25 words: the action and, if it matters, when.
- who: the people involved, by name exactly as the record gives them (e.g. "Ravi (SRE)"), comma
  separated; a team name if no person is named; nobody else.
- why: the reason only if a cited entry states it, in one sentence (else empty).
- condition: ONLY when the deviation is deliberate (someone gave a reason), the
  circumstance under which the team acted differently, as a short phrase of at most 12 words, e.g.
  "inside the settlement window" or "the primary is degraded, not overloaded". Never what happened,
  when it happened, or why: those go in what, when and why. Else empty.
- required_approval: any approval or person the team waited for (e.g. "treasury-ops"); else empty.
- evidence: the one to three entry ids that best prove it. No more than three.
- runbook_issue: if this incident shows the step itself is wrong, in the wrong order relative to
  another step, or missing a condition, say so in one sentence (e.g. "Step 4 also matches a degraded
  primary, where raising the pool makes things worse; it should apply only when the primary is
  healthy."); else empty. Judge the procedure, not the team.
List the action-log numbers (1-based) this step accounts for.
For followed_with_condition, skipped, followed_late or done_differently, say whether it was deliberate
(someone gave a reason), a mistake (an incident review says so) or unclear; otherwise not_a_deviation."""

STEP_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["outcome", "what", "when", "who", "why", "why_evidence", "condition", "required_approval",
                 "runbook_issue", "deliberate", "actions", "evidence"],
    "properties": {
        "outcome": {"type": "string", "enum": OUTCOMES}, "what": {"type": "string"},
        "when": {"type": "string"}, "who": {"type": "string"},
        "why": {"type": "string"}, "why_evidence": IDS,
        "condition": {"type": "string"}, "required_approval": {"type": "string"},
        "runbook_issue": {"type": "string"},
        "deliberate": {"type": "string", "enum": DELIBERATE},
        "actions": {"type": "array", "items": {"type": "integer"}}, "evidence": IDS,
    },
}

OUTCOME_SYSTEM = """You record how one past incident ended. Keep every text field to one short sentence and cite
at most three entries per item. The disposition is exactly one of:
- resolved: the cause itself was fixed;
- mitigated: the impact was removed but the cause is still open (for example traffic was failed over
  away from failing storage while a ticket on the storage is still open);
- monitoring_only: the team took no remediation and watched it clear. You get the record (every line has an id), the situation,
the action log and how each runbook step was handled. Report the fix that resolved it (what, when, who),
whether it worked, when the metrics recovered, the recovery time in minutes from the alert, the
disposition, and any follow-ups (tickets, review findings, after-the-fact actions). Cite ids."""

OUTCOME_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["fix", "fix_at", "fix_who", "worked", "recovered_at", "recovery_minutes", "disposition",
                 "follow_ups", "evidence"],
    "properties": {
        "fix": {"type": "string"}, "fix_at": {"type": "string"}, "fix_who": {"type": "string"},
        "worked": {"type": "boolean"}, "recovered_at": {"type": "string"}, "recovery_minutes": {"type": "integer"},
        "disposition": {"type": "string", "enum": ["resolved", "mitigated", "monitoring_only"]},
        "follow_ups": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                       "required": ["what", "evidence"], "properties": {"what": {"type": "string"}, "evidence": IDS}}},
        "evidence": IDS,
    },
}


def _call(kind: str, system: str, user: str, schema: dict, use_cache: bool = True) -> dict:
    model = config.extractor_model()
    key = llm.stable_hash({"v": 1, "kind": kind, "model": model, "effort": effort(), "system": system, "user": user})
    hit = llm.cache_get("walk", key) if use_cache else None
    if hit:
        llm.note_cache_hit()
        return hit
    out = llm.json_call(system, user, schema, max_tokens=16000, effort=effort(), model=model, stream=True)
    llm.cache_put("walk", key, out)
    return out


# ------------------------------------------------------------------ the walk

def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


STOPWORDS = {"the", "team", "on", "call", "sre", "dba", "not", "named", "none", "unknown", "and", "incident",
             "commander", "support", "payments", "platform", "risk", "treasury", "ops", "record", "person", "engineer",
             "senior", "database", "lead", "no", "individual", "in", "of", "who"}


def _names(who: str) -> list[str]:
    """Capitalised words in a 'who' field outside brackets: 'Ravi (SRE), Mei (SRE), Tom' -> Ravi, Mei, Tom."""
    cleaned = re.sub(r"\([^)]*\)", "", who or "")
    return [m for m in re.findall(r"\b[A-Z][a-z]+\b", cleaned) if m.lower() not in STOPWORDS]


def _valid(ids: list[str], known: set[str], problems: list[str], where: str) -> list[str]:
    bad = [i for i in ids if i not in known]
    if bad:
        problems.append(f"{where}: cited ids that do not exist: {', '.join(bad)}")
    return [i for i in ids if i in known]


def path(incident_id: str) -> Path:
    return walks_dir() / f"{incident_id}.json"


def load(incident_id: str) -> dict | None:
    p = path(incident_id)
    return json.loads(p.read_text()) if p.exists() else None


def _save(w: dict) -> None:
    walks_dir().mkdir(parents=True, exist_ok=True)
    tmp = path(w["incident"]).with_suffix(".tmp")
    tmp.write_text(json.dumps(w, indent=1))
    tmp.replace(path(w["incident"]))


def walk(incident_id: str, use_cache: bool = True) -> dict:
    src = incident_sources(incident_id)
    if src["meta"]["split"] != "working":
        raise RuntimeError(f"{incident_id} is held back; walks read only the working set")
    rb = runbook_steps(src["runbook"])
    items = entries(src)
    known = {e["id"] for e in items}
    record = stream_text(items)
    w = {"incident": incident_id, "title": src["meta"]["title"], "model": config.extractor_model(), "live": not use_cache,
         "effort": effort(), "started_at": now(), "finished_at": None, "status": "running", "stage": "situation",
         "runbook": rb, "entries": items, "situation": None, "steps": [], "reconcile": None,
         "decisions": None, "outcome": None, "problems": [], "calls": 0, "seconds": None}
    _save(w)
    t0, calls0 = time.monotonic(), llm.cap_status()["calls"]
    rb_text = "\n".join(f"{s['n']}. {s['title']}. {s['text']}" for s in rb["steps"])
    names_in_record = _squash(" ".join(f"{e['who']} {e['text']}" for e in items)).lower()
    base = (f"RUNBOOK ({rb['version']}):\n{rb_text}\n\nSERVICE CATALOG:\n{json.dumps(src['catalog'], indent=1)}\n\n"
            f"THE RECORD OF {incident_id} ({src['meta']['title']}):\n{record}")

    # 3. reconstruct the situation and the action log
    sit = _call("situation", SITUATION_SYSTEM, base, SITUATION_SCHEMA, use_cache)
    for c in sit["components"] + sit["contradictions"] + sit["actions"] + sit["decisions"]:
        c["evidence"] = _valid(c["evidence"], known, w["problems"], "situation")[:MAX_EVIDENCE]
    # A correction must quote the record it corrects, word for word; otherwise it is dropped.
    record_texts = {"runbook": _squash(src["runbook"]),
                    "catalog": _squash(json.dumps(src["catalog"])) + " " + _squash(json.dumps(src["catalog"], indent=1))}
    kept = []
    for c in sit["contradictions"]:
        said = _squash(c["says"]).strip('"').strip()
        if said and said in record_texts.get(c["record"], ""):
            kept.append(c)
        else:
            w["problems"].append(f"correction dropped: the {c['record']} does not say \"{c['says']}\"")
    sit["contradictions"] = kept
    for i, a in enumerate(sit["actions"], start=1):
        a["n"] = i
    w["situation"] = sit
    w["stage"] = "step 1"
    _save(w)

    actions_text = "\n".join(f"{a['n']}. {a['at']} {a['who']}: {a['what']} ({', '.join(a['evidence'])})"
                             for a in sit["actions"])
    sit_text = json.dumps({k: sit[k] for k in ("failing", "components", "deploys", "error_rate", "contradictions")},
                          indent=1)

    # 4. check each runbook step
    for step in rb["steps"]:
        user = (f"THE STEP TO CHECK: {step['n']}. {step['title']}. {step['text']}\n\nTHE SITUATION:\n{sit_text}\n\n"
                f"THE ACTION LOG:\n{actions_text}\n\n{base}")
        r = _call(f"step{step['n']}", STEP_SYSTEM, user, STEP_SCHEMA, use_cache)
        r["n"], r["title"], r["text"] = step["n"], step["title"], step["text"]
        r["evidence"] = _valid(r["evidence"], known, w["problems"], f"step {step['n']}")[:MAX_EVIDENCE]
        r["why_evidence"] = _valid(r["why_evidence"], known, w["problems"], f"step {step['n']} reason")[:MAX_EVIDENCE]
        r["actions"] = [a for a in r["actions"] if 1 <= a <= len(sit["actions"])]
        r["checks"] = []
        if r["outcome"] in NEEDS_EVIDENCE and not r["evidence"]:
            r["checks"].append("no evidence cited for an action the team is said to have taken")
        if r["why"] and not r["why_evidence"]:
            r["checks"].append("reason dropped: no cited entry states it")
            r["why"] = ""
        if r["outcome"] not in DEVIATIONS:
            r["deliberate"] = "not_a_deviation"
            r["condition"], r["required_approval"] = "", ""
        if r["deliberate"] != "deliberate":
            r["condition"] = ""     # a mistake or an unclear deviation had no circumstance that justified it
        if len((r.get("condition") or "").split()) > 15:
            r["checks"].append("condition is longer than a short phrase")
        unknown = [n for n in _names(r["who"]) if n.lower() not in names_in_record]
        if unknown:
            r["checks"].append(f"names not found in the record: {', '.join(unknown)}")
        w["steps"].append(r)
        w["stage"] = f"step {step['n'] + 1}" if step["n"] < len(rb["steps"]) else "reconcile"
        _save(w)

    # 5. reconcile actions against steps (code)
    covered = {a for s in w["steps"] for a in s["actions"]}
    flagged = []
    for c in sit["contradictions"]:
        st = next((s for s in w["steps"] if s["n"] == c["affects_step"]), None)
        if st and st["outcome"] == "followed":
            flagged.append(f"step {st['n']} is judged followed, but the record it relies on is contradicted: {c['says']}")
    w["reconcile"] = {"not_in_runbook": [a for a in sit["actions"] if a["n"] not in covered], "flagged": flagged}

    # 6. decisions with attribution (code: the recorded decisions, with who called them)
    # Match each recorded decision to the model's attribution: by the decision entry it cites, then by
    # the action it names, then by the decision point's name.
    decision_entry = {e["text"].split(" decision:")[0]: e["id"] for e in items if e["source"] == "decision"}

    def _match(d: dict) -> dict:
        eid = decision_entry.get(d["type"])
        for cand in sit["decisions"]:
            if eid and eid in cand["evidence"]:
                return cand
        for cand in sit["decisions"]:
            t = cand["type"].lower()
            if d["action"] in t and (not d["target"] or d["target"] in t):
                return cand
        for cand in sit["decisions"]:
            if d["type"] in cand["type"].lower():
                return cand
        return {}

    who = {d["type"]: _match(d) for d in src["decisions"]}
    # Attribution is explicit: who called each decision, and who carried it out (from the action log).
    def _who(text: str) -> tuple[str, str]:
        t = (text or "").strip()
        if t.lower() in ("", "unknown", "not recorded", "none"):
            return "unknown", ""
        return ("person" if _names(t) else "team"), t

    carried = {}
    for d in src["decisions"]:
        act = next((a for a in sit["actions"] if a["at"][:5] == d["decided_at"][11:16]), None)
        carried[d["type"]] = (_who(act["who"]) + (act["evidence"],)) if act else ("unknown", "", [])
    w["decisions"] = [{"type": d["type"], "at": d["decided_at"], "action": d["action"], "target": d["target"],
                       "called_by_kind": who[d["type"]].get("called_by_kind", "unknown"),
                       "who": "" if who[d["type"]].get("called_by_kind", "unknown") == "unknown" else who[d["type"]].get("called_by", ""),
                       "carried_kind": carried[d["type"]][0], "carried_by": carried[d["type"]][1],
                       "evidence": who[d["type"]].get("evidence", []) + [i for i in carried[d["type"]][2]
                                                                         if i not in who[d["type"]].get("evidence", [])],
                       "review": d["review"]}
                      for d in src["decisions"]]
    w["stage"] = "outcome"
    _save(w)

    # 7. fix, outcome and disposition
    steps_text = "\n".join(f"step {s['n']} ({s['title']}): {s['outcome']}: {s['what']}" for s in w["steps"])
    out = _call("outcome", OUTCOME_SYSTEM, f"THE SITUATION:\n{sit_text}\n\nTHE ACTION LOG:\n{actions_text}\n\n"
                f"THE STEPS:\n{steps_text}\n\n{base}", OUTCOME_SCHEMA, use_cache)
    out["evidence"] = _valid(out["evidence"], known, w["problems"], "outcome")
    for f in out["follow_ups"]:
        f["evidence"] = _valid(f["evidence"], known, w["problems"], "follow-up")
    w["outcome"] = out
    w["status"], w["stage"], w["finished_at"] = "done", "done", now()
    w["seconds"] = round(time.monotonic() - t0, 1)
    w["calls"] = llm.cap_status()["calls"] - calls0
    w["saved_to"] = save_output(annotated(w))
    _save(w)
    return w


# ------------------------------------------------------------------ the output: the annotated runbook

def _ev(ids: list[str], by_id: dict[str, dict]) -> list[dict]:
    return [{"id": i, "at": by_id[i]["at"][11:19], "source": by_id[i]["source"], "who": by_id[i]["who"],
             "text": by_id[i]["text"]} for i in ids if i in by_id]


def annotated(w: dict) -> dict:
    """The self-contained output of a walk, built from the working file (partial while it runs)."""
    by_id = {e["id"]: e for e in w["entries"]}
    sit = w.get("situation") or {}
    contradictions = sit.get("contradictions", [])
    step_of = {a: s["n"] for s in w["steps"] for a in s.get("actions", [])}
    steps = []
    for st in w["runbook"]["steps"]:
        r = next((x for x in w["steps"] if x["n"] == st["n"]), None)
        steps.append({
            "n": st["n"], "title": st["title"], "runbook_says": st["text"],
            "outcome": r["outcome"] if r else None,
            "deliberate": r["deliberate"] if r else None,
            "what_happened": r["what"] if r else None, "when": r["when"] if r else None, "who": r["who"] if r else None,
            "why": ({"text": r["why"], "quotes": _ev(r["why_evidence"], by_id)} if r and r["why"] else None),
            "condition": (r.get("condition") or None) if r else None,
            "required_approval": (r.get("required_approval") or None) if r else None,
            "runbook_issue": (r.get("runbook_issue") or None) if r else None,
            "evidence": _ev(r["evidence"], by_id) if r else [],
            "corrections": [{"record": c["record"], "says": c["says"], "evidence_shows": c["evidence_shows"]}
                            for c in contradictions if c["affects_step"] == st["n"]],
            "checks": r["checks"] if r else [],
        })
    rec = w.get("reconcile") or {}
    out = w.get("outcome")
    return {
        "incident": w["incident"], "title": w.get("title"),
        "runbook": {"title": w["runbook"]["title"], "version": w["runbook"]["version"]},
        "walked_by": w.get("model"), "effort": w.get("effort"), "walked_at": w.get("finished_at") or w.get("started_at"),
        "status": "proposed" if w.get("status") == "done" else w.get("status"),
        "situation": {k: sit.get(k) for k in ("failing", "error_rate", "deploys")} if sit else None,
        "steps": steps,
        "action_log": [{"n": a["n"], "at": a["at"], "who": a["who"], "what": a["what"], "step": step_of.get(a["n"]),
                        "evidence": _ev(a["evidence"], by_id)} for a in sit.get("actions", [])],
        "not_in_runbook": [{"at": a["at"], "who": a["who"], "what": a["what"], "evidence": _ev(a["evidence"], by_id)}
                           for a in rec.get("not_in_runbook", [])],
        "corrections": [{"record": c["record"], "says": c["says"], "evidence_shows": c["evidence_shows"],
                         "affects_step": c["affects_step"] or None, "evidence": _ev(c["evidence"], by_id)}
                        for c in contradictions],
        "runbook_issues": [{"steps": [x["n"]], "issue": x["runbook_issue"], "evidence": _ev(x["evidence"], by_id)}
                           for x in w["steps"] if x.get("runbook_issue")],
        "decisions": [{"type": d["type"], "at": d["at"][11:19], "action": d["action"], "target": d["target"],
                       "called_by": {"kind": d.get("called_by_kind", "unknown"), "name": d["who"] or None},
                       "carried_out_by": {"kind": d.get("carried_kind", "unknown"), "name": d.get("carried_by") or None},
                       "evidence": _ev(d["evidence"], by_id), "review": d["review"]}
                      for d in (w.get("decisions") or [])],
        "outcome": ({"fix": out["fix"], "at": out["fix_at"], "by": out["fix_who"], "worked": out["worked"],
                     "recovered_at": out["recovered_at"], "recovery_minutes": out["recovery_minutes"],
                     "disposition": out["disposition"],
                     "follow_ups": [{"what": f["what"], "evidence": _ev(f["evidence"], by_id)} for f in out["follow_ups"]],
                     "evidence": _ev(out["evidence"], by_id)} if out else None),
        "flags": rec.get("flagged", []) + w.get("problems", []),
    }


def _lake():
    from ..store import get_store
    st = get_store()
    return st if st.name == "s3" else None


def output_location(incident_id: str) -> str:
    st = _lake()
    if st:
        return f"s3://{st.bucket}/{st.prefix}walks/{incident_id}.json"
    return str(config.STATE_DIR / "extraction" / "annotated" / f"{incident_id}.json")


def save_output(doc: dict) -> str:
    body = json.dumps(doc, indent=1)
    st = _lake()
    if st:
        st.ensure_bucket()
        st.s3.put_object(Bucket=st.bucket, Key=f"{st.prefix}walks/{doc['incident']}.json", Body=body.encode(),
                         ContentType="application/json")
    else:
        p = Path(output_location(doc["incident"]))
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(body)
    return output_location(doc["incident"])


def load_output(incident_id: str) -> dict | None:
    st = _lake()
    if st:
        try:
            body = st.s3.get_object(Bucket=st.bucket, Key=f"{st.prefix}walks/{incident_id}.json")["Body"].read()
        except st.s3.exceptions.NoSuchKey:
            return None
        return json.loads(body)
    p = Path(output_location(incident_id))
    return json.loads(p.read_text()) if p.exists() else None


def clear(incident_id: str) -> dict:
    """Delete one incident's walk: the working file on the VM and the saved output in the lake.
    Cached model replies are kept; a live walk ignores them anyway."""
    removed = []
    p = path(incident_id)
    if p.exists():
        p.unlink()
        removed.append(str(p.relative_to(config.ROOT)))
    st = _lake()
    if st:
        key = f"{st.prefix}walks/{incident_id}.json"
        try:
            st.s3.head_object(Bucket=st.bucket, Key=key)
            st.s3.delete_object(Bucket=st.bucket, Key=key)
            removed.append(f"s3://{st.bucket}/{key}")
        except Exception:
            pass
    else:
        q = Path(output_location(incident_id))
        if q.exists():
            q.unlink()
            removed.append(str(q))
    return {"incident": incident_id, "removed": removed}
