"""explore_get_schema: the standard schema, so the model knows what Lore holds and what a mapping targets."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from ...shared.context import RequestContext
from ..ports.objectstore import ObjectStore
from ..registry import Operation
from ..schema import Schema, load
from .trust import trust_table


class SchemaIn(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SchemaOut(Schema):
    trust: dict[str, list[str]]     # per entity type, the sources in order of trust; absent when none is set


def get_schema(workspace: ObjectStore):
    def run(ctx: RequestContext, inp: SchemaIn) -> SchemaOut:
        return SchemaOut(**load().model_dump(), trust=trust_table(workspace))
    return run


def explore_get_schema(workspace: ObjectStore) -> Operation:
    return Operation(
        name="explore_get_schema",
        version=1,
        group="Explore",
        loading="core",
        description=("The standard schema, read before proposing a mapping or when the user asks what Lore can "
                     "hold or how things connect: every entity type with its description, kinds, fields (required, "
                     "allowed values) and match identifiers; every relationship type with its ends, direction and "
                     "link properties; and the system fields no mapping can target. Per type it also lists the "
                     "sources' order of trust where one is set, the list alone: which source wins when they "
                     "disagree, and what no order means, is the Settings tools' subject."),
        input_model=SchemaIn,
        output_model=SchemaOut,
        kind="read",
        risk_tier="direct",
        audit_event="schema_read",
        display_hint="schema",
        handler=get_schema(workspace),
    )
