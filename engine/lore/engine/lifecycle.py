"""The artefact life cycle (DESIGN.md, "The artefact life cycle"): the guardrails and the playbook of every build carry
a label, Draft, In review or Approved. Everything Capture writes is Draft. Starting an expert interview moves a
build's guardrails and playbook to In review; the expert approves them at its end, or they stay In review and the
interview resumes later. The newest Approved version of each is the one that is used.

Builds are never moved or changed. The labels are a log in the type's folder, `lifecycle.jsonl`, one line each time
a label changes (which build, which artefact, the new label, who, when, why); the current label is the last line for
it, and Draft when there is none. The summaries, the brief and the audit are working material, never labelled.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

from ..storage import lake
from . import incident_types

ARTEFACTS = ("gates", "procedure")               # the guardrails and the playbook
STATES = ("draft", "in_review", "approved")
LOG = "lifecycle.jsonl"


def _key(gid: str) -> str:
    return incident_types.key(gid, LOG)


def events(gid: str) -> list[dict]:
    """Every change of label for the type's artefacts, oldest first."""
    body = lake.get(_key(gid)) or ""
    return [json.loads(line) for line in body.splitlines() if line.strip()]


def record(gid: str, build: str, artefact: str, state: str, by: str | None = None, why: str | None = None) -> dict:
    """Add one change of label to the log."""
    if artefact not in ARTEFACTS:
        raise ValueError(f"{artefact} has no label; only {', '.join(ARTEFACTS)} do")
    if state not in STATES:
        raise ValueError(f"{state} is not one of {', '.join(STATES)}")
    if state == "approved" and not (by or "").strip():
        raise ValueError("an approval names who approved")
    ev = {"build": build, "artefact": artefact, "state": state, "by": (by or "").strip() or None, "why": why,
          "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    body = lake.get(_key(gid)) or ""
    lake.put(_key(gid), body + json.dumps(ev) + "\n")
    return ev


def states(gid: str) -> dict[str, dict[str, str]]:
    """Each build's labels that have changed: {build: {artefact: label}}. Anything not here is Draft."""
    out: dict[str, dict[str, str]] = {}
    for ev in events(gid):
        out.setdefault(ev["build"], {})[ev["artefact"]] = ev["state"]
    return out


def label(gid: str, build: str, artefact: str) -> str:
    return states(gid).get(build, {}).get(artefact, "draft")


def current(gid: str, artefact: str, builds: list[str]) -> str | None:
    """The build whose version of the artefact is used: the newest Approved one (builds are given newest first)."""
    s = states(gid)
    return next((b for b in builds if s.get(b, {}).get(artefact) == "approved"), None)
