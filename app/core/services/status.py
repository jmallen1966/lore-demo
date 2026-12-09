"""explore_get_status: whether Lore is reachable and what it holds."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from ...shared.context import RequestContext
from ..ports.graph import GraphStore, Scope
from ..registry import Operation


class StatusIn(BaseModel):
    model_config = ConfigDict(extra="forbid")


class StatusOut(BaseModel):
    connected: bool
    graph: str                  # one line: what the graph holds
    entities: dict[str, int]    # active entities by type


def get_status(graph: GraphStore):
    def run(ctx: RequestContext, inp: StatusIn) -> StatusOut:
        counts = graph.count(Scope(ctx.client_id, ctx.scope))
        total = sum(counts.values())
        line = (f"{total} entities: " + ", ".join(f"{n} {t}" for t, n in counts.items())) if total else "empty"
        return StatusOut(connected=True, graph=line, entities=counts)
    return run


def explore_get_status(graph: GraphStore) -> Operation:
    return Operation(
        name="explore_get_status",
        version=1,
        group="Explore",
        description=("Returns whether Lore is reachable and what it holds: how many entities of each type are in "
                     "the graph. Use when the user asks whether Lore is connected, what data is available, or what "
                     "you can do; not for questions about a particular entity."),
        input_model=StatusIn,
        output_model=StatusOut,
        kind="read",
        risk_tier="direct",
        audit_event="status_read",
        display_hint="status",
        handler=get_status(graph),
    )
