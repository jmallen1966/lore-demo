"""Runs the tasks: for each task and trial a fresh estate on the fakes, the real loop with the real system prompt,
then the grader. Writes the run under docs/eval/eval-<UTC time>/ and prints the table."""
from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..adapters.fakes.audit import InMemoryAuditSink
from ..adapters.fakes.graph import InMemoryGraphStore
from ..adapters.fakes.objectstore import InMemoryObjectStore
from ..assistant.conversation import InMemoryConversationStore
from ..assistant.loop import Assistant
from ..assistant.provider import ModelProvider
from ..core.dispatcher import Dispatcher
from ..core.dispatcher.pending import PendingActions
from ..core.ports.graph import Scope
from ..core.schema import load as load_schema
from ..shared import config
from ..shared.context import RequestContext
from ..wiring import build_registry
from . import admin_quality, confirm_maintain, discovery, explore, incidents, mapping_ingest, match
from .grade import grade, sentences, snapshot
from .seed import seed, seed_lake
from .states import prepare
from .tasks import Task
from .tools import DispatcherTools

GROUPS: dict[str, list[Task]] = {"Explore": explore.TASKS, "Match": match.TASKS, "Mapping and Ingest": mapping_ingest.TASKS,
                                 "Confirm and Maintain": confirm_maintain.TASKS, "Incidents": incidents.TASKS, "Admin and Quality": admin_quality.TASKS,
                                 "Discovery": discovery.TASKS}
SYSTEM_PROMPT = Path(__file__).resolve().parents[1] / "assistant" / "prompts" / "system.md"
OUT = Path(__file__).resolve().parents[2] / "docs" / "eval"
STAMP = "%Y%m%dT%H%M%SZ"


def run_task(task: Task, provider: ModelProvider, *, max_iterations: int | None = None) -> dict[str, Any]:
    """One trial of one task on a fresh estate. Returns the record the report is built from."""
    lake, work, graph, audit = InMemoryObjectStore(read_only=True), InMemoryObjectStore(), InMemoryGraphStore(load_schema()), InMemoryAuditSink()
    actions = PendingActions(work, graph)
    registry = build_registry(lake, work, graph)
    dispatcher = Dispatcher(registry, audit, actions)
    scope = Scope("eval", "all")
    seed(graph, work, scope)
    seed_lake(lake, work)
    prepare(dispatcher, task.state)
    settled = len(audit.records)                # the state's own writes are not the model's
    ctx = RequestContext(user_id=f"eval-{task.role}", roles=(task.role,), client_id="eval", channel="eval", calling_agent="assistant")
    tools = DispatcherTools(dispatcher, registry, ctx)
    assistant = Assistant(provider, InMemoryConversationStore(), tools, system=SYSTEM_PROMPT.read_text(),
                          max_iterations=max_iterations or config.assistant_max_iterations(), canvas=False)
    before = snapshot(graph, scope)
    reply = assistant.run("eval", task.prompt)
    after = snapshot(graph, scope)
    searches = [t for t in reply.trace if t.get("event") == "search"]
    checks = grade(task, tools.calls, reply.text, audit.records[settled:], registry, before, after, work, searches=len(searches))
    # how each call's tool came to hand, from the loop's trace, in call order (tools.py records the calls themselves)
    hows = [t["how"] for t in reply.trace if "tool" in t]
    for c, how in zip(tools.calls, hows):
        c["how"] = how
    return {"task": task.name, "group": task.group, "kind": task.kind, "prompt": task.prompt, "role": task.role,
            "passed": all(c.ok for c in checks), "checks": [asdict(c) for c in checks], "calls": tools.calls,
            "searches": searches, "reply": reply.text, "sentences": sentences(reply.text), "usage": reply.usage}


# The gate (architecture section 16): a change to a tool, a description or the prompt must keep each group at or above its
# bar, the share of runs that pass. Set by the owner on 2026-12-15 from that day's baselines (the work log has the table);
# Discovery is a tuning group whose misses are open rulings, so its bar says only "no worse". A group not listed has no bar.
BARS: dict[str, float] = {"Explore": 0.95, "Match": 0.80, "Mapping and Ingest": 0.85, "Confirm and Maintain": 0.85,
                          "Incidents": 0.85, "Admin and Quality": 0.85, "Discovery": 0.50}
HELD_OUT = "held_out"       # the tag on a task a fix is judged on, never tuned to


def gate(summary: dict[str, dict[str, Any]]) -> bool:
    """True when every group with a bar is at or above it."""
    return all(s["rate"] >= s["bar"] for s in summary.values() if s.get("bar") is not None)


def _held_out(results: list[dict[str, Any]]) -> dict[str, Any] | None:
    held = [r for r in results if r.get("held_out")]
    if not held:
        return None
    return {"passed": sum(r["passed"] for r in held), "runs": len(held), "rate": round(sum(r["passed"] for r in held) / len(held), 3)}


def run_groups(groups: list[str], provider: ModelProvider, trials: int = 1, out: Path | None = None) -> dict[str, Any]:
    started = datetime.now(timezone.utc)
    results = []
    for g in groups:
        for task in GROUPS[g]:
            for trial in range(trials):
                r = run_task(task, provider)
                r["trial"] = trial + 1
                r["held_out"] = HELD_OUT in task.tags
                results.append(r)
    summary = {}
    for g in groups:
        mine = [r for r in results if r["group"] == g]
        counts = [r["sentences"] for r in mine] or [0]
        summary[g] = {"tasks": len(GROUPS[g]), "trials": trials, "passed": sum(r["passed"] for r in mine), "runs": len(mine),
                      "rate": round(sum(r["passed"] for r in mine) / max(len(mine), 1), 3),
                      "plain_prose": sum(1 for r in mine if all(c["ok"] for c in r["checks"] if c["name"] == "reply is plain prose")),
                      "sentences_mean": round(sum(counts) / len(counts), 1), "sentences_max": max(counts),
                      "searches": sum(len(r["searches"]) for r in mine),
                      "reached": _reached(mine), "bar": BARS.get(g), "held_out": _held_out(mine)}
        summary[g]["gate"] = summary[g]["bar"] is None or summary[g]["rate"] >= summary[g]["bar"]
    usage = {k: sum(r["usage"].get(k, 0) for r in results) for k in ("calls", "input", "output", "cache_read", "cache_written", "searches", "led")}
    run = {"started": started.strftime(STAMP), "model": getattr(provider, "model", ""), "groups": summary, "usage": usage,
           "gate": gate(summary), "results": results}
    folder = (out or OUT) / f"eval-{run['started']}"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "results.json").write_text(json.dumps(run, indent=1))
    (folder / "report.md").write_text(report(run))
    run["folder"] = str(folder)
    return run


def _reached(results: list[dict[str, Any]]) -> dict[str, int]:
    """How the calls in these results came to hand (the loop's provenance, section 16): core, searched, unsearched."""
    out = {"core": 0, "searched": 0, "led": 0, "unsearched": 0}
    for r in results:
        for c in r["calls"]:
            how = c.get("how", "")
            if how in out:
                out[how] += 1
    return out


def report(run: dict[str, Any]) -> str:
    u = run["usage"]
    lines = [f"# Evaluation run {run['started']}", "", f"Model: {run['model'] or 'unknown'}. Model calls: {u.get('calls', 0)}; tokens: "
             f"input {u.get('input', 0)}, cache read {u.get('cache_read', 0)}, cache written {u.get('cache_written', 0)}, "
             f"output {u.get('output', 0)}.", ""]
    if "gate" in run:
        lines += [f"Gate: {'PASS' if run['gate'] else 'FAIL'}: every group at or above its bar, or not.", ""]
    for g, s in run["groups"].items():
        verdict = "" if s.get("bar") is None else f"; bar {s['bar']:.0%}, {'pass' if s['gate'] else 'FAIL'}"
        held = s.get("held_out")
        held_line = "" if not held else f"; held-out {held['passed']}/{held['runs']} ({held['rate']:.0%})"
        lines.append(f"## {g}: {s['passed']}/{s['runs']} passed ({s['rate']:.0%}), {s['tasks']} tasks x {s['trials']} trial(s){verdict}{held_line}")
        if "sentences_mean" in s:
            lines.append(f"Replies: {s['plain_prose']}/{s['runs']} plain prose; sentences mean {s['sentences_mean']}, longest {s['sentences_max']}.")
        if "reached" in s:
            h = s["reached"]
            lines.append(f"Discovery: {s['searches']} tool searches; calls by how the tool came to hand: core {h['core']}, "
                         f"searched {h['searched']}, led {h.get('led', 0)}, unsearched {h['unsearched']}.")
        lines += ["", "| Task | Kind | Result | Sentences | Searches | Tools called | Failed checks |", "|---|---|---|---|---|---|---|"]
        for r in run["results"]:
            if r["group"] != g:
                continue
            failed = "; ".join(f"{c['name']}: {c['detail']}" if c["detail"] else c["name"] for c in r["checks"] if not c["ok"])
            tools = " → ".join(c["tool"] + _mark(c.get("how", "")) for c in r["calls"]) or "none"
            searches = "; ".join(f"[{', '.join(x['found']) or 'nothing'}]" for x in r.get("searches", [])) or ""
            lines.append(f"| {r['task']} | {r['kind']} | {'pass' if r['passed'] else 'FAIL'} | {r.get('sentences', '')} | {searches} | {tools} | {failed} |")
        lines.append("")
    lines.append("A tool marked * was returned by a search this turn; one marked + was put in hand by reference after a result that leads "
                 "to it; one marked ° is deferred and was called with neither.")
    return "\n".join(lines)


def _mark(how: str) -> str:
    return {"searched": "*", "led": "+", "unsearched": "°"}.get(how, "")
