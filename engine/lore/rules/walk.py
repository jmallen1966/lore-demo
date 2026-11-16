"""The runbook walk (DESIGN.md, "The extractor: walking the runbook" and "The output's sections").

One incident: pick up the runbook (code); gather the record with an id on every entry (code);
reconstruct the trigger, roles, assets, corrections and actions (1 call); check each runbook step (1 call
each); the outcome (1 call). The output has seven sections: trigger, roles, assets, steps in time order
with actor -> verb -> object -> result actions beneath each, outcome, runbook issues. The walk is saved
after every stage so the screen can follow it live.
"""
from __future__ import annotations

import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .. import config, llm, vocab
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

# One system instruction shared by every call of a walk. The reply format is also part of the cached
# prefix, so only calls with the same format (the six step checks) can share the cache.
COMMON_SYSTEM = """You analyse one past incident for Lore, which builds the rules SRE teams follow from their own
history. You get the team's runbook, the service catalog and the incident's record, in which every line
has an id (E-001 ...). Cite ids for everything; never invent; when the record does not show something,
write "not in the record". After the record comes your task for this call."""

# List prices per million tokens: input, cache write (1.25x input), cache read, output.
PRICES_BY_MODEL = {
    "claude-opus-5-5": {"input": 4.00, "cache_write": 5.00, "cache_read": 0.20, "output": 20.00},
    "claude-sonnet-5-5": {"input": 2.00, "cache_write": 2.50, "cache_read": 0.10, "output": 10.00},
    "claude-haiku-5-5": {"input": 0.10, "cache_write": 0.125, "cache_read": 0.01, "output": 0.50},
}
PRICES = PRICES_BY_MODEL["claude-opus-5-5"]


DEFAULT_MODELS = {"reconstruct": "claude-sonnet-5-5", "steps": "claude-haiku-5-5", "outcome": "claude-sonnet-5-5"}


def models_for(variant: str | None) -> dict[str, str]:
    """Which model runs each part of a walk. Decided: Sonnet 5.5 for reconstruct and outcome, Haiku 5.5 for
    the step checks (DESIGN.md, "Which model does what"). Overridable with LORE_WALK_MODEL_RECONSTRUCT,
    LORE_WALK_MODEL_STEPS and LORE_WALK_MODEL_OUTCOME. Variants exist for side-by-side tests."""
    if variant == "opus":
        m = "claude-opus-5-5"
        return {"reconstruct": m, "steps": m, "outcome": m}
    if variant == "sonnet":
        return {"reconstruct": "claude-sonnet-5-5", "steps": "claude-sonnet-5-5", "outcome": "claude-sonnet-5-5"}
    return {k: config.env(f"LORE_WALK_MODEL_{k.upper()}", v) for k, v in DEFAULT_MODELS.items()}
SIGNALS = ["latency", "traffic", "errors", "saturation"]
ROLES = ["incident_commander", "sre_on_call", "sre", "senior_sre", "dba_on_call", "approver",
         "communications_support", "automation", "other"]

RECONSTRUCT_SYSTEM = """You reconstruct one past incident from its records, before anyone judges how the team followed its
runbook. Every line of the record has an id (E-001 …). Cite ids for everything; never invent; when the
record does not show something, write "not in the record". Keep every text field short. Report:

- trigger: the alert (name, source, when it fired, the condition it fired on, the asset it fired on) and
  the four golden signals at the trigger (latency, traffic, errors, saturation). For each signal:
  EXACTLY ONE concrete KPI the record has for this service (if it has several, the one closest to what
  the alert or the customer sees; never two KPIs in one field, and the values must be for that KPI only), the asset, the baseline before the incident, the value
  at the trigger, the threshold if one is stated, and when it first moved. Then, in one line, which
  signal moved first (the lead indicator). What fired, never why.
- roles: everyone who took part, as a register: the role (one of the fixed list; sre_on_call is whoever
  acknowledged the page), the team, and the name exactly as the record gives it. Include teams that acted with no person named (e.g. an approving
  team) and automation (the monitor or bot that raised the alert).
- assets: every configuration item the incident involves (services, databases, jobs), by the name the
  catalog uses, with its type; include assets the catalog does not list (e.g. a standby).
- contradictions: ONLY facts that the service catalog or the runbook states wrongly about the systems or
  the people, shown false by the evidence (e.g. the catalog giving a database the wrong role). The team
  choosing to act differently from the runbook is NOT a contradiction. "says" is the record's own words,
  copied exactly; say what the evidence shows and which runbook step it affects (0 if none).
- actions: everything the team did, in time order, as actor → verb → object → result: the actor's role
  (from your register) and name as recorded ("" if not named); a short verb; the asset or team it was
  done to; and the result in a few words from the record ("unknown" if the record does not show one).
  Include: actions on the systems; paging and asking for approval; approvals given; explicit calls a
  person made (e.g. "called a hold on the failover"); checks (e.g. checked the deploy history);
  explicit decisions not to do something; declaring the incident; housekeeping. Not general
  discussion. Give each a kind:
    change: it changes something or commits the team: an action on a system, declaring the incident,
      paging, asking for or giving an approval, a call such as a hold, a ticket;
    no_action: an explicit decision NOT to do something (e.g. decided against raising the pool, decided
      not to kill queries), however it is worded;
    check: looking at something to learn or rule something out;
    housekeeping: acknowledging a page, assigning roles, status updates, setting monitoring, closing.
  For each check, decides_step: the number of the runbook step the check serves, by telling whether
  that step's condition holds or whether its action is safe to take. A check on the kind of database
  serves the read-replica and primary steps; a check on whether any service or job is holding or
  leaking connections (its sessions, its call volume, its schedule) serves the step about services
  leaking connections; checking the standby before failing over serves the failover step. 0 if it
  serves no step, and 0 for every action that is not a check.
  For each action, blast_radius: what the action could break if taken, ONLY when someone in the record
  states that risk (e.g. "a failover now can strand in-flight settlements"), with the ids that state it;
  otherwise empty. Put the risk only on the action that would cause it (the failover), never on actions
  that avoided or delayed it (holding the failover, asking for approval). Never infer a risk nobody
  stated.
- failing: one sentence on what was failing (context for the step checks)."""

_SIGNAL = {"type": "object", "additionalProperties": False,
           "required": ["signal", "kpi", "ci", "baseline", "at_trigger", "threshold", "first_moved", "evidence"],
           "properties": {"signal": {"type": "string", "enum": SIGNALS}, "kpi": {"type": "string"},
                          "ci": {"type": "string"}, "baseline": {"type": "string"},
                          "at_trigger": {"type": "string"}, "threshold": {"type": "string"},
                          "first_moved": {"type": "string"}, "evidence": IDS}}

RECONSTRUCT_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["trigger", "roles", "assets", "contradictions", "actions", "failing"],
    "properties": {
        "trigger": {"type": "object", "additionalProperties": False, "required": ["alert", "signals", "lead"],
                    "properties": {
                        "alert": {"type": "object", "additionalProperties": False,
                                  "required": ["name", "source", "at", "condition", "ci", "evidence"],
                                  "properties": {"name": {"type": "string"}, "source": {"type": "string"},
                                                 "at": {"type": "string"}, "condition": {"type": "string"},
                                                 "ci": {"type": "string"}, "evidence": IDS}},
                        "signals": {"type": "array", "items": _SIGNAL},
                        "lead": {"type": "string"}}},
        "roles": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                  "required": ["role", "team", "name", "evidence"],
                  "properties": {"role": {"type": "string", "enum": ROLES}, "team": {"type": "string"},
                                 "name": {"type": "string"}, "evidence": IDS}}},
        "assets": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                   "required": ["ci", "type"],
                   "properties": {"ci": {"type": "string"},
                                  "type": {"type": "string", "enum": ["service", "database", "job", "other"]}}}},
        "contradictions": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                           "required": ["record", "ci", "says", "evidence_shows", "affects_step", "evidence"],
                           "properties": {"record": {"type": "string", "enum": ["catalog", "runbook"]},
                                          "ci": {"type": "string"}, "says": {"type": "string"},
                                          "evidence_shows": {"type": "string"},
                                          "affects_step": {"type": "integer"}, "evidence": IDS}}},
        "actions": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                    "required": ["at", "kind", "actor_role", "actor_name", "verb", "object", "result", "decides_step",
                                 "blast_radius", "blast_radius_evidence", "evidence"],
                    "properties": {"at": {"type": "string", "description": "HH:MM:SS"},
                                   "kind": {"type": "string", "enum": ["change", "no_action", "check", "housekeeping"]},
                                   "actor_role": {"type": "string", "enum": ROLES},
                                   "actor_name": {"type": "string"}, "verb": {"type": "string"},
                                   "object": {"type": "string"}, "result": {"type": "string"},
                                   "decides_step": {"type": "integer"},
                                   "blast_radius": {"type": "string"}, "blast_radius_evidence": IDS,
                                   "evidence": IDS}}},
        "failing": {"type": "string"},
    },
}

STEP_SYSTEM = """You check one step of the team's runbook against what the team actually did in one past incident.
You get the step, the numbered action log already reconstructed, and the record (every line has an id).
Decide the verdict:
- followed: the team did what the step says, when it applied;
- followed_with_condition: the team did what the step says, but only after meeting a condition the
  runbook does not have (an approval, a wait, a time window);
- followed_late: did it, but a cited entry (a person or an incident review) says it was late;
- checked_not_needed: the step's condition was looked at and did not hold;
- not_applicable: the step's condition did not hold and nobody needed to check;
- skipped: the condition held, the team did not do it, and took no other action in its place;
- done_differently: the condition held and the team took a different action in its place.
Then:
- actions: the action-log numbers (1-based) that belong to this step, including the checks that
  decided whether it applied and any decision NOT to do what this step says (e.g. a decision not to
  raise or restart a pool belongs to the pool step); empty if none.
- at: when this step happened (HH:MM:SS of its first action or of the decision about it); empty if
  nothing in the record touches it.
- deliberate: for followed_with_condition, skipped, followed_late or done_differently: deliberate
  (someone gave a reason), mistake (an incident review says so) or unclear; otherwise not_a_deviation.
- condition: ONLY for a deliberate deviation, the circumstance under which the team acted differently,
  a short phrase of at most 12 words (e.g. "inside the settlement window"); else empty.
- required_approval: any approval the team waited for (e.g. "treasury-ops"); else empty.
- why: the reason only if a cited entry states it, in one sentence; else empty. why_evidence: its ids.
- runbook_issue: if this incident shows the step itself is wrong, out of order, or missing a condition,
  one sentence stating only what the record shows; no further recommendation the record does not
  support (e.g. do not add "and it should say how to get approval quickly" unless someone said so);
  else empty. Judge the procedure, not the team.
- evidence: the one to three entry ids that best prove the verdict."""

STEP_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["verdict", "actions", "at", "deliberate", "condition", "required_approval", "why",
                 "why_evidence", "runbook_issue", "evidence"],
    "properties": {
        "verdict": {"type": "string", "enum": OUTCOMES},
        "actions": {"type": "array", "items": {"type": "integer"}}, "at": {"type": "string"},
        "deliberate": {"type": "string", "enum": DELIBERATE},
        "condition": {"type": "string"}, "required_approval": {"type": "string"},
        "why": {"type": "string"}, "why_evidence": IDS, "runbook_issue": {"type": "string"}, "evidence": IDS,
    },
}

OUTCOME_SYSTEM = """You record how one past incident ended, in the same terms as how it started. Keep every text
field short; cite at most three entries per item; write "not in the record" when the record does not
show something. Report:
- signals_at_recovery: the same golden signals as at the trigger (you get them), with their values once
  the incident was over and when;
- fix_action: the action-log number (1-based) of the action that resolved it;
- worked, recovered_at (HH:MM:SS), recovery_minutes (from the alert to recovery);
- disposition, exactly one of: resolved (the cause itself was fixed); mitigated (the impact was removed
  but the cause is still open, e.g. traffic failed over away from failing storage while a ticket on the
  storage is open); monitoring_only (no remediation; the team watched it clear);
- impact (the incident's blast radius), from the record only: the assets that were hurt and how,
  each with the signal that shows it (e.g. payment errors at 8% on payments-api); the business impact
  the record states (e.g. customers seeing failed card payments), or "not in the record"; and the
  assets the record shows were unaffected (spared). Never estimate counts of customers, transactions
  or money.
- follow_ups: ONLY open items the record itself states (a ticket that was opened and not closed, an
  incident-review finding, an action someone said they would take later), each with the role that
  owns it (from the fixed list), the asset it concerns, and the entry ids that state it. Never add your
  own recommendations."""

OUTCOME_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["impact", "signals_at_recovery", "fix_action", "worked", "recovered_at", "recovery_minutes",
                 "disposition", "follow_ups"],
    "properties": {
        "impact": {"type": "object", "additionalProperties": False,
                   "required": ["hurt", "business", "business_evidence", "spared"],
                   "properties": {
                       "hurt": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                "required": ["ci", "how", "evidence"],
                                "properties": {"ci": {"type": "string"}, "how": {"type": "string"}, "evidence": IDS}}},
                       "business": {"type": "string"}, "business_evidence": IDS,
                       "spared": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                  "required": ["ci", "evidence"],
                                  "properties": {"ci": {"type": "string"}, "evidence": IDS}}}}},

        "signals_at_recovery": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                "required": ["signal", "kpi", "ci", "value", "at", "evidence"],
                                "properties": {"signal": {"type": "string", "enum": SIGNALS}, "kpi": {"type": "string"},
                                               "ci": {"type": "string"}, "value": {"type": "string"},
                                               "at": {"type": "string"}, "evidence": IDS}}},
        "fix_action": {"type": "integer"}, "worked": {"type": "boolean"},
        "recovered_at": {"type": "string"}, "recovery_minutes": {"type": "integer"},
        "disposition": {"type": "string", "enum": ["resolved", "mitigated", "monitoring_only"]},
        "follow_ups": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                       "required": ["what", "owner_role", "ci", "evidence"],
                       "properties": {"what": {"type": "string"}, "owner_role": {"type": "string", "enum": ROLES},
                                      "ci": {"type": "string"}, "evidence": IDS}}},
    },
}


def _call(kind: str, task: str, base: str, schema: dict, use_cache: bool, usage: list, lock,
          prompt_cache: bool = False, model: str | None = None) -> dict:
    """One call: the shared record (cached) first, then this call's task. Records its usage."""
    model = model or config.extractor_model()
    key = llm.stable_hash({"v": 4, "kind": kind, "model": model, "effort": effort(), "system": COMMON_SYSTEM,
                           "base": base, "task": task})
    hit = llm.cache_get("walk", key) if use_cache else None
    if hit:
        llm.note_cache_hit()
        with lock:
            usage.append({"kind": kind, "model": model, "from_reply_cache": True, "input": 0, "cache_write": 0,
                          "cache_read": 0, "output": 0, "seconds": 0})
        return hit
    out, u = llm.json_call_cached(COMMON_SYSTEM, base, task, schema, max_tokens=16000, effort=effort(), model=model,
                                  cache=prompt_cache)
    llm.cache_put("walk", key, out)
    with lock:
        usage.append({"kind": kind, "model": model, "from_reply_cache": False, **u})
    return out


def usage_totals(usage: list) -> dict:
    t = {k: sum(c[k] for c in usage) for k in ("input", "cache_write", "cache_read", "output")}
    t["calls"] = sum(1 for c in usage if not c["from_reply_cache"])
    cost = uncached = 0.0
    for c in usage:
        pr = PRICES_BY_MODEL.get(c.get("model") or "", PRICES)
        cost += sum(c[k] * pr[k] for k in ("input", "cache_write", "cache_read", "output"))
        uncached += (c["input"] + c["cache_write"] + c["cache_read"]) * pr["input"] + c["output"] * pr["output"]
    t["cost_usd"] = round(cost / 1_000_000, 4)
    t["cost_without_caching_usd"] = round(uncached / 1_000_000, 4)
    return t


# ------------------------------------------------------------------ helpers

def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


STOPWORDS = {"the", "team", "on", "call", "sre", "dba", "not", "named", "none", "unknown", "and", "incident",
             "commander", "support", "payments", "platform", "risk", "treasury", "ops", "record", "person", "engineer",
             "senior", "database", "lead", "no", "individual", "in", "of", "who"}


def _names(who: str) -> list[str]:
    """Capitalised words in a name field outside brackets: 'Ravi (SRE), Mei (SRE), Tom' -> Ravi, Mei, Tom."""
    cleaned = re.sub(r"\([^)]*\)", "", who or "")
    return [m for m in re.findall(r"\b[A-Z][a-z]+\b", cleaned) if m.lower() not in STOPWORDS]


def _valid(ids: list[str], known: set[str], problems: list[str], where: str) -> list[str]:
    bad = [i for i in ids if i not in known]
    if bad:
        problems.append(f"{where}: cited ids that do not exist: {', '.join(bad)}")
    return [i for i in ids if i in known][:MAX_EVIDENCE]


def _hms(t: str) -> str:
    m = re.search(r"(\d{1,2}):(\d{2})(?::(\d{2}))?", t or "")
    return f"{int(m.group(1)):02d}:{m.group(2)}:{m.group(3) or '00'}" if m else ""


def path(incident_id: str, variant: str | None = None) -> Path:
    return walks_dir() / (f"{incident_id}.json" if not variant else f"variants/{incident_id}.{variant}.json")


def load(incident_id: str, variant: str | None = None) -> dict | None:
    p = path(incident_id, variant)
    return json.loads(p.read_text()) if p.exists() else None


def _save(w: dict) -> None:
    target = path(w["incident"], w.get("variant"))
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps(w, indent=1))
    tmp.replace(target)


def _catalog_index(catalog: dict) -> dict[str, dict]:
    idx = {}
    for s in catalog.get("services", []):
        idx[s["name"]] = {"type": "job" if s.get("role") == "scheduled_job" else "service",
                          "catalog_role": s.get("role"), "owner": s.get("owner")}
    for d in catalog.get("databases", []):
        idx[d["name"]] = {"type": "database", "catalog_role": d.get("role"), "owner": d.get("owner")}
    return idx


# ------------------------------------------------------------------ settled by code after the step checks

_GENERIC = {"with", "that", "this", "from", "decided", "chose", "declined", "not", "payments", "payments-api",
            "payments-db", "service", "services", "database", "calling", "alert", "incident", "team", "the", "and"}


def _words(t: str) -> set[str]:
    return {x for x in re.findall(r"[a-z][a-z\-]{3,}", (t or "").lower())} - _GENERIC


def _secs(t: str) -> int | None:
    m = re.match(r"(\d{2}):(\d{2}):(\d{2})", t or "")
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3)) if m else None


def _gap(step_at: str | None, action_at: str) -> int:
    a, b = _secs(step_at or ""), _secs(action_at)
    return abs(a - b) if a is not None and b is not None else 10 ** 6


def first_clause(text: str) -> str:
    parts = re.split(r"\s*[,;:(]\s*|\s+because\s+|\s+so\s+", text.strip())
    keep = [parts[0]]
    for part in parts[1:]:
        if part.lower().startswith("not "):
            keep.append(part)
        else:
            break
    return ", ".join(keep).rstrip(".")


def settle(w: dict, rc: dict, items: list[dict], src: dict) -> None:
    """Rules the model is not trusted with: a check sits under the step whose condition it decides; each
    action belongs to exactly one step; a step that did not
    apply keeps only its checks; a step that changed nothing was skipped, not done differently; the
    condition keeps its first clause; incident-review findings mark the step that owns the decision a
    mistake."""
    actions = {a["n"]: a for a in rc["actions"]}
    steps = w["steps"]
    # 0. Checks are placed by the reconstruct pass, which sees the whole runbook at once: under the step whose
    #    condition the check decides, or with the investigation when it decides none.
    by_n = {r["n"]: r for r in steps}
    for n, a in actions.items():
        if a.get("kind") != "check":
            continue
        home = by_n.get(a.get("decides_step") or 0)
        for r in steps:
            r["actions"] = [x for x in r["actions"] if x != n or r is home]
        if home is not None and n not in home["actions"]:
            home["actions"] = sorted(home["actions"] + [n])
    # 1. One owner per action.
    claims: dict[int, list[dict]] = {}
    for r in steps:
        for n in r["actions"]:
            claims.setdefault(n, []).append(r)
    for n, rs in claims.items():
        if len(rs) == 1:
            continue
        a = actions[n]
        subject = _words(f"{a['verb']} {a['object']}")
        # Closest in time to the step's own moment first, then wording, then evidence.
        owner = min(rs, key=lambda r: (_gap(r.get("at"), a["at"]),
                                       -len(subject & _words(f"{r['title']} {r['text']}")),
                                       -len(set(r["evidence"]) & set(a["evidence"])), r["n"]))
        for r in rs:
            if r is not owner:
                r["actions"] = [x for x in r["actions"] if x != n]
    # 2. A step that did not apply keeps only its checks.
    for r in steps:
        if r["verdict"] in ("not_applicable", "checked_not_needed"):
            kept = [n for n in r["actions"] if actions[n].get("kind") == "check"]
            if len(kept) != len(r["actions"]):
                r["checks"].append("actions that change something were moved out: this step did not apply")
            r["actions"] = kept
    # 2b. An unclaimed action aimed at a team that a step's own actions already deal with (a follow-up ping
    #     to treasury-ops) joins that step.
    owned = {n for r in steps for n in r["actions"]}
    for n, a in actions.items():
        obj = vocab.normalize_target(a["object"])
        if n in owned or a.get("kind") not in ("change", "no_action") or obj not in vocab.TEAMS:
            continue
        home = [r for r in steps if any(vocab.normalize_target(actions[m]["object"]) == obj for m in r["actions"])]
        if home:
            r = min(home, key=lambda r: _gap(r.get("at"), a["at"]))
            r["actions"] = sorted(set(r["actions"]) | {n})
    # 4. "Done differently" means a different action was taken: a step whose owned actions change nothing
    #    (only decisions not to act, and checks) was skipped.
    for r in steps:
        if r["verdict"] == "done_differently" and r["actions"] and \
                not any(actions[n].get("kind") == "change" for n in r["actions"]):
            r["verdict"] = "skipped"
            r["checks"].append("set to skipped by code: no different action was taken")
    # 5. The condition is a short circumstance: keep its first clause (and a "not ..." contrast that
    #    belongs to it); a reason or the approval after it has its own field.
    for r in steps:
        if r.get("condition"):
            r["condition"] = first_clause(r["condition"])
    # 3. Incident-review findings, applied by code.
    for d in src["decisions"]:
        if not d.get("review"):
            continue
        at = d["decided_at"][11:16]
        owner = next((r for r in steps for n in r["actions"] if actions[n]["at"][:5] == at), None)
        if owner is None:
            w["problems"].append(f"review finding not placed on a step: {d['review']}")
            continue
        review_id = next((e["id"] for e in items if e["source"] == "review" and e["text"] == d["review"]), None)
        owner["deliberate"] = "mistake"
        owner["condition"] = ""
        if "late" in d["review"].lower():
            owner["verdict"] = "followed_late"
        elif owner["verdict"] not in DEVIATIONS:
            owner["verdict"] = "done_differently"
        owner["why"] = d["review"]
        owner["why_evidence"] = [review_id] if review_id else []
        owner["checks"].append("set by code from the incident review")


# ------------------------------------------------------------------ the walk

def walk(incident_id: str, use_cache: bool = True, variant: str | None = None) -> dict:
    """A walk. With a variant (e.g. "cheap") it uses that variant's models and is kept apart: saved under
    walks/variants/ on the VM only, never to the lake, and never over the real walk."""
    models = models_for(variant)
    src = incident_sources(incident_id)
    if src["meta"]["split"] != "working":
        raise RuntimeError(f"{incident_id} is held back; walks read only the working set")
    rb = runbook_steps(src["runbook"])
    items = entries(src)
    known = {e["id"] for e in items}
    record = stream_text(items)
    names_in_record = _squash(" ".join(f"{e['who']} {e['text']}" for e in items)).lower()
    phases = [{"type": d["type"], "until": d["decided_at"][11:19]}
              for d in sorted(src["decisions"], key=lambda d: d["decided_at"])]
    w = {"format": 2, "variant": variant, "models": models, "phases": phases, "incident": incident_id, "title": src["meta"]["title"], "model": config.extractor_model(),
         "live": not use_cache, "effort": effort(), "started_at": now(), "finished_at": None, "status": "running",
         "stage": "reconstructing", "runbook": rb, "entries": items, "recon": None, "steps": [], "outcome": None,
         "problems": [], "calls": 0, "seconds": None}
    _save(w)
    t0, calls0 = time.monotonic(), llm.cap_status()["calls"]
    import threading
    lock = threading.Lock()
    usage: list = []
    w["usage"] = usage
    rb_text = "\n".join(f"{s['n']}. {s['title']}. {s['text']}" for s in rb["steps"])
    base = (f"RUNBOOK ({rb['version']}):\n{rb_text}\n\nSERVICE CATALOG:\n{json.dumps(src['catalog'], indent=1)}\n\n"
            f"THE RECORD OF {incident_id} ({src['meta']['title']}):\n{record}")

    # Reconstruct: trigger, roles, assets, corrections, actions. It also writes the prompt cache.
    rc = _call("reconstruct", "YOUR TASK:\n" + RECONSTRUCT_SYSTEM, base, RECONSTRUCT_SCHEMA, use_cache, usage, lock,
               model=models["reconstruct"])
    rc["trigger"]["alert"]["evidence"] = _valid(rc["trigger"]["alert"]["evidence"], known, w["problems"], "alert")
    for x in rc["trigger"]["signals"] + rc["roles"] + rc["contradictions"] + rc["actions"]:
        x["evidence"] = _valid(x["evidence"], known, w["problems"], "reconstruct")
    for sig in rc["trigger"]["signals"]:
        if re.search(r";|\band\b|,", re.sub(r"\([^)]*\)", "", sig["kpi"])):
            w["problems"].append(f"signal {sig['signal']}: the KPI looks like more than one: {sig['kpi']}")
    for a in rc["actions"]:
        a["blast_radius_evidence"] = _valid(a["blast_radius_evidence"], known, w["problems"], "action risk")
        if a["blast_radius"] and not a["blast_radius_evidence"]:
            w["problems"].append(f"action risk dropped: no entry states it: {a['blast_radius']}")
            a["blast_radius"] = ""
    for i, a in enumerate(rc["actions"], start=1):
        a["n"], a["at"] = i, _hms(a["at"])
    rc["actions"].sort(key=lambda a: a["at"])
    renumber = {a["n"]: i for i, a in enumerate(rc["actions"], start=1)}
    for a in rc["actions"]:
        a["n"] = renumber[a["n"]]
    record_texts = {"runbook": _squash(src["runbook"]),
                    "catalog": _squash(json.dumps(src["catalog"])) + " " + _squash(json.dumps(src["catalog"], indent=1))}
    kept = []
    for c in rc["contradictions"]:
        said = _squash(c["says"]).strip('"').strip()
        if said and said in record_texts.get(c["record"], ""):
            kept.append(c)
        else:
            w["problems"].append(f"correction dropped: the {c['record']} does not say \"{c['says']}\"")
    rc["contradictions"] = kept
    for r in rc["roles"]:
        unknown = [n for n in _names(r["name"]) if n.lower() not in names_in_record]
        if unknown:
            w["problems"].append(f"role {r['role']}: names not found in the record: {', '.join(unknown)}")
    w["recon"] = rc
    w["stage"] = "step 1"
    _save(w)

    actions_text = "\n".join(f"{a['n']}. {a['at']} {a['actor_role']} {a['actor_name']}: {a['verb']} {a['object']} "
                             f"-> {a['result']} ({', '.join(a['evidence'])})" for a in rc["actions"])

    # Check each runbook step, all six in parallel; each reads the cached record.
    from concurrent.futures import ThreadPoolExecutor
    w["stage"] = f"checking the {len(rb['steps'])} runbook steps"
    _save(w)

    def check(step: dict) -> dict:
        task = (f"YOUR TASK:\n{STEP_SYSTEM}\n\nTHE STEP TO CHECK: {step['n']}. {step['title']}. {step['text']}"
                f"\n\nWHAT WAS FAILING: {rc['failing']}\n\nTHE ACTION LOG:\n{actions_text}")
        # Only the step checks share a prefix (the reply format is part of it), so only they use the cache.
        r = _call(f"step{step['n']}", task, base, STEP_SCHEMA, use_cache, usage, lock, prompt_cache=True,
                  model=models["steps"])
        r["n"], r["title"], r["text"] = step["n"], step["title"], step["text"]
        with lock:
            r["evidence"] = _valid(r["evidence"], known, w["problems"], f"step {step['n']}")
            r["why_evidence"] = _valid(r["why_evidence"], known, w["problems"], f"step {step['n']} reason")
        r["actions"] = sorted({a for a in r["actions"] if 1 <= a <= len(rc["actions"])})
        r["at"] = _hms(r["at"]) or (rc["actions"][r["actions"][0] - 1]["at"] if r["actions"] else "")
        r["checks"] = []
        if r["verdict"] in NEEDS_EVIDENCE and not r["evidence"]:
            r["checks"].append("no evidence cited for an action the team is said to have taken")
        if r["why"] and not r["why_evidence"]:
            r["checks"].append("reason dropped: no cited entry states it")
            r["why"] = ""
        if r["verdict"] not in DEVIATIONS:
            r["deliberate"], r["condition"], r["required_approval"] = "not_a_deviation", "", ""
        if r["deliberate"] != "deliberate":
            r["condition"] = ""
        if r["condition"] and r["required_approval"]:
            # The approval has its own field: drop any clause of the condition that repeats it.
            ap = r["required_approval"].lower().split()[0]
            parts = [x.strip() for x in re.split(r"[;,]", r["condition"]) if ap not in x.lower() and "approv" not in x.lower()]
            r["condition"] = ", ".join(x for x in parts if x)
        if len((r.get("condition") or "").split()) > 15:
            r["checks"].append("condition is longer than a short phrase")
        with lock:
            w["steps"].append(r)
            w["steps"].sort(key=lambda x: x["n"])
            w["stage"] = f"checking the runbook steps ({len(w['steps'])} of {len(rb['steps'])} done)"
            _save(w)
        return r

    # The first check writes the cache; the rest then run in parallel and read it.
    check(rb["steps"][0])
    with ThreadPoolExecutor(max_workers=max(1, len(rb["steps"]) - 1)) as pool:
        list(pool.map(check, rb["steps"][1:]))
    settle(w, rc, items, src)
    w["stage"] = "outcome"
    _save(w)

    # Outcome.
    trig = json.dumps(rc["trigger"]["signals"], indent=1)
    out = _call("outcome", f"YOUR TASK:\n{OUTCOME_SYSTEM}\n\nTHE SIGNALS AT THE TRIGGER:\n{trig}\n\nTHE ACTION LOG:\n"
                f"{actions_text}", base, OUTCOME_SCHEMA, use_cache, usage, lock, model=models["outcome"])
    for x in out["signals_at_recovery"] + out["follow_ups"]:
        x["evidence"] = _valid(x["evidence"], known, w["problems"], "outcome")
    stated = [f for f in out["follow_ups"] if f["evidence"]]
    for f in out["follow_ups"]:
        if not f["evidence"]:
            w["problems"].append(f"follow-up dropped: no entry states it: {f['what']}")
    out["follow_ups"] = stated
    out["recovered_at"] = _hms(out["recovered_at"])
    imp = out["impact"]
    for x in imp["hurt"] + imp["spared"]:
        x["evidence"] = _valid(x["evidence"], known, w["problems"], "impact")
    imp["business_evidence"] = _valid(imp["business_evidence"], known, w["problems"], "impact")
    imp["hurt"] = [x for x in imp["hurt"] if x["evidence"]]
    imp["spared"] = [x for x in imp["spared"] if x["evidence"]]

    w["outcome"] = out
    w["status"], w["stage"], w["finished_at"] = "done", "done", now()
    w["seconds"] = round(time.monotonic() - t0, 1)
    w["calls"] = llm.cap_status()["calls"] - calls0
    w["usage_totals"] = usage_totals(usage)
    w["saved_to"] = save_output(annotated(w)) if not variant else None
    _save(w)
    return w


# ------------------------------------------------------------------ the output: seven sections

def _ev(ids: list[str], by_id: dict[str, dict]) -> list[dict]:
    return [{"id": i, "at": by_id[i]["at"][11:19], "source": by_id[i]["source"], "who": by_id[i]["who"],
             "text": by_id[i]["text"]} for i in ids if i in by_id]


def annotated(w: dict) -> dict:
    """The self-contained output of a walk (partial while it runs), in the seven agreed sections."""
    by_id = {e["id"]: e for e in w["entries"]}
    rc = w.get("recon") or {}
    actions = rc.get("actions", [])
    src_catalog = None
    try:
        src_catalog = incident_sources(w["incident"])["catalog"]
    except Exception:
        src_catalog = {}
    cat = _catalog_index(src_catalog)

    def act(a: dict) -> dict:
        risk = ({"risk": a["blast_radius"], "evidence": _ev(a.get("blast_radius_evidence", []), by_id)}
                if a.get("blast_radius") else None)
        return {"at": a["at"], "kind": a.get("kind", "change"), "blast_radius": risk,
                "actor": {"role": a["actor_role"], "name": a["actor_name"] or None},
                "verb": a["verb"], "object": a["object"], "result": a["result"], "evidence": _ev(a["evidence"], by_id)}

    def phase_of(at: str) -> str:
        for ph in w.get("phases", []):
            if at <= ph["until"]:
                return ph["type"]
        return "resolution"

    record_text = " ".join(f"{e['who']} {e['text']}" for e in w["entries"]).lower()

    generic = {"with", "that", "this", "from", "decided", "chose", "declined", "not", "payments", "payments-api",
               "payments-db", "service", "services", "database", "calling", "alert", "incident", "team",
               # verbs: a decision is matched to a step by what it is about, not by the action word
               "restart", "restarted", "raise", "raised", "roll", "rollback", "fail", "failover", "page", "paged",
               "kill", "killed", "end", "ended", "bump", "increase", "it", "size"}

    def _words(t: str) -> set[str]:
        return {x for x in re.findall(r"[a-z][a-z\-]{3,}", (t or "").lower())} - generic

    # A decision not to act that no step claimed goes to the runbook step whose text shares its subject.
    claimed = {n for r in w["steps"] for n in r["actions"]}
    for a in actions:
        if a["n"] in claimed or a.get("kind") != "no_action":
            continue
        subject = _words(f"{a['verb']} {a['object']}")
        # A decision not to act most likely concerns a step the team did not carry out as written.
        not_done = {"skipped", "done_differently", "not_applicable", "checked_not_needed"}
        ranked = sorted(w["steps"], key=lambda r: (-len(subject & _words(f"{r['title']} {r['text']}")),
                                                   r["verdict"] not in not_done))
        best = ranked[0] if ranked else None
        if best and subject & _words(f"{best['title']} {best['text']}"):
            best["actions"] = sorted(set(best["actions"]) | {a["n"]})

    # 4 and 5: steps in time order, actions beneath, new steps, untouched steps at the end.
    covered, steps = set(), []
    for r in w["steps"]:
        covered |= set(r["actions"])
        judgement = {"verdict": r["verdict"], "deliberate": r["deliberate"], "condition": r["condition"] or None,
                     "required_approval": r["required_approval"] or None,
                     "why": ({"text": r["why"], "quotes": _ev(r["why_evidence"], by_id)} if r["why"] else None)}
        steps.append({"label": f"step {r['n']}", "runbook_step": r["n"], "name": r["title"], "runbook_says": r["text"],
                      "at": r["at"] or None, "judgement": judgement,
                      "actions": [act(actions[n - 1]) for n in r["actions"]],
                      "corrections": [{"ci": c["ci"], "record": c["record"], "says": c["says"],
                                       "evidence_shows": c["evidence_shows"], "evidence": _ev(c["evidence"], by_id)}
                                      for c in rc.get("contradictions", []) if c["affects_step"] == r["n"]],
                      "evidence": _ev(r["evidence"], by_id), "checks": r["checks"]})
    if w.get("status") == "done":
        groups: dict[str, list] = {}
        for a in actions:
            if a["n"] in covered:
                continue
            if a.get("kind", "change") in ("change", "no_action"):
                steps.append({"label": "new", "runbook_step": None, "name": f"{a['verb']} {a['object']}".strip(),
                              "runbook_says": None, "at": a["at"], "judgement": None, "actions": [act(a)],
                              "corrections": [], "evidence": [], "checks": []})
            else:
                groups.setdefault(phase_of(a["at"]), []).append(a)
        for ph, acts in groups.items():
            span = acts[0]["at"][:5] + (f"–{acts[-1]['at'][:5]}" if acts[-1]["at"][:5] != acts[0]["at"][:5] else "")
            steps.append({"label": "investigation", "runbook_step": None, "name": f"Investigation, {span}",
                          "runbook_says": None, "at": acts[0]["at"], "judgement": None,
                          "actions": [act(a) for a in acts], "corrections": [], "evidence": [], "checks": []})
    touched = sorted([s for s in steps if s["at"]], key=lambda s: s["at"])
    untouched = [dict(s, not_used=True) for s in steps if not s["at"]]
    ordered = [dict(s, order=i) for i, s in enumerate(touched + untouched, start=1)]

    # 3: the asset registry: only assets the record names, with what the catalog records.
    names = [a["ci"] for a in rc.get("assets", [])]
    assets = []
    for a in rc.get("assets", []):
        tail = a["ci"].lower().split("-")[-1]
        if a["ci"].lower() not in record_text and not (len(tail) > 3 and re.search(rf"\b{re.escape(tail)}\b", record_text)):
            continue
        info = cat.get(a["ci"])
        assets.append({"ci": a["ci"], "type": info["type"] if info else a["type"],
                       "catalog_role": info["catalog_role"] if info else None,
                       "owner": info["owner"] if info else None, "in_catalog": bool(info)})
    for name, info in cat.items():
        if name not in names and name.lower() in record_text and any(name in x["object"] for x in actions):
            assets.append({"ci": name, "type": info["type"], "catalog_role": info["catalog_role"],
                           "owner": info["owner"], "in_catalog": True})

    out = w.get("outcome")
    fix_step = None
    if out and 1 <= out.get("fix_action", 0) <= len(actions):
        fix_step = next((f"step {s['order']} ({s['name']})"
                         for s in ordered if any(x["at"] == actions[out["fix_action"] - 1]["at"] and
                                                 x["verb"] == actions[out["fix_action"] - 1]["verb"]
                                                 for x in s["actions"])), None)
    trigger = rc.get("trigger")
    imp = (out or {}).get("impact")
    blast = None
    if imp:
        start = _hms(trigger["alert"]["at"]) if trigger else ""
        end = out["recovered_at"] if out else ""
        minutes = None
        if start and end:
            sh, sm, ss = (int(x) for x in start.split(":"))
            eh, em, es = (int(x) for x in end.split(":"))
            minutes = round(((eh * 3600 + em * 60 + es) - (sh * 3600 + sm * 60 + ss)) / 60)
        blast = {"hurt": [{"ci": x["ci"], "how": x["how"], "evidence": _ev(x["evidence"], by_id)} for x in imp["hurt"]],
                 "business": imp["business"] or "not in the record",
                 "business_evidence": _ev(imp["business_evidence"], by_id),
                 "duration": {"from": start or None, "to": end or None, "minutes": minutes},
                 "spared": [{"ci": x["ci"], "evidence": _ev(x["evidence"], by_id)} for x in imp["spared"]]}
    return {
        "format": 2,
        "incident": w["incident"], "title": w.get("title"),
        "runbook": {"title": w["runbook"]["title"], "version": w["runbook"]["version"]},
        "walked_by": w.get("models") or w.get("model"), "effort": w.get("effort"), "walked_at": w.get("finished_at") or w.get("started_at"),
        "status": "proposed" if w.get("status") == "done" else w.get("status"),
        "trigger": ({"alert": {**trigger["alert"], "at": _hms(trigger["alert"]["at"]),
                               "evidence": _ev(trigger["alert"]["evidence"], by_id)},
                     "signals": [{**s, "evidence": _ev(s["evidence"], by_id)} for s in trigger["signals"]],
                     "lead": trigger["lead"]} if trigger else None),
        "blast_radius": blast,
        "roles": [{"role": r["role"], "team": r["team"], "name": r["name"] or None, "identifier": "not available"}
                  for r in rc.get("roles", [])],
        "assets": assets,
        "steps": ordered,
        "outcome": ({"signals_at_recovery": [{**s, "evidence": _ev(s["evidence"], by_id)} for s in out["signals_at_recovery"]],
                     "fix_step": fix_step, "worked": out["worked"], "recovered_at": out["recovered_at"],
                     "recovery_minutes": out["recovery_minutes"], "disposition": out["disposition"],
                     "follow_ups": [{"what": f["what"], "owner_role": f["owner_role"], "ci": f["ci"],
                                     "evidence": _ev(f["evidence"], by_id)} for f in out["follow_ups"]]}
                    if out else None),
        "runbook_issues": [{"steps": [r["n"]], "issue": r["runbook_issue"], "evidence": _ev(r["evidence"], by_id)}
                           for r in w["steps"] if r.get("runbook_issue")],
        "corrections_unplaced": [{"ci": c["ci"], "record": c["record"], "says": c["says"],
                                  "evidence_shows": c["evidence_shows"], "evidence": _ev(c["evidence"], by_id)}
                                 for c in rc.get("contradictions", []) if not c["affects_step"]],
        "flags": [c for s in w["steps"] for c in (f"step {s['n']}: {x}" for x in s["checks"])] + w.get("problems", []),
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
