"""The audit (DESIGN.md, "The virtual runbook"): one model pass that reads the group's brief, its current gates and
its current runbook, and writes the reasons, the written procedures referred to, the open questions, the coverage
and every place the runbook or the gates do not match the records. It reports; it corrects nothing.

Code does plumbing only: it hands the model the three inputs as stored, and stores the audit in the group's folder.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

from . import gates, incident_types, llm, runbook, summarize
from .sources import lake

AUDIT = "audit.json"          # in the group's folder; every earlier version kept as audit.v<n>.json


def model() -> str:
    return runbook.model("audit")


def prompt() -> str:
    return runbook.prompt("audit")


def _hash(*parts: str) -> str:
    return hashlib.sha256("\n\x00".join(parts).encode()).hexdigest()[:12]


def current(gid: str) -> dict | None:
    """The group's current audit."""
    try:
        body = lake.get(incident_types.key(gid, AUDIT))
    except ValueError:   # no such saved group
        return None
    return json.loads(body) if body else None


def build(gid: str, progress=None) -> dict:
    """Audit the group's current runbook against its brief and gates, and store it. Unchanged inputs, prompt and
    model return the stored audit."""
    group = incident_types.saved(gid)
    if group is None:
        raise ValueError(f"no saved group {gid}")
    brief, g, rb = summarize.brief(gid), gates.current(gid), runbook.current(gid)
    if brief is None or rb is None:
        raise ValueError("this group needs a brief and a runbook before it can be audited")
    stamp = _hash(rb["stamp"], g["stamp"] if g else "no gates", prompt(), model())
    have = current(gid)
    if have and have.get("stamp") == stamp:
        return {**have, "reused": True}
    task = ("\n\nTHE BRIEF:\n" + brief["brief"] + "\n\nTHE GATE LIST:\n" + (g["gates"] if g else "(empty)\n")
            + "\nTHE RUNBOOK:\n" + rb["runbook"])
    if progress:
        progress("auditing the runbook")
    text = runbook._call("You audit a runbook against the records it was built from, saying only what they show.",
                         prompt() + task, "audit")
    rec = {"group": gid, "name": group.get("name"), "label": group.get("label"), "incidents": brief["incidents"],
           "brief_version": brief.get("version"), "gates_version": g["version"] if g else None,
           "runbook_version": rb["version"], "audit": text.strip() + "\n", "model": model(),
           "prompt": _hash(prompt()), "stamp": stamp,
           "made_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "version": (have or {}).get("version", 0) + 1}
    body = json.dumps(rec, indent=1) + "\n"
    lake.put(incident_types.key(gid, f"audit.v{rec['version']}.json"), body)
    lake.put(incident_types.key(gid, AUDIT), body)
    return rec
