"""explore_get_status: whether Lore is reachable and what it holds."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from ...shared.context import RequestContext
from ..registry import Operation


class StatusIn(BaseModel):
    model_config = ConfigDict(extra="forbid")


class StatusOut(BaseModel):
    connected: bool
    graph: str


def get_status(ctx: RequestContext, inp: StatusIn) -> StatusOut:
    return StatusOut(connected=True, graph="no graph attached yet")


explore_get_status = Operation(
    name="explore_get_status",
    version=1,
    group="Explore",
    description=("Returns whether Lore is reachable and what it holds. Use when the user asks whether Lore is "
                 "connected, what data is available, or what you can do; not for questions about a particular "
                 "entity."),
    input_model=StatusIn,
    output_model=StatusOut,
    kind="read",
    risk_tier="direct",
    audit_event="status_read",
    display_hint="status",
    handler=get_status,
)
