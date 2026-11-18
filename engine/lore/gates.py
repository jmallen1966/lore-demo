"""The gates (DESIGN.md, "The virtual runbook"): the constraints, declines, conflicts and gaps for one saved group,
extracted in one model pass from the group's brief. They run before the runbook, which reads them.

Code does plumbing only: it hands the model the brief, checks that the reply is YAML (shown, never fixed), and
stores it in the group's folder. Every constraint is a candidate until a person approves it.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import yaml

from . import config, incident_types, llm, summarize
from .sources import lake

PROMPT = Path(__file__).resolve().parent / "prompts" / "gates" / "extract.md"
GATES = "gates.json"          # in the group's folder; every earlier version kept as gates.v<n>.json


def model() -> str:
    """Opus by default: on the same brief it followed the prompt's format more closely than Sonnet (the action as
    an action, one action per entry, inapplicable fields left out), for a few cents more. LORE_GATES_MODEL
    overrides it."""
    return config.env("LORE_GATES_MODEL", "claude-opus-5-5")


def prompt() -> str:
    return PROMPT.read_text()


def _hash(*parts: str) -> str:
    return hashlib.sha256("\n\x00".join(parts).encode()).hexdigest()[:12]


def _call(system: str, task: str) -> str:
    key = llm.stable_hash({"v": 1, "model": model(), "system": system, "task": task})
    hit = llm.cache_get("gates", key)
    if hit:
        return hit["text"]
    out = llm.json_call(system, task, summarize.TEXT_SCHEMA, max_tokens=64000, effort="medium", model=model(),
                        stream=True)
    llm.cache_put("gates", key, out)
    return out["text"]


def parse(text: str) -> tuple[dict | None, str | None]:
    """The YAML, read without changing it (a surrounding code fence is ignored); the error if it does not read."""
    body = re.sub(r"^\s*(yaml\s*)?```(yaml)?\s*\n|\n```\s*$", "", text.strip())
    try:
        data = yaml.safe_load(body)
    except yaml.YAMLError as e:
        return None, str(e)[:300]
    return (data, None) if isinstance(data, dict) else (None, "the reply is not a YAML mapping")


def current(gid: str) -> dict | None:
    """The group's current gates."""
    try:
        body = lake.get(incident_types.key(gid, GATES))
    except ValueError:   # no such saved group
        return None
    return json.loads(body) if body else None


def build(gid: str, progress=None) -> dict:
    """Extract the group's gates from its brief, and store them. An unchanged brief, prompt and model returns the
    stored gates."""
    group = incident_types.saved(gid)
    if group is None:
        raise ValueError(f"no saved group {gid}")
    brief = summarize.brief(gid)
    if brief is None:
        raise ValueError("this group has no brief yet; summarize it first")
    stamp = _hash(str(brief.get("version")), brief["brief"], prompt(), model())
    have = current(gid)
    if have and have.get("stamp") == stamp:
        return {**have, "reused": True}
    task = (f"\n\nTHE GROUP: {group.get('label')}. Brief version: {brief.get('version')}."
            "\n\nTHE BRIEF:\n" + brief["brief"])
    if progress:
        progress("extracting the gates")
    text = _call("You extract the constraints a team holds to, saying only what the brief shows.", prompt() + task)
    data, error = parse(text)
    rec = {"group": gid, "name": group.get("name"), "label": group.get("label"), "incidents": brief["incidents"],
           "brief_version": brief.get("version"), "gates": text.strip() + "\n", "parsed": data, "error": error,
           "model": model(), "prompt": _hash(prompt()), "stamp": stamp,
           "made_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "version": (have or {}).get("version", 0) + 1}
    body = json.dumps(rec, indent=1) + "\n"
    lake.put(incident_types.key(gid, f"gates.v{rec['version']}.json"), body)
    lake.put(incident_types.key(gid, GATES), body)
    return rec
