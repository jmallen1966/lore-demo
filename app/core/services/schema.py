"""explore_get_schema: the standard schema, so the model knows what Lore holds and what a mapping targets."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from ...shared.context import RequestContext
from ..registry import Operation
from ..schema import Schema, load


class SchemaIn(BaseModel):
    model_config = ConfigDict(extra="forbid")


def get_schema(ctx: RequestContext, inp: SchemaIn) -> Schema:
    return load()


explore_get_schema = Operation(
    name="explore_get_schema",
    version=1,
    group="Explore",
    description=("Returns the standard schema: every entity type with its description, kinds, fields (required, "
                 "allowed values) and match identifiers; every relationship type with what it connects, in which "
                 "direction, and the properties a link may carry; and the system fields no mapping can target. Read "
                 "it before proposing a mapping or when the user asks what Lore can hold or how things connect."),
    input_model=SchemaIn,
    output_model=Schema,
    kind="read",
    risk_tier="direct",
    audit_event="schema_read",
    display_hint="schema",
    handler=get_schema,
)
