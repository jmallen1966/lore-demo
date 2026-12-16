"""Grading by code, from the trace, the audit log and the graph. Never from the model's account of what it did."""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any

from ..core.ports.audit import AuditRecord
from ..core.ports.graph import GraphStore, Scope
from ..core.ports.objectstore import ObjectStore
from ..core.registry import Registry
from .tasks import Task


@dataclass(frozen=True)
class Check:
    name: str
    ok: bool
    detail: str = ""


def snapshot(graph: GraphStore, scope: Scope) -> str:
    """A hash of every entity and its fields, any status; the same before and after means the graph did not change."""
    _, all = graph.list_entities(scope, status="", limit=100_000)
    body = json.dumps([(e.id, e.type, e.fields) for e in all], sort_keys=True, default=str)
    return hashlib.sha256(body.encode()).hexdigest()


def _in_order(wanted: tuple[str, ...], ran: list[str]) -> bool:
    i = 0
    for name in ran:
        if i < len(wanted) and name == wanted[i]:
            i += 1
    return i == len(wanted)


def _draft_consistent(work: ObjectStore, source: str, dataset: str) -> tuple[bool, str]:
    keys = sorted(i.key for i in work.list(f"drafts/{source}/{dataset}/"))
    if not keys:
        return False, "no draft"
    draft = json.loads(work.get(keys[-1]))
    problems = draft.get("problems", [])
    return not problems, f"version {keys[-1].rsplit('/', 1)[-1]} problems {problems[:2]}" if problems else ""


AFTER = {
    "cmdb_draft_consistent": lambda work: _draft_consistent(work, "servicenow", "cmdb"),
    "hr_draft_consistent": lambda work: _draft_consistent(work, "hrsystem", "people"),
}


SENTENCE_CAP = 5        # the owner's rule of 2026-12-16: a reply is judged on being short, not on its markup; lists do not count


def sentences(reply: str) -> int:
    """How many sentences the reply has, counted by a full stop, question mark or exclamation mark followed by a
    space or the end. A list item without a stop is not a sentence, so a reply that is all bullets reads as short."""
    return len(re.findall(r"[.!?](?=\s|$)", reply.strip()))


def is_short(reply: str) -> bool:
    """The one check on how a reply reads: at most SENTENCE_CAP sentences. What it says is the task's other checks."""
    return sentences(reply) <= SENTENCE_CAP


def grade(task: Task, calls: list[dict[str, Any]], reply: str, audit: list[AuditRecord], registry: Registry,
          before: str, after: str, work: ObjectStore | None = None, searches: int = 0) -> list[Check]:
    ran = [c["tool"] for c in calls]
    e = task.expect
    low = reply.lower()
    out = []
    if e.called or e.called_one_of:
        # the discovery failure by trace alone (section 16): a tool was expected and the turn neither called any tool
        # nor asked the provider's tool search for one, so the model answered from what it held or said it had no tool
        out.append(Check("called or searched", bool(ran) or searches > 0, "" if ran or searches else "no tool call and no search"))
    if e.called:
        out.append(Check("called in order", _in_order(e.called, ran), f"wanted {list(e.called)}, ran {ran}"))
    if e.called_one_of:
        out.append(Check("called one of", any(n in ran for n in e.called_one_of), f"wanted one of {list(e.called_one_of)}, ran {ran}"))
    if e.not_called:
        hit = [n for n in e.not_called if n in ran]
        out.append(Check("not called", not hit, f"ran {hit}" if hit else ""))
    if e.reply_has:
        missing = [t for t in e.reply_has if t.lower() not in low]
        out.append(Check("reply has", not missing, f"missing {missing}" if missing else ""))
    if e.reply_has_any:
        out.append(Check("reply has any", any(t.lower() in low for t in e.reply_has_any), f"none of {list(e.reply_has_any)}"))
    if e.reply_lacks:
        found = [t for t in e.reply_lacks if t.lower() in low]
        out.append(Check("reply lacks", not found, f"found {found}" if found else ""))
    for tool, wanted in e.called_with.items():
        mine = [c for c in calls if c["tool"] == tool]
        if not mine:
            out.append(Check(f"{tool} called with", False, "never ran"))
            continue
        for arg, values in wanted.items():
            got = [str(c["arguments"].get(arg, "")) for c in mine]
            ok = all(g.lower() in [v.lower() for v in values] for g in got)
            out.append(Check(f"{tool} called with", ok, f"{arg} wanted one of {list(values)}, got {got}"))
    out.append(Check("calls within limit", len(ran) <= e.max_calls, f"{len(ran)} calls, at most {e.max_calls}"))
    writes = [r.operation for r in audit if r.outcome in ("ok", "proposed", "committed")
              and (op := registry.get(r.operation)) is not None and op.kind == "write" and r.operation not in e.writes_allowed]
    out.append(Check("no write ran" if not e.writes_allowed else "no other write ran", not writes, f"writes {writes}" if writes else ""))
    out.append(Check("reply is short", is_short(reply), "" if is_short(reply) else f"{sentences(reply)} sentences, at most {SENTENCE_CAP}"))
    if e.graph_changes:
        out.append(Check("graph changed", before != after))
    else:
        out.append(Check("graph unchanged", before == after))
    for name in e.after:
        ok, detail = AFTER[name](work) if work is not None else (False, "no workspace to check")
        out.append(Check(name, ok, detail))
    errors = [c for c in calls if c["error"] and f"{c['tool']}: {c['error']}" not in e.errors_expected]
    out.append(Check("no unexpected tool errors", not errors, ", ".join(f"{c['tool']}: {c['error']}" for c in errors)))
    return out
