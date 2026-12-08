"""The AI writes each source's adapter, and a new version only when a load shows the source has changed (the process
note, "Adapters"). Code runs the adapter and checks the load (collection/adapters.py).

A load of a source, on its newest pull:
1. With the adapter in use, if there is one. A load the report finds nothing wrong with is kept as it is; the model
   is not called.
2. Otherwise (no adapter yet, or the report found files, fields, codes, records or references the adapter can't
   account for) the model writes one: the first version from the pull, or the next version from the last one and the
   report. Code runs each draft on the pull, and a draft the report still finds fault with goes back to the model with
   the report, up to FIXES times.
3. The new version is saved (status proposed; a person approves adapter versions, later in the UI) and the load is
   kept with its report and a copy of the adapter.

Opus by default, the user's choice. LORE_ADAPTER_MODEL overrides it.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .. import config
from ..collection import adapters
from . import gateway

PROMPT = Path(__file__).resolve().parents[1] / "prompts" / "estate" / "adapter.md"
PULL_MARK = "\n\n=== THE SOURCE ===\n\n"
MAX_TOKENS = 64000
FIXES = 2


def model() -> str:
    return config.env("LORE_ADAPTER_MODEL", "claude-opus-5-5")


def prompt(task: str) -> str:
    return PROMPT.read_text().replace("{schema}", adapters.SCHEMA.read_text().strip()).replace("{task}", task)


def _call(kind: str, task: str, model_name: str | None = None) -> str:
    text = prompt(task)
    use = model_name or model()

    def make():
        out, stop = gateway.call(None, gateway.cached(text, PULL_MARK), use, MAX_TOKENS, {"effort": "medium"},
                                 stream=True)
        if stop == "refusal":
            raise RuntimeError("the model refused to write the adapter")
        if stop == "max_tokens":
            raise RuntimeError(f"the adapter was cut off at max_tokens={MAX_TOKENS}")
        return {"text": out}
    return gateway.job(kind, {"v": 1, "model": use, "task": task}, make)["text"]


def _yaml(text: str) -> str:
    m = re.search(r"```(?:yaml|yml)?\s*\n(.*?)```", text, re.S)
    return (m.group(1) if m else text).strip() + "\n"


def problems(report: dict) -> dict:
    """The parts of a load report that call for a change to the adapter."""
    return {"why": report["why"], "adapter_errors": report["adapter_errors"], "failed": report["failed"][:40],
            "failed_count": len(report["failed"]), "new_files": report["files"]["new"],
            "new_fields": report["fields"]["new"], "values_not_in_map": report["values_not_in_map"],
            "unresolved_references": report["references"]["unresolved"],
            "references_to_the_wrong_type": report["references"]["wrong_type"],
            "records": [r for r in report["records"] if r["failed"] or not r["adds_up"]]}


def _source(source: str, files: dict) -> str:
    return f"The source is `{source}`. Its pull, file by file, as worked out by code from the pull itself:\n\n" + adapters.shape(files)


def write(source: str, files: dict, previous: tuple[str, str] | None = None, report: dict | None = None,
          last: tuple[str, dict] | None = None, context: str = "", model_name: str | None = None
          ) -> tuple[str, dict, dict, int]:
    """Have the model write an adapter for this pull (the next version of `previous` when given, from the report that
    called for it), run each draft, and send it back with the report while the report finds fault, up to FIXES times.
    `context` (the onboarding tab: the research and a person's answers) goes after the pull; `model_name` overrides
    the model. Returns the adapter's text, its mapped load, its report and the number of drafts."""
    if previous:
        task = ("Write the next version of this source's adapter. The version in use (below) ran on a new pull of the "
                "source and the load report found what it can't account for (below). Change only what the report "
                "calls for, keep the rest as it is, and add a line to `changes`." + PULL_MARK + _source(source, files)
                + f"\n\n## The version in use ({previous[0]})\n\n```yaml\n{previous[1].strip()}\n```\n\n"
                + "## What the load report found\n\n```json\n" + json.dumps(problems(report), indent=1) + "\n```"
                + context)
        kind = "adapter.revise"
    else:
        task = ("This source has no adapter yet. Write its first version." + PULL_MARK + _source(source, files)
                + context)
        kind = "adapter.write"
    text = _yaml(_call(kind, task, model_name))
    mapped, rep = adapters.run(text, files, source, last)
    drafts = 1
    while rep["needs_new_adapter"] and drafts <= FIXES:
        fix = (task + f"\n\n## Your draft\n\n```yaml\n{text.strip()}\n```\n\n"
               "## What code found when it ran your draft on the pull\n\n```json\n" + json.dumps(problems(rep), indent=1)
               + "\n```\n\nFix what it found and give the whole adapter again.")
        text = _yaml(_call("adapter.fix", fix, model_name))
        mapped, rep = adapters.run(text, files, source, last)
        drafts += 1
    return text, mapped, rep, drafts


def load(source: str, pull: str | None = None, why: str | None = None) -> dict:
    """Load a source's newest pull (or the one named): run the adapter in use, have a new version written only if the
    report calls for it (or `why` is given: the schema or the adapter rules changed), and keep the load. Returns the
    load report."""
    pull = pull or adapters.pulls(source)[-1]
    files = adapters.pull_files(source, pull)
    last = adapters.last_mapped(source)
    current = adapters.latest_adapter(source)
    stamp = adapters.now()
    revised_because, drafts = None, 0
    if current:
        mapped, report = adapters.run(current[1], files, source, last)
        name, text = current
        if why:
            report = {**report, "why": [why] + list(report["why"] or [])}
    if not current or report["needs_new_adapter"] or why:
        if current:
            revised_because = report["why"]
        text, mapped, report, drafts = write(source, files, current, report if current else None, last)
        name = adapters.save_adapter(source, text, stamp)
    report = {"source": source, "pull": pull, "adapter": name, "new_adapter": bool(drafts), "drafts": drafts,
              "revised_because": revised_because, **{k: v for k, v in report.items() if k != "source"}}
    report["kept_in"] = adapters.save_load(source, mapped, report, text, stamp)
    return report
