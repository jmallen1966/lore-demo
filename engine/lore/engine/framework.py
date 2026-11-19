"""The AI framework (DESIGN.md, "The AI framework"): each multi-step AI run is a LangGraph graph, its steps in a fixed
order: summarizing a group (the incident summaries, then the brief, then storing it) and building a virtual runbook
(the gates, then the procedure, then the audit, then joining and storing them). Code decides the order; the AI never
chooses its next step. A single AI call (a ticket's trigger statement, a group's label) is not a run and goes
straight through the gateway.

Every step is a span inside its run's span, and every model call a span inside its step, so one trace shows a whole
run. Each step gets the run's state and returns what it adds; the steps' own work is unchanged by the framework.
"""
from __future__ import annotations

from typing import Any, Callable

from langgraph.graph import END, START, StateGraph

from ..observability import telemetry

Step = Callable[[dict], dict | None]


def run(name: str, steps: list[tuple[str, Step]], state: dict, **attrs: Any) -> dict:
    """Run the steps in order as one LangGraph graph and return the final state."""
    g = StateGraph(dict)
    prev = START
    for step_name, fn in steps:
        g.add_node(step_name, _step(name, step_name, fn))
        g.add_edge(prev, step_name)
        prev = step_name
    g.add_edge(prev, END)
    with telemetry.span(f"lore.run {name}", **{"lore.run": name, **attrs}):
        return g.compile(name=name).invoke(state)


def _step(run_name: str, step_name: str, fn: Step) -> Callable[[dict], dict]:
    def node(state: dict) -> dict:
        with telemetry.span(f"lore.step {step_name}", **{"lore.run": run_name, "lore.step": step_name}):
            return {**state, **(fn(state) or {})}
    return node
