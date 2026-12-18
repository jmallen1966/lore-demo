"""explore_list_runbooks and explore_get_runbook: the procedures on the graph, read for the canvas's Runbooks page
and for a question about what to do when a problem fires (owner's ask of 2026-12-18, the Graph tab split into
Estate and Runbooks). A runbook is a Trigger with what fires it and what follows: the signals linked FIRES to it,
the chain of actions from STARTS along NEXT, each with the condition of its path and what confirmed the step
before, the roles that act (BY) and the services acted on (ACTS_ON), and the Knowledge hanging off the trigger and
its steps, lessons and the replays that bear on it. The walk goes a level at a time through the port's links read,
never an entity at a time, and a chain that loops is cut where it returns.
"""
from __future__ import annotations

from pydantic import BaseModel, Field

from ...shared.context import RequestContext
from ...shared.errors import OperationError
from ..ports.graph import EntityRecord, GraphStore, Link, Scope
from ..registry import NamedError, Operation, OutputBudget
from .descriptions import description

MAX_STEPS = 200


class Named(BaseModel):
    id: str
    name: str
    kind: str = ""


class SignalRow(Named):
    service: str = ""               # the service that has the signal, when one does


class Step(BaseModel):
    id: str
    name: str
    description: str = ""
    after: str = ""                 # the action this one follows; blank for the first, which the trigger starts
    when: str = ""                  # the condition of the path from the action before
    confirms: str = ""              # what showed the action before worked
    by: list[Named] = []
    acts_on: list[Named] = []
    lessons: list[str] = []


class Runbook(BaseModel):
    trigger_id: str
    name: str
    problem: str
    signals: list[SignalRow]
    steps: list[Step]
    lessons: list[str]              # about the trigger itself
    replays: list[str]              # incident numbers whose replays bear on it
    runbooks: list[dict]            # the client's own pages, {title, url}


class RunbookRow(BaseModel):
    trigger_id: str
    name: str
    problem: str
    services: list[str]             # the services its steps act on, by name
    signals: int
    steps: int
    replays: list[str]
    lessons: int


class RunbooksOut(BaseModel):
    runbooks: list[RunbookRow]
    total: int


class RunbooksIn(BaseModel):
    limit: int = Field(default=50, ge=1, le=200, description="How many runbooks to return; the total on the graph is reported.")


class RunbookIn(BaseModel):
    trigger_id: str = Field(min_length=1, description="The trigger's id, as the runbook list or a search gives it.")


def _name(e: EntityRecord) -> str:
    return str(e.fields.get("name", ""))


def _named(e: EntityRecord) -> Named:
    return Named(id=e.id, name=_name(e), kind=str(e.fields.get("kind", "") or ""))


def _of(links: list[Link], type: str, direction: str) -> list[Link]:
    return [l for l in links if l.type == type and l.direction == direction]


def _knowledge(links: list[Link]) -> tuple[list[str], list[str], list[dict]]:
    """The lessons, replays and runbook pages in the Knowledge linked ABOUT this entity."""
    lessons, replays, pages = [], [], []
    for l in _of(links, "ABOUT", "in"):
        if l.other.type != "Knowledge":
            continue
        if l.other.fields.get("kind") == "lesson":
            lessons += [str(x) for x in (l.other.fields.get("lessons") or [])]
        else:
            replays += [str(x) for x in (l.other.fields.get("replays") or [])]
            pages += [dict(x) for x in (l.other.fields.get("runbooks") or []) if isinstance(x, dict)]
    return lessons, replays, pages


def runbook_of(graph: GraphStore, scope: Scope, trigger: EntityRecord) -> Runbook:
    links = graph.links(scope, [trigger.id]).get(trigger.id, [])
    signals = [l.other for l in _of(links, "FIRES", "in")]
    carriers = graph.links(scope, [s.id for s in signals], ("HAS",)) if signals else {}
    rows = [SignalRow(**_named(s).model_dump(), service=next((_name(h.other) for h in _of(carriers.get(s.id, []), "HAS", "in")), ""))
            for s in signals]
    lessons, replays, pages = _knowledge(links)
    steps: list[Step] = []
    seen: set[str] = set()
    frontier = [(l.other, "", "", "") for l in _of(links, "STARTS", "out")]
    while frontier and len(steps) < MAX_STEPS:
        ids = [a.id for a, *_ in frontier if a.id not in seen]
        level = graph.links(scope, ids) if ids else {}
        nxt = []
        for a, after, when, confirms in frontier:
            if a.id in seen:
                continue
            seen.add(a.id)
            mine = level.get(a.id, [])
            step_lessons, _, _ = _knowledge(mine)
            steps.append(Step(id=a.id, name=_name(a), description=str(a.fields.get("description", "") or ""), after=after, when=when,
                              confirms=confirms, by=[_named(l.other) for l in _of(mine, "BY", "out")],
                              acts_on=[_named(l.other) for l in _of(mine, "ACTS_ON", "out")], lessons=step_lessons))
            for l in _of(mine, "NEXT", "out"):
                nxt.append((l.other, a.id, str(l.properties.get("when", "") or ""), str(l.properties.get("confirms", "") or "")))
        frontier = nxt
    return Runbook(trigger_id=trigger.id, name=_name(trigger), problem=str(trigger.fields.get("problem", "") or ""), signals=rows,
                   steps=steps, lessons=lessons, replays=replays, runbooks=pages)


def list_runbooks(graph: GraphStore):
    def run(ctx: RequestContext, inp: RunbooksIn) -> RunbooksOut:
        scope = Scope(ctx.client_id, ctx.scope)
        ids = graph.find_by_fields(scope, "Trigger", {})            # active triggers only
        triggers = sorted(graph.get_entities(scope, ids).values(), key=lambda t: _name(t).lower())
        rows = []
        for t in triggers[: inp.limit]:
            r = runbook_of(graph, scope, t)
            services = sorted({s.name for st in r.steps for s in st.acts_on})
            rows.append(RunbookRow(trigger_id=t.id, name=r.name, problem=r.problem, services=services, signals=len(r.signals),
                                   steps=len(r.steps), replays=r.replays, lessons=len(r.lessons) + sum(len(s.lessons) for s in r.steps)))
        return RunbooksOut(runbooks=rows, total=len(ids))
    return run


def get_runbook(graph: GraphStore):
    def run(ctx: RequestContext, inp: RunbookIn) -> Runbook:
        scope = Scope(ctx.client_id, ctx.scope)
        t = graph.get_entity(scope, inp.trigger_id)
        if t is None or t.type != "Trigger" or t.fields.get("status", "active") != "active":
            raise OperationError("no_such_trigger", f"No active trigger {inp.trigger_id} is on the graph; list the runbooks or search for it first.")
        return runbook_of(graph, scope, t)
    return run


def operations(graph: GraphStore) -> list[Operation]:
    return [
        Operation(
            name="explore_list_runbooks",
            version=1,
            group="Explore",
            loading="deferred",
            description=description("explore_list_runbooks"),
            input_model=RunbooksIn,
            output_model=RunbooksOut,
            kind="read",
            risk_tier="direct",
            audit_event="runbooks_listed",
            display_hint="runbooks",
            output_budget=OutputBudget(limit=200),
            handler=list_runbooks(graph),
        ),
        Operation(
            name="explore_get_runbook",
            version=1,
            group="Explore",
            loading="deferred",
            description=description("explore_get_runbook"),
            input_model=RunbookIn,
            output_model=Runbook,
            kind="read",
            risk_tier="direct",
            audit_event="runbook_viewed",
            display_hint="runbook",
            output_budget=OutputBudget(limit=MAX_STEPS),
            errors=(NamedError("no_such_trigger", "No active trigger has that id."),),
            handler=get_runbook(graph),
        ),
    ]
