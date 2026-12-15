"""explore_get_status: whether Lore is reachable and what it holds."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from ...shared.context import RequestContext
from ..ports.graph import GraphStore, Scope
from ..registry import GROUPS, Operation, Registry


class StatusIn(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Tool(BaseModel):
    name: str
    description: str
    kind: str                   # read or write


class ToolGroup(BaseModel):
    group: str
    tools: list[Tool]


class StatusOut(BaseModel):
    connected: bool
    graph: str                  # one line: what the graph holds
    entities: dict[str, int]    # active entities by type
    tools: list[ToolGroup]      # what the caller may do, by group, in the groups' own order


def get_status(graph: GraphStore, registry: Registry):
    def run(ctx: RequestContext, inp: StatusIn) -> StatusOut:
        counts = graph.count(Scope(ctx.client_id, ctx.scope))
        total = sum(counts.values())
        line = (f"{total} entities: " + ", ".join(f"{n} {t}" for t, n in counts.items())) if total else "empty"
        groups: dict[str, ToolGroup] = {}
        for op in registry.for_roles(ctx.roles):
            groups.setdefault(op.group, ToolGroup(group=op.group, tools=[])).tools.append(
                Tool(name=op.name, description=op.description.split(". ")[0].rstrip("."), kind=op.kind))
        order = list(GROUPS)
        return StatusOut(connected=True, graph=line, entities=counts,
                         tools=sorted(groups.values(), key=lambda g: order.index(g.group)))
    return run


def explore_get_status(graph: GraphStore, registry: Registry) -> Operation:
    return Operation(
        name="explore_get_status",
        version=1,
        group="Explore",
        loading="core",
        description=("Whether Lore is reachable and which tools the user may use, by group, with a count of what "
                     "the graph holds. For whether Lore is connected or what you or they can do. Not for what is "
                     "in the graph, which explore_count_entities answers in full, and not for any particular entity."),
        input_model=StatusIn,
        output_model=StatusOut,
        kind="read",
        risk_tier="direct",
        audit_event="status_read",
        display_hint="status",
        handler=get_status(graph, registry),
    )
