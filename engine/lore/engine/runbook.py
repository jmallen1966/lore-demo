"""The runbook of an incident type, from its incidents' replays. Three steps: the replays merged in code (this
module, so far), then the acts matched into one branching sequence (a model names which acts are the same step;
code draws the forks and joins), then that sequence rendered for people as a table and a summary. The branched
sequence is the machine's runbook; the table and the summary are the human's.

The merge puts the type's replays together, by code alone, with no judgement: each incident keeps its own numbered
sequence of acts (incidents happened on different days, so their acts are never put on one clock), the incidents
listed in the order they opened; every act gets a type-wide address, `<incident>#<act>`, that everything after it
cites; signals, identifiers and envelope are pooled by incident, each item labelled with the incident it came from.

The runbook goes by role, never by name (prompts/rules.md). In each incident, every person's name is replaced, in
code, by the roles that incident's records state for them (every distinct one, in source order: "payments-sre
primary on-call / SRE"), or by "a responder" where none is stated. Roles are taken per incident, never borrowed
from another. Systems keep their names. The names stay in each incident's replay and summary.md, the evidence.
Citations are left as they are: they are keys into the records. Kept in the type's folder as `replays.json`.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone

from ..storage import lake
from . import incident_types, source_extract

MERGED = "replays.json"


def address(number: str, act: int) -> str:
    """An act's type-wide address."""
    return f"{number}#{act}"


def _opened(rep: dict) -> str:
    """When the incident began, for ordering incidents: its first act's time (on its own clock)."""
    first = (rep.get("timeline") or [{}])[0].get("at")
    t = source_extract._instant(first)
    return t.astimezone(timezone.utc).isoformat() if t else "~"      # an incident with no time goes last


NO_ROLE = "a responder"
KEYS = ("cite", "role_cite", "mentions", "address", "id")        # references into the records, left as they are


def roles(rep: dict) -> dict[str, str]:
    """Each person the incident names, and the role its records state for them."""
    out = {}
    for p in rep.get("people") or []:
        name = p.get("name")
        if not isinstance(name, str) or not name.strip():
            continue
        stated = []
        for b in p.get("by_source") or []:
            r = b.get("role")
            if isinstance(r, str) and r.strip() and r.strip() not in stated:
                stated.append(r.strip())
        out[name.strip()] = " / ".join(stated) or NO_ROLE
    return out


def _by_role(v, swap):
    """Every name in a value replaced by its role, references aside."""
    if isinstance(v, str):
        return swap(v)
    if isinstance(v, list):
        return [_by_role(x, swap) for x in v]
    if isinstance(v, dict):
        return {k: (x if k in KEYS else _by_role(x, swap)) for k, x in v.items()}
    return v


def _swapper(names: dict[str, str]):
    if not names:
        return lambda text: text
    lower = {n.lower(): r for n, r in names.items()}         # a name typed in lower case is still the name
    pattern = re.compile(r"(?<![\w@])@?(" + "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True)) + r")\b",
                         re.I)
    return lambda text: pattern.sub(lambda m: lower[m.group(1).lower()], text)


def names_left(doc: dict, names: set[str]) -> list[str]:
    """Any person's name still in the document outside its references: the check that the merge went by role."""
    def strip(v):
        if isinstance(v, dict):
            return {k: strip(x) for k, x in v.items() if k not in KEYS}
        if isinstance(v, list):
            return [strip(x) for x in v]
        return v
    text = json.dumps(strip(doc), ensure_ascii=False)
    return sorted(n for n in names if re.search(rf"(?<!\w){re.escape(n)}\b", text, re.I))


def merge(numbers: list[str]) -> dict:
    """These incidents' replays as one document. An incident with no replay is listed under `not_merged`."""
    reps, missing = [], []
    for n in numbers:
        rep = source_extract.load(n, source_extract.REPLAY)
        (reps.append(rep) if rep and rep.get("timeline") else missing.append(n))
    reps.sort(key=lambda r: (_opened(r), r["incident"]))
    every_name: set[str] = set()
    cast = []
    for i, rep in enumerate(reps):
        names = roles(rep)
        every_name |= set(names)
        cast.append({"incident": rep["incident"], "roles": sorted(set(names.values()))})
        reps[i] = _by_role({k: v for k, v in rep.items() if k != "people"}, _swapper(names))

    def pooled(field: str) -> list[dict]:
        return [{"incident": rep["incident"], **x} for rep in reps for x in rep.get(field) or [] if isinstance(x, dict)]

    out = {
        "incidents": [r["incident"] for r in reps], "not_merged": missing,
        "from": {r["incident"]: r.get("stamp") for r in reps},
        "sequences": [{"incident": r["incident"], "clock": r.get("clock"), "manifests": r.get("manifests"),
                       "acts": [{"address": address(r["incident"], a["act"]), **a} for a in r["timeline"]]}
                      for r in reps],
        "roles": cast,
        "signals": pooled("signals"), "identifiers": pooled("identifiers"), "envelope": pooled("envelope"),
        "made_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    out["names_left"] = names_left(out, every_name)
    return out


def merge_type(gid: str) -> dict:
    """The saved type's selected incidents' replays merged, kept in the type's folder."""
    group = incident_types.saved(gid)
    if group is None:
        raise ValueError(f"no saved group {gid}")
    out = {"group": gid, **merge(group["selected"])}
    lake.put(incident_types.key(gid, MERGED), json.dumps(out, indent=1) + "\n")
    return out


# ------------------------------------------------------------------ the base, genericized into the first runbook

from pathlib import Path   # noqa: E402

from .. import config   # noqa: E402
from . import gateway   # noqa: E402

GENERIC_PROMPT = Path(__file__).resolve().parents[1] / "prompts" / "runbook" / "genericize.md"
RULES = GENERIC_PROMPT.parents[1] / "rules.md"
_STEP_REFS = {"type": "integer"}
GENERIC_SCHEMA = {"type": "object", "additionalProperties": False,
                  "required": ["starts_with", "steps", "forks", "guardrails"], "properties": {
    "starts_with": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["signal", "acts"],
                    "properties": {"signal": {"type": "string"}, "acts": {"type": "array", "items": {"type": "integer"}}}}},
    "steps": {"type": "array", "items": {"type": "object", "additionalProperties": False,
              "required": ["step", "role", "do", "reason", "acts"],
              "properties": {"step": {"type": "integer"}, "role": {"type": "string"}, "do": {"type": "string"},
                             "reason": {"type": "string"}, "acts": {"type": "array", "items": {"type": "integer"}}}}},
    "forks": {"type": "array", "items": {"type": "object", "additionalProperties": False,
              "required": ["id", "kind", "step", "decision", "taken", "set_aside", "reason"],
              "properties": {"id": {"type": "string"}, "kind": {"type": "string", "enum": ["ruled_out", "declined", "held", "chosen"]},
                             "step": _STEP_REFS, "decision": {"type": "string"}, "taken": {"type": "string"},
                             "set_aside": {"type": "array", "items": {"type": "string"}}, "reason": {"type": "string"}}}},
    "guardrails": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                   "required": ["id", "kind", "step", "action", "approver", "condition", "reason"],
                   "properties": {"id": {"type": "string"}, "kind": {"type": "string", "enum": ["never", "approval"]},
                                  "step": _STEP_REFS, "action": {"type": "string"}, "approver": {"type": "string"},
                                  "condition": {"type": "string"}, "reason": {"type": "string"}}}}}}
CLOCK = re.compile(r"\b([01]?\d|2[0-3]):[0-5]\d(:[0-5]\d)?\b|\b\d{4}-\d{2}-\d{2}T")


def runbook_model() -> str:
    """Opus by default: one call per type. LORE_RUNBOOK_MODEL overrides it."""
    return config.env("LORE_RUNBOOK_MODEL", "claude-opus-5-5")


def _generic_call(task: str) -> dict:
    m = runbook_model()
    return gateway.job("genericize", {"v": 1, "model": m, "task": task}, lambda: gateway.json_call(
        None, task, GENERIC_SCHEMA, max_tokens=64000, effort="medium", model=m, stream=True))


def check_runbook(doc: dict, rep: dict, names: set[str]) -> dict:
    """The code checks: every step rests on acts that exist, in the base's order; every fork and guardrail of the
    replay is carried and points at a step that exists; no person's name is left; and, as warnings, clock times in
    the words. `left_out` lists the base's acts no step or start uses, for a person to confirm they are chatter."""
    acts = {a["act"] for a in rep["timeline"]}
    steps = doc.get("steps") or []
    numbers = [s.get("step") for s in steps]
    used = {n for s in steps for n in s.get("acts") or []} | {n for s in doc.get("starts_with") or [] for n in s.get("acts") or []}
    firsts = [min(s.get("acts") or [0]) for s in steps]
    words = json.dumps({k: doc.get(k) for k in ("starts_with", "steps", "forks", "guardrails")}, ensure_ascii=False)
    return {"steps": len(steps), "numbered": numbers == list(range(1, len(steps) + 1)), "in_base_order": firsts == sorted(firsts),
            "unknown_acts": sorted(used - acts),
            "forks_missing": sorted({f["id"] for f in rep.get("forks") or []} - {f.get("id") for f in doc.get("forks") or []}),
            "guardrails_missing": sorted({g["id"] for g in rep.get("guardrails") or []} - {g.get("id") for g in doc.get("guardrails") or []}),
            "bad_step_refs": [x.get("id") for x in (doc.get("forks") or []) + (doc.get("guardrails") or []) if x.get("step") not in numbers],
            "names_left": names_left({"w": words}, names),
            "clock_times": sorted(set(m.group(0) for m in CLOCK.finditer(words))),
            "left_out": sorted(acts - used)}


def runbook_text(doc: dict, rep: dict) -> str:
    """The runbook as people read it, by code from the JSON: how it starts, the steps, the forks and guardrails,
    and the base's acts left out."""
    by_step: dict[int, list[str]] = {}
    for f in doc.get("forks") or []:
        by_step.setdefault(f.get("step"), []).append(f"fork: {f.get('id')}")
    for g in doc.get("guardrails") or []:
        by_step.setdefault(g.get("step"), []).append(f"guardrail: {g.get('id')}")
    out = ["## How it starts", ""] + [f"- {s['signal']}" for s in doc.get("starts_with") or []]
    out += ["", "## Steps", "", "| # | Who | Do | Why | Marks | Base acts |", "|---|---|---|---|---|---|"]
    for s in doc.get("steps") or []:
        out.append(f"| {s['step']} | {s['role']} | {s['do']} | {s.get('reason') or ''} | {'; '.join(by_step.get(s['step'], []))} | "
                   f"{', '.join('#' + str(n) for n in s.get('acts') or [])} |")
    out += ["", "## Forks", ""] + [
        f"- **{f['kind'].replace('_', ' ')}** (step {f['step']}): {f['decision']} — {f['taken']}"
        + (f"; set aside: {'; '.join(f['set_aside'])}" if f.get("set_aside") else "") + (f". {f['reason']}" if f.get("reason") else "")
        for f in doc.get("forks") or []]
    out += ["", "## Guardrails", ""] + [
        f"- **{'Never' if g['kind'] == 'never' else 'Only with approval'}** (step {g['step']}): {g['action']}"
        + (f", approved by {g['approver']}" if g.get("approver") else "") + (f"; when {g['condition']}" if g.get("condition") else "")
        + (f". {g['reason']}" if g.get("reason") else "") for g in doc.get("guardrails") or []]
    return "\n".join(out) + "\n"


def genericize(number: str) -> dict:
    """The base incident's replay turned into a runbook (prompts/runbook/genericize.md, under prompts/rules.md):
    its sequence as plain instructions by role, chatter left out, its forks and guardrails carried, no names and no
    times of past events. Code hands the model each person's stated roles and checks the result."""
    rep = source_extract.load(number, source_extract.REPLAY)
    if not rep:
        raise ValueError(f"{number} has no replay")
    cast = roles(rep)
    task = (RULES.read_text() + "\n" + GENERIC_PROMPT.read_text() + "\n\nTHE ROLES:\n" + json.dumps(cast, indent=1)
            + "\n\nTHE REPLAY:\n" + json.dumps({k: v for k, v in rep.items() if k not in source_extract.NOT_FOR_MODELS}, indent=1))
    doc = _generic_call(task)
    doc["steps"] = sorted(doc.get("steps") or [], key=lambda s: s.get("step", 0))
    return {"base": number, "runbook": doc, "checks": check_runbook(doc, rep, set(cast)), "model": runbook_model(),
            "prompt": source_extract._hash(GENERIC_PROMPT.read_text(), RULES.read_text()),
            "made_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}


# ------------------------------------------------------------------ the group's runbook, kept in its folder

import threading   # noqa: E402

RUNBOOK, RUNBOOK_MD = "runbook.json", "runbook.md"
_JOBS: dict[str, dict] = {}            # the runbook being written for a group: running, and the error if it failed


def load_runbook(gid: str) -> dict | None:
    body = lake.get(incident_types.key(gid, RUNBOOK))
    return json.loads(body) if body else None


def build(gid: str) -> dict:
    """The group's first runbook: its base incident genericized (one Opus call), kept in the group's folder as
    runbook.json (the machine's runbook, with the checks) and runbook.md (the human's, rendered by code). Redone only
    when the base, its replay or the prompts change."""
    group = incident_types.saved(gid)
    if group is None:
        raise ValueError(f"no saved group {gid}")
    base = (group.get("base") or {}).get("incident")
    if not base:
        raise ValueError("the group has no base incident")
    rep = source_extract.load(base, source_extract.REPLAY)
    if not rep:
        raise ValueError(f"the base {base} has no replay")
    stamp = source_extract._hash(base, rep.get("stamp") or "", GENERIC_PROMPT.read_text(), RULES.read_text(), runbook_model())
    have = load_runbook(gid)
    if have and have.get("stamp") == stamp:
        return {**have, "reused": True}
    r = {"group": gid, **genericize(base), "chosen_by": group["base"].get("chosen_by"), "stamp": stamp}
    lake.put(incident_types.key(gid, RUNBOOK), json.dumps(r, indent=1) + "\n")
    lake.put(incident_types.key(gid, RUNBOOK_MD), runbook_text(r["runbook"], rep))
    return r


def start(gid: str) -> dict:
    """Write the group's runbook in the background (it takes a minute or two); `status` follows it."""
    if (_JOBS.get(gid) or {}).get("running"):
        return status(gid)
    _JOBS[gid] = {"running": True, "error": None}

    def work():
        try:
            build(gid)
            _JOBS[gid] = {"running": False, "error": None}
        except Exception as e:   # shown on the group's page; Write it again tries once more
            _JOBS[gid] = {"running": False, "error": f"{type(e).__name__}: {e}"[:300]}
    threading.Thread(target=work, daemon=True).start()
    return status(gid)


def status(gid: str) -> dict:
    """The group's runbook as the page shows it: whether it is being written, the error if it failed, the human
    runbook and the checks."""
    r = load_runbook(gid)
    job = _JOBS.get(gid) or {"running": False, "error": None}
    return {**job, "base": (r or {}).get("base"), "made_at": (r or {}).get("made_at"), "model": (r or {}).get("model"),
            "checks": (r or {}).get("checks"), "text": lake.get(incident_types.key(gid, RUNBOOK_MD)) if r else None}
