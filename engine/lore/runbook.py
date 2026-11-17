"""The virtual runbook (DESIGN.md, "The virtual runbook"): the team's procedure as practised for one saved group,
written from the group's brief in two chained model passes: write (the runbook a responder reads), then audit
(reads the brief and that runbook; writes the gates, the reasons, the open questions and the coverage).

Code does plumbing only: it hands the brief to the model, writes the header (which group, which incidents, which
brief, model and prompts), appends the audit after the runbook in a fixed order without editing either, checks
that every incident cited belongs to the group (shown, never fixed), and stores the result in the group's folder.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from . import config, incident_types, llm, summarize
from .sources import lake

PROMPTS = Path(__file__).resolve().parent / "prompts" / "runbook"
PASSES = ("write", "audit")
RUNBOOK = "runbook.json"      # in the group's folder; every earlier version kept as runbook.v<n>.json
TEXT_SCHEMA = summarize.TEXT_SCHEMA


def model(name: str = "write") -> str:
    """The model for a pass: Opus writes (the faults that reach a responder come from the writer), Sonnet audits
    (it classified gates best in the comparison). LORE_RUNBOOK_MODEL and LORE_RUNBOOK_AUDIT_MODEL override them."""
    if name == "audit":
        return config.env("LORE_RUNBOOK_AUDIT_MODEL", "claude-sonnet-5-5")
    return config.env("LORE_RUNBOOK_MODEL", "claude-opus-5-5")


def prompt(name: str = "write") -> str:
    return (PROMPTS / f"{name}.md").read_text()


def _hash(*parts: str) -> str:
    return hashlib.sha256("\n\x00".join(parts).encode()).hexdigest()[:12]


def _call(system: str, task: str, name: str = "write") -> str:
    key = llm.stable_hash({"v": 1, "model": model(name), "system": system, "task": task})
    hit = llm.cache_get("runbook", key)
    if hit:
        return hit["text"]
    out = llm.json_call(system, task, TEXT_SCHEMA, max_tokens=64000, effort="medium", model=model(name), stream=True)
    llm.cache_put("runbook", key, out)
    return out["text"]


def current(gid: str) -> dict | None:
    """The group's current virtual runbook."""
    try:
        body = lake.get(incident_types.key(gid, RUNBOOK))
    except ValueError:   # no such saved group
        return None
    return json.loads(body) if body else None


def check(text: str, incidents: list[str]) -> dict:
    """Which incidents the runbook cites, and any it cites that are not in the group. Incident identifiers are
    recognised by the shape of the group's own (their letters, then digits)."""
    shapes = sorted({re.match(r"\D*", n).group(0) for n in incidents if re.match(r"\D*", n).group(0)})
    cited: set[str] = set()
    for p in shapes:
        cited |= set(re.findall(rf"\b{re.escape(p)}\d+\b", text))
    return {"cited": sorted(cited & set(incidents)), "outside_group": sorted(cited - set(incidents)),
            "not_cited": sorted(set(incidents) - cited)}


def build(gid: str, progress=None) -> dict:
    """Write the group's virtual runbook from its brief, and store it. An unchanged brief, prompt and model
    returns the stored runbook."""
    group = incident_types.saved(gid)
    if group is None:
        raise ValueError(f"no saved group {gid}")
    brief = summarize.brief(gid)
    if brief is None:
        raise ValueError("this group has no brief yet; summarize it first")
    stamp = _hash(str(brief.get("version")), brief["brief"], *(prompt(p) for p in PASSES), *(model(p) for p in PASSES))
    have = current(gid)
    if have and have.get("stamp") == stamp:
        return {**have, "reused": True}
    about = (f"\n\nTHE GROUP: {group.get('label')}. Its brief covers these incidents: "
             + ", ".join(brief["incidents"]) + ".\n\nTHE BRIEF:\n" + brief["brief"])
    if progress:
        progress("writing the runbook")
    written = _call("You write a team's procedure as practised, saying only what the brief shows.",
                    prompt("write") + about)
    if progress:
        progress("auditing it against the brief")
    audited = _call("You audit a runbook against the brief it was written from, saying only what the brief shows.",
                    prompt("audit") + about + "\n\nTHE RUNBOOK:\n" + written, "audit")
    text = written.rstrip() + "\n\n" + audited.strip() + "\n"
    rec = {"group": gid, "name": group.get("name"), "label": group.get("label"), "incidents": brief["incidents"],
           "brief_version": brief.get("version"), "runbook": text, "parts": {"write": written, "audit": audited},
           "check": check(text, brief["incidents"]), "model": model(),
           "models": {p: model(p) for p in PASSES},
           "prompts": {p: _hash(prompt(p)) for p in PASSES}, "stamp": stamp,
           "made_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "version": (have or {}).get("version", 0) + 1}
    body = json.dumps(rec, indent=1) + "\n"
    lake.put(incident_types.key(gid, f"runbook.v{rec['version']}.json"), body)
    lake.put(incident_types.key(gid, RUNBOOK), body)
    return rec


def groups() -> list[dict]:
    """The saved groups, newest first, with whether each has a brief and a runbook."""
    out = []
    for g in incident_types.saved_groups():
        b, r = summarize.brief(g["id"]), current(g["id"])
        out.append({"id": g["id"], "name": g.get("name"), "label": g.get("label"), "count": g.get("count"),
                    "selected": g.get("selected"), "brief": {"version": b["version"], "made_at": b["made_at"],
                                                             "incidents": b["incidents"]} if b else None,
                    "runbook": {"version": r["version"], "made_at": r["made_at"],
                                "brief_version": r.get("brief_version")} if r else None})
    return out
