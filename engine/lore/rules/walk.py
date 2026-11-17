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

import yaml

from .. import config, llm
from ..seed import ts
from ..incidents import is_working
from ..store import get_store

OUTCOMES = ["followed", "followed_with_condition", "followed_late", "partially_followed", "checked_not_needed",
            "not_applicable", "done_unneeded", "undetermined", "skipped", "done_differently"]
DEVIATIONS = {"followed_with_condition", "followed_late", "partially_followed", "skipped", "done_differently",
              "done_unneeded"}
DELIBERATE = ["deliberate", "mistake", "unclear", "not_a_deviation"]
YES_NO = ["yes", "no", "not in the record"]
DISPOSITIONS = ["resolved", "mitigated", "self_healed", "monitoring_only", "ongoing"]
FORMAT = 4   # the output's format; a walk saved in another format is walked again (4: three runs combined)
RUNS = 3     # each incident is walked three times and the runs combined (DESIGN.md, "The virtual runbook")
NEEDS_EVIDENCE = {"followed", "followed_with_condition", "followed_late", "partially_followed", "done_differently",
                  "done_unneeded"}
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
# DESIGN.md, "The agents never see the answer key": the walk reads incident data only, through this loader.
# It never opens decisions.json (the harness's decision points, expected actions and judge's notes) and keeps
# only the incident's id, title, times and service from meta.json (not its summary).
INCIDENT_FILES = ("meta.json", "alert.json", "timeline.json", "chat.jsonl", "telemetry.json", "runbook.md",
                  "catalog.json")
META_FIELDS = ("id", "title", "start", "end", "service")


def record_sources(incident_id: str, store: Any = None) -> dict[str, Any]:
    """Everything the walk may read about one incident: incident data, nothing about how it was made."""
    store = store or get_store()
    meta = store.read_json(incident_id, "meta.json")
    return {
        "meta": {k: meta.get(k) for k in META_FIELDS},
        "working": is_working(incident_id),   # a gate only; never shown to the model
        "alert": store.read_json(incident_id, "alert.json"),
        "timeline": store.read_json(incident_id, "timeline.json"),
        "chat": store.read_jsonl(incident_id, "chat.jsonl"),
        "telemetry": store.read_json(incident_id, "telemetry.json"),
        "runbook": store.read_text(incident_id, "runbook.md"),
        "catalog": store.read_json(incident_id, "catalog.json"),
    }


def entries(src: dict[str, Any]) -> list[dict]:
    items = [{"at": src["alert"]["at"], "source": "alert", "who": src["alert"].get("source", ""),
              "text": f"{src['alert']['title']}. {src['alert']['details']}"}]
    items += [{"at": e["at"], "source": "timeline", "who": "", "text": e["text"]} for e in src["timeline"]]
    items += [{"at": e["at"], "source": "chat", "who": f"{e['author']} ({e['role']})", "text": e["text"]}
              for e in src["chat"]]
    for name, rows in src["telemetry"].items():
        items += [{"at": e["at"], "source": "telemetry", "who": name, "text": e["text"]} for e in rows]
    items.sort(key=lambda e: (ts(e["at"]), ["alert", "timeline", "telemetry", "chat"].index(e["source"])))
    for i, e in enumerate(items, start=1):
        e["id"] = f"E-{i:03d}"
    return items


def walk_input(src: dict[str, Any]) -> tuple[dict, list[dict], str]:
    """The runbook steps, the numbered record entries, and the text every call of the walk reads first."""
    rb = runbook_steps(src["runbook"])
    items = entries(src)
    rb_text = "\n".join(f"{s['n']}. {s['title']}. {s['text']}" for s in rb["steps"])
    base = (f"RUNBOOK ({rb['version']}):\n{rb_text}\n\nSERVICE CATALOG:\n{json.dumps(src['catalog'], indent=1)}\n\n"
            f"THE RECORD OF {src['meta']['id']} ({src['meta']['title']}):\n{stream_text(items)}")
    return rb, items, base


def stream_text(items: list[dict]) -> str:
    return "\n".join(f"{e['id']} {e['at'][11:19]} [{e['source']}]{' ' + e['who'] + ':' if e['who'] else ''} {e['text']}"
                     for e in items)


# ------------------------------------------------------------------ model calls

IDS = {"type": "array", "items": {"type": "string"}}

# One system instruction shared by every call of a walk. The reply format is also part of the cached
# prefix, so only calls with the same format (the six step checks) can share the cache.

# List prices per million tokens: input, cache write (1.25x input, 5-minute cache), cache read, output. From the
# Claude API reference dated 2026-11-03; actual billing may differ. Haiku 5.5 is billed at 5x for prompts
# over 100K tokens, which no walk call reaches.
PRICES_BY_MODEL = {
    "claude-opus-5-5": {"input": 4.00, "cache_write": 5.00, "cache_read": 0.20, "output": 20.00},
    "claude-sonnet-5-5": {"input": 2.00, "cache_write": 2.50, "cache_read": 0.10, "output": 10.00},
    "claude-haiku-5-5": {"input": 0.10, "cache_write": 0.125, "cache_read": 0.01, "output": 0.50},
}
PRICES = PRICES_BY_MODEL["claude-opus-5-5"]


DEFAULT_MODELS = {"reconstruct": "claude-haiku-5-5", "steps": "claude-haiku-5-5", "outcome": "claude-haiku-5-5"}


def models_for(variant: str | None) -> dict[str, str]:
    """Which model runs each part of a walk. Decided: Haiku 5.5 for every call, three runs per incident
    (DESIGN.md, "Which model does what"). Overridable with LORE_WALK_MODEL_RECONSTRUCT,
    LORE_WALK_MODEL_STEPS and LORE_WALK_MODEL_OUTCOME. Variants exist for side-by-side tests."""
    if variant == "opus":
        m = "claude-opus-5-5"
        return {"reconstruct": m, "steps": m, "outcome": m}
    if variant == "sonnet":
        return {"reconstruct": "claude-sonnet-5-5", "steps": "claude-sonnet-5-5", "outcome": "claude-sonnet-5-5"}
    return {k: config.env(f"LORE_WALK_MODEL_{k.upper()}", v) for k, v in DEFAULT_MODELS.items()}
# ------------------------------------------------------------------ prompts and the team's lists
# DESIGN.md, "Where the prompts and the team's lists live": the prompts are Markdown files, read fresh for
# every walk (no restart after editing one); the team's lists are data in seed/team.yaml.
PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts" / "walk"
PROMPT_NAMES = ("common", "reconstruct", "step", "outcome")
TEAM = yaml.safe_load((config.SEED_DIR / "team.yaml").read_text())
SIGNALS, ROLES, ASSET_TYPES = TEAM["signals"], TEAM["roles"], TEAM["asset_types"]
_PLACEHOLDERS = {"signals": ", ".join(SIGNALS), "roles": ", ".join(ROLES), "asset_types": ", ".join(ASSET_TYPES)}


def prompt_text(name: str) -> str:
    """One prompt as written in its file, placeholders unfilled."""
    return (PROMPTS_DIR / f"{name}.md").read_text().rstrip("\n")


def prompt(name: str) -> str:
    """One prompt with the team's lists filled in. An unknown placeholder raises."""
    return re.sub(r"\{(\w+)\}", lambda m: _PLACEHOLDERS[m.group(1)], prompt_text(name))


def prompt_hashes() -> dict[str, str]:
    """A short hash of each prompt file, saved with every walk."""
    return {n: llm.stable_hash(prompt_text(n))[:8] for n in PROMPT_NAMES}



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
                                  "type": {"type": "string", "enum": ASSET_TYPES}}}},
        "contradictions": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                           "required": ["record", "ci", "says", "evidence_shows", "affects_step", "evidence"],
                           "properties": {"record": {"type": "string", "enum": ["catalog", "runbook"]},
                                          "ci": {"type": "string"}, "says": {"type": "string"},
                                          "evidence_shows": {"type": "string"},
                                          "affects_step": {"type": "integer"}, "evidence": IDS}}},
        "actions": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                    "required": ["at", "kind", "actor_role", "actor_name", "verb", "object", "result", "step",
                                 "blast_radius", "blast_radius_evidence", "evidence"],
                    "properties": {"at": {"type": "string", "description": "HH:MM:SS"},
                                   "kind": {"type": "string", "enum": ["change", "no_action", "check", "housekeeping"]},
                                   "actor_role": {"type": "string", "enum": ROLES},
                                   "actor_name": {"type": "string"}, "verb": {"type": "string"},
                                   "object": {"type": "string"}, "result": {"type": "string"},
                                   "step": {"type": "integer"},
                                   "blast_radius": {"type": "string"}, "blast_radius_evidence": IDS,
                                   "evidence": IDS}}},
        "failing": {"type": "string"},
    },
}


# The step check reports facts; code decides the verdict from them (decide_verdict).
GATES = ["approval", "wait", "hold", "time_window", "none"]
STEP_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["parts", "late_ids", "gate", "reason_ids", "mistake_ids", "why", "condition", "required_approval",
                 "runbook_issue", "not_here", "belongs_here", "evidence"],
    "properties": {
        "parts": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                  "required": ["part", "condition", "checked", "action", "evidence"],
                  "properties": {"part": {"type": "string"},
                                 "condition": {"type": "string", "enum": ["held", "did_not_hold", "unknown", "none"]},
                                 "checked": {"type": "string", "enum": ["yes", "no"]},
                                 "action": {"type": "string", "enum": ["full", "part", "not_done", "differently"]},
                                 "evidence": IDS}}},
        "late_ids": IDS, "gate": {"type": "string", "enum": GATES},
        "reason_ids": IDS, "mistake_ids": IDS, "why": {"type": "string"},
        "condition": {"type": "string"}, "required_approval": {"type": "string"},
        "runbook_issue": {"type": "string"},
        "not_here": {"type": "array", "items": {"type": "integer"}},
        "belongs_here": {"type": "array", "items": {"type": "integer"}},
        "evidence": IDS,
    },
}
DONE = {"followed", "followed_with_condition", "followed_late", "partially_followed"}


def part_verdict(p: dict, late: bool, gated: bool) -> str:
    """The verdict for one part of a step, from its facts (DESIGN.md, the step table's Outcome row)."""
    cond, act = p["condition"], p["action"]
    done = act in ("full", "part")
    if cond == "did_not_hold":
        if done:
            return "done_unneeded"
        return "checked_not_needed" if p["checked"] == "yes" else "not_applicable"
    if cond == "unknown" and act == "not_done":
        return "undetermined"
    if act == "full":
        return "followed_late" if late else "followed_with_condition" if gated else "followed"
    if act == "part":
        return "partially_followed"
    if act == "differently":
        return "done_differently"
    return "skipped"


def decide_verdict(parts: list[dict], late: bool, gated: bool) -> str:
    """The step's verdict from its parts: the parts that held decide it; if none held, how they failed to."""
    if not parts:
        return "undetermined"
    verdicts = [part_verdict(p, late, gated) for p in parts]
    held = [v for p, v in zip(parts, verdicts)
            if p["condition"] in ("held", "none") or (p["condition"] == "unknown" and v != "undetermined")]
    if not held:
        return next((v for v in ("done_unneeded", "checked_not_needed", "undetermined") if v in verdicts),
                    "not_applicable")
    if len(set(held)) == 1:
        return held[0]
    if any(v in DONE for v in held) and any(v not in DONE for v in held):
        return "partially_followed"
    return held[0]


OUTCOME_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["impact", "signals_at_recovery", "fix_actions", "failed_attempts", "fixed_by", "worked",
                 "recovered_at", "recovered_evidence", "alert_cleared_at", "declared_resolved_at", "disposition",
                 "disposition_evidence", "follow_ups"],
    "properties": {
        "impact": {"type": "object", "additionalProperties": False,
                   "required": ["hurt", "business", "business_evidence", "spared"],
                   "properties": {
                       "hurt": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                "required": ["ci", "how", "breached", "evidence"],
                                "properties": {"ci": {"type": "string"}, "how": {"type": "string"},
                                               "breached": {"type": "string", "enum": YES_NO}, "evidence": IDS}}},
                       "business": {"type": "string"}, "business_evidence": IDS,
                       "spared": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                  "required": ["ci", "evidence"],
                                  "properties": {"ci": {"type": "string"}, "evidence": IDS}}}}},

        "signals_at_recovery": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                "required": ["signal", "kpi", "ci", "value", "at", "evidence"],
                                "properties": {"signal": {"type": "string", "enum": SIGNALS}, "kpi": {"type": "string"},
                                               "ci": {"type": "string"}, "value": {"type": "string"},
                                               "at": {"type": "string"}, "evidence": IDS}}},
        "fix_actions": {"type": "array", "items": {"type": "integer"}},
        "failed_attempts": {"type": "array", "items": {"type": "integer"}},
        "fixed_by": {"type": "string"}, "worked": {"type": "string", "enum": YES_NO},
        "recovered_at": {"type": "string"}, "recovered_evidence": IDS, "alert_cleared_at": {"type": "string"},
        "declared_resolved_at": {"type": "string"},
        "disposition": {"type": "string", "enum": DISPOSITIONS}, "disposition_evidence": IDS,
        "follow_ups": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                       "required": ["what", "owner", "ci", "evidence"],
                       "properties": {"what": {"type": "string"}, "owner": {"type": "string"},
                                      "ci": {"type": "string"}, "evidence": IDS}}},
    },
}


def _call(kind: str, task: str, base: str, schema: dict, use_cache: bool, usage: list, lock,
          prompt_cache: bool = False, model: str | None = None) -> dict:
    """One call: the shared record (cached) first, then this call's task. Records its usage."""
    model = model or config.extractor_model()
    key = llm.stable_hash({"v": 4, "kind": kind, "model": model, "effort": effort(), "system": prompt("common"),
                           "base": base, "task": task})
    hit = llm.cache_get("walk", key) if use_cache else None
    if hit:
        llm.note_cache_hit()
        with lock:
            usage.append({"kind": kind, "model": model, "from_reply_cache": True, "input": 0, "cache_write": 0,
                          "cache_read": 0, "output": 0, "seconds": 0})
        return hit
    # Haiku thinks at length: its reconstruct pass alone can use 16,000 tokens. The call streams, so a high cap
    # is safe; the cost is only what is written.
    out, u = llm.json_call_cached(prompt("common"), base, task, schema, max_tokens=64000, effort=effort(), model=model,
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


def _minutes(start: str, end: str) -> int | None:
    """Whole minutes between two clock times, across midnight (the walk uses clock times throughout)."""
    a, b = _hms(start), _hms(end)
    if not a or not b:
        return None
    diff = _secs(b) - _secs(a)
    return round((diff + 86400 if diff < 0 else diff) / 60)


def path(incident_id: str, variant: str | None = None, run: int | None = None) -> Path:
    if run:
        return walks_dir() / "runs" / f"{incident_id}.{run}.json"
    return walks_dir() / (f"{incident_id}.json" if not variant else f"variants/{incident_id}.{variant}.json")


def load(incident_id: str, variant: str | None = None, run: int | None = None) -> dict | None:
    p = path(incident_id, variant, run)
    return json.loads(p.read_text()) if p.exists() else None


def _save(w: dict) -> None:
    target = path(w["incident"], w.get("variant"), w.get("run"))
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

def _secs(t: str) -> int | None:
    m = re.match(r"(\d{2}):(\d{2}):(\d{2})", t or "")
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3)) if m else None


def settle(w: dict, rc: dict) -> None:
    """Rules the model is not trusted with, applied after the step checks (each action already sits under the
    one step the reconstruct pass named): a step that did not apply keeps only its checks; a step that changed
    nothing was skipped, not done differently."""
    actions = {a["n"]: a for a in rc["actions"]}
    steps = w["steps"]
    # 2. A step that did not apply keeps only its checks.
    for r in steps:
        if r["verdict"] in ("not_applicable", "checked_not_needed", "undetermined"):
            kept = [n for n in r["actions"] if actions[n].get("kind") == "check"]
            if len(kept) != len(r["actions"]):
                r["checks"].append("actions that change something were moved out: this step did not apply")
            r["actions"] = kept
    # A step's time, once ownership is settled: when the team acted on it (its earliest change or decision not
    # to act), else its earliest check; a step nobody needed to check has no time.
    for r in steps:
        acted = [actions[n]["at"] for n in r["actions"] if actions[n].get("kind") in ("change", "no_action")]
        checked = [actions[n]["at"] for n in r["actions"]]
        if acted or checked:
            r["at"] = min(acted or checked)
        elif r["verdict"] in ("not_applicable", "undetermined"):
            r["at"] = ""
    # 4. "Done differently" means a different action was taken: a step whose owned actions change nothing
    #    (only decisions not to act, and checks) was skipped.
    for r in steps:
        if r["verdict"] == "done_differently" and r["actions"] and \
                not any(actions[n].get("kind") == "change" for n in r["actions"]):
            r["verdict"] = "skipped"
            r["checks"].append("set to skipped by code: no different action was taken")
    # 6. A step followed with an added condition shows the runbook is missing that condition.
    for r in steps:
        if r["verdict"] == "followed_with_condition" and not r.get("runbook_issue"):
            what = r.get("condition") or (f"approval from {r['required_approval']}" if r.get("required_approval") else "")
            r["runbook_issue"] = ("The runbook does not have the condition the team applied" +
                                  (f": {what}." if what else "."))
            r["checks"].append("runbook issue set by code from the verdict")


# ------------------------------------------------------------------ the walk

def owner_from_register(owner: str, rows: list[tuple[str, str]]) -> str:
    """An owner as "role (name)" when it names exactly one register row (by name, or by a role only one row
    has); otherwise as given (a team, or "not in the record")."""
    text = (owner or "").strip()
    low = text.lower()
    by_name = [(r, n) for r, n in rows if n and re.search(rf"\b{re.escape(n.lower())}\b", low)]
    if len(by_name) == 1:
        return f"{by_name[0][0]} ({by_name[0][1]})"
    by_role = [(r, n) for r, n in rows if r and r.lower() == low.split(" (")[0]]
    if len(by_role) == 1:
        r, n = by_role[0]
        return f"{r} ({n})" if n else r
    return text or "not in the record"


def walk(incident_id: str, use_cache: bool = True, variant: str | None = None, run: int | None = None) -> dict:
    """A walk. With a variant (e.g. "cheap") it uses that variant's models and is kept apart: saved under
    walks/variants/ on the VM only, never to the lake, and never over the real walk. With a run number it is
    one of the incident's three runs (walk_runs), saved under walks/runs/ and combined there."""
    models = models_for(variant)
    src = record_sources(incident_id)
    if not src["working"]:
        raise RuntimeError(f"{incident_id} is held back; walks read only the working set")
    rb, items, base = walk_input(src)
    known = {e["id"] for e in items}
    names_in_record = _squash(" ".join(f"{e['who']} {e['text']}" for e in items)).lower()
    w = {"format": FORMAT, "variant": variant, "run": run, "models": models, "incident": incident_id, "title": src["meta"]["title"], "model": config.extractor_model(),
         "live": not use_cache, "effort": effort(), "prompts": prompt_hashes(), "started_at": now(), "finished_at": None, "status": "running",
         "stage": "reconstructing", "runbook": rb, "entries": items, "recon": None, "steps": [], "outcome": None,
         "problems": [], "calls": 0, "seconds": None}
    _save(w)
    t0, calls0 = time.monotonic(), llm.cap_status()["calls"]
    import threading
    lock = threading.Lock()
    usage: list = []
    w["usage"] = usage

    # Reconstruct: trigger, roles, assets, corrections, actions. It also writes the prompt cache.
    rc = _call("reconstruct", "YOUR TASK:\n" + prompt("reconstruct"), base, RECONSTRUCT_SCHEMA, use_cache, usage, lock,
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

    actions_text = "\n".join(f"{a['n']}. {a['at']} [{a.get('kind', 'change')}] {a['actor_role']} {a['actor_name']}: {a['verb']} {a['object']} "
                             f"-> {a['result']} ({', '.join(a['evidence'])})" for a in rc["actions"])

    # Check each runbook step, all six in parallel; each reads the cached record.
    from concurrent.futures import ThreadPoolExecutor
    w["stage"] = f"checking the {len(rb['steps'])} runbook steps"
    _save(w)

    step_prompt = prompt("step")
    contradictions_text = "\n".join(
        f"- the {c['record']} says \"{c['says']}\" about {c['ci']}; the evidence shows {c['evidence_shows']}"
        f" (affects step {c['affects_step']}; {', '.join(c['evidence'])})" for c in rc["contradictions"]) or "none"

    def check(step: dict) -> dict:
        placed = [a["n"] for a in rc["actions"] if a.get("step") == step["n"] and a.get("kind") != "housekeeping"]
        task = (f"YOUR TASK:\n{step_prompt}\n\nTHE STEP TO CHECK: {step['n']}. {step['title']}. {step['text']}"
                f"\n\nTHE ACTIONS PLACED UNDER THIS STEP: {', '.join(map(str, placed)) or 'none'}"
                f"\n\nWHAT WAS FAILING: {rc['failing']}\n\nCONTRADICTIONS:\n{contradictions_text}"
                f"\n\nTHE ACTION LOG:\n{actions_text}")
        # Only the step checks share a prefix (the reply format is part of it), so only they use the cache.
        r = _call(f"step{step['n']}", task, base, STEP_SCHEMA, use_cache, usage, lock, prompt_cache=True,
                  model=models["steps"])
        r["n"], r["title"], r["text"] = step["n"], step["title"], step["text"]
        where = f"step {step['n']}"
        with lock:
            r["evidence"] = _valid(r["evidence"], known, w["problems"], where)
            for k in ("late_ids", "reason_ids", "mistake_ids"):
                r[k] = _valid(r[k], known, w["problems"], f"{where} {k}")
            for part in r["parts"]:
                part["evidence"] = _valid(part["evidence"], known, w["problems"], f"{where} part")
        r["actions"] = placed
        r["checks"] = []
        # Code decides the verdict from the facts.
        r["verdict"] = decide_verdict(r["parts"], bool(r["late_ids"]), r["gate"] != "none")
        if r["verdict"] in DEVIATIONS:
            r["deliberate"] = "mistake" if r["mistake_ids"] else "deliberate" if r["reason_ids"] else "unclear"
        else:
            r["deliberate"] = "not_a_deviation"
        r["why_evidence"] = r["mistake_ids"] or r["reason_ids"] if r["deliberate"] in ("deliberate", "mistake") else []
        if r["deliberate"] not in ("deliberate", "mistake"):
            r["why"] = ""
        elif not r["why"]:
            r["checks"].append("no reason given in words, though entries give one")
        # The condition is a state the team waited out or worked around, for a deliberate deviation only.
        cond = (r.get("condition") or "").strip()
        if r["deliberate"] != "deliberate":
            cond = ""
        elif cond and not re.match(r"(while|until|during)\b", cond, re.I):
            r["checks"].append(f"condition dropped: not a state (while, until, during): {cond}")
            cond = ""
        r["condition"] = cond
        if r["verdict"] in NEEDS_EVIDENCE and not r["evidence"]:
            r["checks"].append("no evidence cited for an action the team is said to have taken")
        for n in r["not_here"]:
            if n in placed:
                r["checks"].append(f"action {n} may not belong under this step")
        for n in r["belongs_here"]:
            if n not in placed and 1 <= n <= len(rc["actions"]):
                r["checks"].append(f"action {n} may belong under this step")
        # The step's time, set by code: its earliest action (settle), else its earliest cited entry.
        cited = [e["at"][11:19] for e in items if e["id"] in set(r["evidence"]) | {i for p in r["parts"] for i in p["evidence"]}]
        r["at"] = min(cited) if cited and r["verdict"] not in ("not_applicable", "undetermined") else ""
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
    settle(w, rc)
    w["stage"] = "outcome"
    _save(w)

    # Outcome.
    trig = json.dumps(rc["trigger"]["signals"], indent=1)
    register = "\n".join(f"- {r['role']}: {r['name'] or 'no name'} ({r['team']})" for r in rc["roles"]) or "none"
    asset_list = "\n".join(f"- {a['ci']} ({a['type']})" for a in rc["assets"]) or "none"
    verdicts = "\n".join(f"- step {r['n']} ({r['title']}): {r['verdict']}" for r in w["steps"])
    out = _call("outcome", f"YOUR TASK:\n{prompt('outcome')}\n\nTHE SIGNALS AT THE TRIGGER:\n{trig}"
                f"\n\nTHE ROLE REGISTER:\n{register}\n\nTHE ASSETS:\n{asset_list}"
                f"\n\nTHE STEP VERDICTS (context only):\n{verdicts}\n\nTHE ACTION LOG:\n{actions_text}",
                base, OUTCOME_SCHEMA, use_cache, usage, lock, model=models["outcome"])
    for x in out["signals_at_recovery"] + out["follow_ups"]:
        x["evidence"] = _valid(x["evidence"], known, w["problems"], "outcome")
    stated = [f for f in out["follow_ups"] if f["evidence"]]
    for f in out["follow_ups"]:
        if not f["evidence"]:
            w["problems"].append(f"follow-up dropped: no entry states it: {f['what']}")
    out["follow_ups"] = stated
    for k in ("recovered_at", "alert_cleared_at", "declared_resolved_at"):
        out[k] = _hms(out[k])
    for k in ("recovered_evidence", "disposition_evidence"):
        out[k] = _valid(out[k], known, w["problems"], k.replace("_", " "))
    if not out["disposition_evidence"]:
        w["problems"].append(f"disposition {out['disposition']}: no entry cited for it")
    # Follow-up owners, matched to the register and written as "role (name)".
    rows = [(r["role"], r["name"]) for r in rc["roles"]]
    for f in out["follow_ups"]:
        f["owner"] = owner_from_register(f["owner"], rows)
    for k in ("fix_actions", "failed_attempts"):
        out[k] = sorted({n for n in out[k] if 1 <= n <= len(rc["actions"])})
    # The minutes are computed by code, from the trigger to recovery.
    out["recovery_minutes"] = _minutes(rc["trigger"]["alert"]["at"], out["recovered_at"])
    imp = out["impact"]
    for x in imp["hurt"] + imp["spared"]:
        x["evidence"] = _valid(x["evidence"], known, w["problems"], "impact")
    imp["business_evidence"] = _valid(imp["business_evidence"], known, w["problems"], "impact")
    imp["hurt"] = [x for x in imp["hurt"] if x["evidence"]]
    # Spared means the record shows the asset checked and normal: a cited entry must name it.
    def norm(t: str) -> str:   # case and separators only: "reporting_job" names reporting-job
        return re.sub(r"[-_\s]+", " ", t.lower())

    texts = {e["id"]: norm(f"{e['who']} {e['text']}") for e in items}   # a telemetry entry's author is its asset
    kept = []
    for x in imp["spared"]:
        if any(norm(x["ci"]) in texts.get(i, "") for i in x["evidence"]):
            kept.append(x)
        else:
            w["problems"].append(f"spared asset dropped: no cited entry names it: {x['ci']}")
    imp["spared"] = kept

    w["outcome"] = out
    w["status"], w["stage"], w["finished_at"] = "done", "done", now()
    w["seconds"] = round(time.monotonic() - t0, 1)
    w["calls"] = llm.cap_status()["calls"] - calls0
    w["usage_totals"] = usage_totals(usage)
    w["saved_to"] = save_output(annotated(w)) if not variant and not run else None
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
        src_catalog = record_sources(w["incident"])["catalog"]
    except Exception:
        src_catalog = {}
    cat = _catalog_index(src_catalog)

    def act(a: dict) -> dict:
        risk = ({"risk": a["blast_radius"], "evidence": _ev(a.get("blast_radius_evidence", []), by_id)}
                if a.get("blast_radius") else None)
        return {"at": a["at"], "kind": a.get("kind", "change"), "blast_radius": risk,
                "actor": {"role": a["actor_role"], "name": a["actor_name"] or None},
                "verb": a["verb"], "object": a["object"], "result": a["result"], "evidence": _ev(a["evidence"], by_id)}

    # A phase runs up to each of the team's own actions that change something or decide not to.
    bounds = sorted(a["at"] for a in actions if a.get("kind", "change") in ("change", "no_action"))

    def phase_of(at: str) -> str:
        return str(next((i for i, b in enumerate(bounds) if at <= b), len(bounds)))

    record_text = " ".join(f"{e['who']} {e['text']}" for e in w["entries"]).lower()

    # 4 and 5: steps in time order, actions beneath, new steps, untouched steps at the end.
    covered, steps = set(), []
    for r in w["steps"]:
        covered |= set(r["actions"])
        judgement = {"verdict": r["verdict"], "deliberate": r["deliberate"], "condition": r["condition"] or None,
                     "required_approval": r["required_approval"] or None,
                     "why": ({"text": r["why"], "quotes": _ev(r["why_evidence"], by_id)} if r["why"] else None),
                     # The facts the step check reported, from which code decided the verdict.
                     "facts": ({"parts": [{k: p[k] for k in ("part", "condition", "checked", "action")}
                                          for p in r["parts"]],
                                "gate": r["gate"], "late": bool(r.get("late_ids"))} if "parts" in r else None)}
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

    def step_of(n: int) -> str | None:
        a = actions[n - 1]
        return next((f"step {s['order']} ({s['name']})" for s in ordered
                     if any(x["at"] == a["at"] and x["verb"] == a["verb"] for x in s["actions"])), None)

    fix_steps = list(dict.fromkeys(x for x in (step_of(n) for n in (out or {}).get("fix_actions", [])) if x))
    failed = [{"at": actions[n - 1]["at"], "action": f"{actions[n - 1]['verb']} {actions[n - 1]['object']}",
               "step": step_of(n)} for n in (out or {}).get("failed_attempts", [])]
    trigger = rc.get("trigger")
    imp = (out or {}).get("impact")
    blast = None
    if imp:
        start = _hms(trigger["alert"]["at"]) if trigger else ""
        end = out["recovered_at"] if out else ""
        minutes = _minutes(start, end)
        blast = {"hurt": [{"ci": x["ci"], "how": x["how"], "breached": x.get("breached"),
                           "evidence": _ev(x["evidence"], by_id)} for x in imp["hurt"]],
                 "business": imp["business"] or "not in the record",
                 "business_evidence": _ev(imp["business_evidence"], by_id),
                 "duration": {"from": start or None, "to": end or None, "minutes": minutes},
                 "spared": [{"ci": x["ci"], "evidence": _ev(x["evidence"], by_id)} for x in imp["spared"]]}
    return {
        "format": FORMAT,
        "incident": w["incident"], "title": w.get("title"),
        "runbook": {"title": w["runbook"]["title"], "version": w["runbook"]["version"]},
        "walked_by": w.get("models") or w.get("model"), "effort": w.get("effort"), "prompts": w.get("prompts"), "walked_at": w.get("finished_at") or w.get("started_at"),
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
                     "fix_steps": fix_steps, "failed_attempts": failed, "fixed_by": out.get("fixed_by") or None,
                     "worked": out["worked"], "recovered_at": out["recovered_at"],
                     "alert_cleared_at": out.get("alert_cleared_at") or None,
                     "declared_resolved_at": out.get("declared_resolved_at") or None,
                     "recovery_minutes": out["recovery_minutes"], "disposition": out["disposition"],
                     "recovered_evidence": _ev(out.get("recovered_evidence", []), by_id),
                     "disposition_evidence": _ev(out.get("disposition_evidence", []), by_id),
                     "follow_ups": [{"what": f["what"], "owner": f["owner"], "ci": f["ci"],
                                     "evidence": _ev(f["evidence"], by_id)} for f in out["follow_ups"]]}
                    if out else None),
        "runbook_issues": [{"steps": [r["n"]], "issue": r["runbook_issue"], "evidence": _ev(r["evidence"], by_id)}
                           for r in w["steps"] if r.get("runbook_issue")],
        "corrections_unplaced": [{"ci": c["ci"], "record": c["record"], "says": c["says"],
                                  "evidence_shows": c["evidence_shows"], "evidence": _ev(c["evidence"], by_id)}
                                 for c in rc.get("contradictions", []) if not c["affects_step"]],
        "flags": [c for s in w["steps"] for c in (f"step {s['n']}: {x}" for x in s["checks"])] + w.get("problems", []),
    }


# ------------------------------------------------------------------ three runs per incident, combined by code
# DESIGN.md, "The virtual runbook", point 1: each incident is walked three times; where two of the three runs
# agree, that answer is kept; where all three differ, the step is marked uncertain. Actions and steps the
# runbook does not have are matched across runs by the record entries they cite (code numbers the record,
# so the entry ids are the same in every run).

def _majority(values: list, n: int):
    """The value more than half of the n runs gave, else None."""
    from collections import Counter
    counted = Counter(v for v in values if v is not None)
    if not counted:
        return None
    v, c = counted.most_common(1)[0]
    return v if c * 2 > n else None


def _action_ids(step: dict) -> set[str]:
    return {e["id"] for a in step.get("actions", []) for e in a.get("evidence", [])}


def _relabel(label: str | None, by_name: dict[str, int]) -> str | None:
    """'step 3 (Escalation)' as numbered in one run -> the same step as numbered in the combined walk."""
    if not label:
        return label
    m = re.match(r"step \d+ \((.*)\)$", label)
    name = m.group(1) if m else label
    return f"step {by_name[name]} ({name})" if name in by_name else name


def merge_runs(outs: list[dict]) -> dict:
    """Combine the runs' outputs (annotated()) into the incident's walk, in the same shape, with agreement."""
    n = len(outs)
    per = [{s["runbook_step"]: s for s in o["steps"] if s["runbook_step"]} for o in outs]
    nums = sorted({k for p in per for k in p})
    votes = {}
    for k in nums:
        vs = [(p[k]["judgement"] or {}).get("verdict") if k in p and p[k].get("judgement") else None for p in per]
        votes[k] = (_majority(vs, n), vs)
    # The base run (trigger, roles, assets, blast radius, unplaced checks) agrees with the most majorities.
    score = [sum(1 for m, vs in votes.values() if m and vs[i] == m) for i in range(n)]
    base = max(range(n), key=lambda i: (score[i], -i))
    run_actions = [[{e["id"] for e in a.get("evidence", [])} for s in o["steps"] for a in s["actions"]] for o in outs]

    def seen_in(a: dict) -> int | None:
        ids = {e["id"] for e in a.get("evidence", [])}
        if not ids:
            return None
        return sum(1 for acts in run_actions if any(ids & x for x in acts))

    steps, rep_of = [], {}
    for k in nums:
        m, vs = votes[k]
        rep = vs.index(m) if m else base
        if k not in per[rep]:
            rep = next(i for i in range(n) if k in per[i])
        rep_of[k] = rep
        s = dict(per[rep][k])
        s["agreement"] = {"runs": n, "verdicts": vs, "agreed": vs.count(m) if m else 0, "from_run": rep + 1}
        s["uncertain"] = m is None and n > 1
        s["actions"] = [dict(a, seen_in=seen_in(a)) for a in s["actions"]]
        steps.append(s)
    shown = set().union(*[_action_ids(s) for s in steps]) if steps else set()

    # Steps the runbook does not have: matched across runs by shared entries; base run first.
    clusters: list[dict] = []
    for i in [base] + [j for j in range(n) if j != base]:
        for s in outs[i]["steps"]:
            if s["label"] != "new":
                continue
            ids = _action_ids(s)
            match = next((c for c in clusters if ids and ids & c["ids"]), None)
            if match:
                match["runs"].add(i)
                match["ids"] |= ids
            elif not (ids & shown):
                clusters.append({"step": s, "ids": set(ids), "runs": {i}})
    for c in clusters:
        found = len(c["runs"])
        s = dict(c["step"], actions=[dict(a, seen_in=seen_in(a)) for a in c["step"]["actions"]])
        s["agreement"] = {"runs": n, "found_in": found}
        s["uncertain"] = found * 2 <= n
        steps.append(s)
        shown |= c["ids"]
    # Checks outside any step: from the base run, less anything already shown.
    for s in outs[base]["steps"]:
        if s["label"] != "investigation":
            continue
        acts = [dict(a, seen_in=seen_in(a)) for a in s["actions"] if not ({e["id"] for e in a["evidence"]} & shown)]
        if acts:
            steps.append(dict(s, actions=acts, agreement={"runs": n, "from_run": base + 1}, uncertain=False))

    touched = sorted([s for s in steps if s.get("at") and not s.get("not_used")], key=lambda s: s["at"])
    untouched = [dict(s, not_used=True) for s in steps if not (s.get("at") and not s.get("not_used"))]
    ordered = [dict(s, order=i) for i, s in enumerate(touched + untouched, start=1)]
    by_name = {s["name"]: s["order"] for s in ordered}

    # The outcome from a run that gave the majority disposition.
    ds = [(o.get("outcome") or {}).get("disposition") for o in outs]
    dm = _majority(ds, n)
    orep = ds.index(dm) if dm else base
    outcome = None
    if outs[orep].get("outcome"):
        oc = outs[orep]["outcome"]
        outcome = dict(oc, fix_steps=list(dict.fromkeys(x for x in (_relabel(f, by_name) for f in oc["fix_steps"]) if x)),
                       failed_attempts=[dict(f, step=_relabel(f.get("step"), by_name)) for f in oc["failed_attempts"]],
                       agreement={"runs": n, "dispositions": ds, "agreed": ds.count(dm) if dm else 0, "from_run": orep + 1},
                       uncertain=dm is None and n > 1)

    issues = []
    for k in nums:
        found = sum(1 for o in outs if any(k in x["steps"] for x in o["runbook_issues"]))
        for x in outs[rep_of[k]]["runbook_issues"]:
            if k in x["steps"]:
                issues.append(dict(x, found_in=found, runs=n))
    flags = [f for f in outs[base]["flags"] if not re.match(r"step \d+:", f)]
    for k in nums:
        flags += [f for f in outs[rep_of[k]]["flags"] if f.startswith(f"step {k}:")]
        m, vs = votes[k]
        if m is None and n > 1:
            flags.append(f"step {k}: the runs disagree: {', '.join(v or 'none' for v in vs)}")
    if dm is None and n > 1:
        flags.append(f"outcome: the runs disagree on the disposition: {', '.join(d or 'none' for d in ds)}")

    b = outs[base]
    return {**b, "steps": ordered, "outcome": outcome, "runbook_issues": issues, "flags": flags,
            "walked_at": max(o.get("walked_at") or "" for o in outs),
            "runs": [{"run": i + 1, "walked_at": o.get("walked_at"), "walked_by": o.get("walked_by"),
                      "prompts": o.get("prompts"), "base": i == base} for i, o in enumerate(outs)]}


def _sum_usage(ws: list[dict]) -> dict | None:
    totals = [w.get("usage_totals") for w in ws if w.get("usage_totals")]
    if not totals:
        return None
    return {k: (round(sum(t[k] for t in totals), 4) if isinstance(totals[0][k], float) else sum(t[k] for t in totals))
            for k in totals[0]}


def walk_runs(incident_id: str, use_cache: bool = False, runs: int = RUNS) -> dict:
    """Walk one incident `runs` times in parallel and combine the runs into its walk."""
    from concurrent.futures import ThreadPoolExecutor
    src = record_sources(incident_id)
    if not src["working"]:
        raise RuntimeError(f"{incident_id} is held back; walks read only the working set")
    for k in range(1, 10):
        old = path(incident_id, run=k)
        if old.exists():
            old.unlink()
    c = {"format": FORMAT, "incident": incident_id, "title": src["meta"]["title"], "runs": runs, "status": "running",
         "stage": f"walking {runs} runs", "started_at": now(), "finished_at": None, "output": None, "seconds": None,
         "calls": 0, "live": not use_cache, "errors": []}
    _save(c)
    t0 = time.monotonic()

    def one(k: int) -> dict | None:
        try:
            return walk(incident_id, use_cache=use_cache, run=k)
        except Exception as e:  # the other runs carry on; shown on screen
            c["errors"].append(f"run {k}: {type(e).__name__}: {e}")
            w = load(incident_id, run=k)
            if w:
                w["status"], w["stage"] = "error", f"stopped: {type(e).__name__}: {e}"
                _save(w)
            return None

    with ThreadPoolExecutor(max_workers=runs) as pool:
        done = [w for w in pool.map(one, range(1, runs + 1)) if w]
    if not done:
        c["status"], c["stage"] = "error", "stopped: " + "; ".join(c["errors"])
        _save(c)
        return c
    c["output"] = merge_runs([annotated(w) for w in done])
    c["seconds"] = round(time.monotonic() - t0, 1)
    c["calls"] = sum(w.get("calls") or 0 for w in done)
    c["usage_totals"] = _sum_usage(done)
    c["usage"] = [dict(u, kind=f"run {w['run']} {u['kind']}") for w in done for u in w.get("usage", [])]
    c["saved_to"] = save_output(c["output"])
    c["status"], c["stage"], c["finished_at"] = "done", "done", now()
    _save(c)
    return c


def progress(incident_id: str) -> str:
    """What each run is doing, for the screen while the runs walk."""
    parts = []
    for k in range(1, RUNS + 1):
        w = load(incident_id, run=k)
        parts.append(f"run {k}: {w['stage'] if w else 'starting'}")
    return " · ".join(parts)


def run_output(incident_id: str, run: int = 1) -> dict | None:
    w = load(incident_id, run=run)
    return annotated(w) if w and w.get("format") == FORMAT else None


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
    for p in [path(incident_id)] + [path(incident_id, run=k) for k in range(1, 10)]:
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
