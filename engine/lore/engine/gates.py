"""The gates (DESIGN.md, "The virtual runbook"): the constraints, declines, conflicts and gaps for one saved group,
extracted in one model pass from a brief. The first part of a virtual runbook build; the procedure reads them.

Code does plumbing only: it hands the model the brief and checks that the reply is YAML (shown, never fixed).
Every constraint is a candidate until a person approves it. Storage is the build folder's (virtual_runbook.py).
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path

import yaml

from .. import config
from . import gateway, summarize

PROMPT = Path(__file__).resolve().parents[1] / "prompts" / "gates" / "extract.md"


def model() -> str:
    """Opus by default: on the same brief it followed the prompt's format more closely than Sonnet (the action as
    an action, one action per entry, inapplicable fields left out), for a few cents more. LORE_GATES_MODEL
    overrides it."""
    return config.env("LORE_GATES_MODEL", "claude-opus-5-5")


def prompt() -> str:
    """The prompt, with the rules every artefact keeps (prompts/rules.md) at its top."""
    return (PROMPT.parents[1] / "rules.md").read_text() + PROMPT.read_text()


def _call(system: str, task: str) -> str:
    return gateway.job("gates", {"v": 1, "model": model(), "system": system, "task": task}, lambda: gateway.json_call(
        system, task, summarize.TEXT_SCHEMA, max_tokens=64000, effort="medium", model=model(), stream=True))["text"]


def parse(text: str) -> tuple[dict | None, str | None]:
    """The YAML, read without changing it (a surrounding code fence is ignored); the error if it does not read."""
    body = re.sub(r"^\s*(yaml\s*)?```(yaml)?\s*\n|\n```\s*$", "", text.strip())
    try:
        data = yaml.safe_load(body)
    except yaml.YAMLError as e:
        return None, str(e)[:300]
    return (data, None) if isinstance(data, dict) else (None, "the reply is not a YAML mapping")


def write(group: dict, brief: dict, name: str) -> dict:
    """Extract the gates from the brief. `name` is this part's id (gates-<time>)."""
    task = f"\n\nTHE GROUP: {group.get('label')}. The brief: {brief['id']}.\n\nTHE BRIEF:\n" + brief["brief"]
    text = _call("You extract the constraints a team holds to, saying only what the brief shows.", prompt() + task)
    data, error = parse(text)
    return {"id": name, "brief": brief["id"], "gates": text.strip() + "\n", "parsed": data, "error": error,
            "model": model(), "prompt": gateway.stable_hash(prompt())[:12],
            "made_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
