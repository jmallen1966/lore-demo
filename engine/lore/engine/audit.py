"""The audit (DESIGN.md, "The virtual runbook"): one model pass that reads a brief, the gates and the procedure built
from it, and writes the reasons, the written procedures referred to, the open questions, the coverage and every
place the procedure or the gates do not match the records. It reports; it corrects nothing. The third part of a
virtual runbook build.

Code does plumbing only: it hands the model the three inputs. Storage is the build folder's (virtual_runbook.py).
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from .. import config
from . import gateway, procedure

PROMPT = Path(__file__).resolve().parents[1] / "prompts" / "audit" / "audit.md"


def model() -> str:
    """Opus by default, the user's choice when the audit became its own pass. LORE_AUDIT_MODEL overrides it."""
    return config.env("LORE_AUDIT_MODEL", "claude-opus-5-5")


def prompt() -> str:
    """The prompt, with the rules every artefact keeps (prompts/rules.md) at its top."""
    return (PROMPT.parents[1] / "rules.md").read_text() + PROMPT.read_text()


def write(brief: dict, gates: dict, proc: dict, name: str) -> dict:
    """Audit the procedure against the brief and the gates. `name` is this part's id (audit-<time>)."""
    task = ("\n\nTHE BRIEF:\n" + brief["brief"] + "\n\nTHE GATE LIST:\n" + gates["gates"]
            + "\nTHE RUNBOOK:\n" + proc["procedure"])
    text = procedure.call("audit", model(),
                          "You audit a runbook against the records it was built from, saying only what they show.",
                          prompt() + task).strip() + "\n"
    return {"id": name, "brief": brief["id"], "gates": gates["id"], "procedure": proc["id"], "audit": text,
            "model": model(), "prompt": gateway.stable_hash(prompt())[:12],
            "made_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
