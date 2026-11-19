"""The procedure (DESIGN.md, "The virtual runbook"): the steps a responder follows for one saved group, written in
one model pass from a brief and the gates extracted from it. The second part of a virtual runbook build.

Code does plumbing only: it hands the model the brief, the gates and the values for the version line, and checks
the procedure for incident identifiers (shown, never fixed). Storage is the build folder's (virtual_runbook.py).
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path

from .. import config
from . import gateway, summarize

PROMPT = Path(__file__).resolve().parents[1] / "prompts" / "procedure" / "write.md"


def model() -> str:
    """Opus by default: the faults that reach a responder come from the writer. LORE_PROCEDURE_MODEL overrides it."""
    return config.env("LORE_PROCEDURE_MODEL", "claude-opus-5-5")


def prompt() -> str:
    """The prompt, with the rules every artefact keeps (prompts/rules.md) at its top."""
    return (PROMPT.parents[1] / "rules.md").read_text() + PROMPT.read_text()


def call(kind: str, model_name: str, system: str, task: str) -> str:
    """One text reply, cached on its input (shared by the procedure and the audit)."""
    return gateway.job(kind, {"v": 1, "model": model_name, "system": system, "task": task}, lambda: gateway.json_call(
        system, task, summarize.TEXT_SCHEMA, max_tokens=64000, effort="medium", model=model_name, stream=True))["text"]


def check(text: str, incidents: list[str]) -> dict:
    """Which incidents the text names, and any it names that are not in the group. Incident identifiers are
    recognised by the shape of the group's own (their letters, then digits)."""
    shapes = sorted({re.match(r"\D*", n).group(0) for n in incidents if re.match(r"\D*", n).group(0)})
    cited: set[str] = set()
    for p in shapes:
        cited |= set(re.findall(rf"\b{re.escape(p)}\d+\b", text))
    return {"cited": sorted(cited & set(incidents)), "outside_group": sorted(cited - set(incidents))}


def write(group: dict, brief: dict, gates: dict, name: str, build: str) -> dict:
    """Write the procedure from the brief and the gates. `name` is this part's id (procedure-<time>); `build` is
    the build folder's name, given for the version line."""
    task = (f"\n\nTHE VERSION LINE VALUES: group label: {group.get('label')}; brief version: {brief['id']}; "
            f"incidents in the group: {len(brief['incidents'])}; gates version: {gates['id']}; runbook version: {build}."
            "\n\nTHE GATE LIST:\n" + gates["gates"] + "\nTHE BRIEF:\n" + brief["brief"])
    text = call("procedure", model(), "You write a team's procedure as practised, saying only what the brief shows.",
                prompt() + task).strip() + "\n"
    return {"id": name, "brief": brief["id"], "gates": gates["id"], "procedure": text,
            "check": check(text, brief["incidents"]), "model": model(), "prompt": gateway.stable_hash(prompt())[:12],
            "made_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
