"""Maintain: a person changes the graph by hand, through the assistant. Each operation is confirm tier: the call
proposes with a preview, and the person commits it on the canvas. What a person sets is recorded under the source
"human", which heads every trust order, so it stands through later loads until a person changes it again.

First operation: maintain_update_entity, one change to one entity, its status (retired or active again) or one
field's value. A retirement by a person takes the entity out of every picture with its relationships, and a load
that still reports the entity leaves it retired; setting it active again hands the decision back to the sources."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from ...shared.context import RequestContext
from ...shared.errors import OperationError
from ..ports.graph import EntityRecord, GraphStore, Scope
from ..ports.objectstore import ObjectStore
from ..registry import NamedError, Operation
from ..schema import Schema
from .work import correct, known_field

STATUSES = ("active", "retired")


class UpdateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    entity_id: str = Field(min_length=1, description="The entity's id, from a search or the graph.")
    status: str = Field(default="", description="To retire the entity, or bring it back: retired or active. "
                                                "Leave blank when setting a field.")
    field: str = Field(default="", description="A field of the entity's type, as the schema names it. Leave blank "
                                               "when setting the status.")
    value: str = Field(default="", description="The value the person says is right.")


class WouldUpdate(BaseModel):
    """What the change would do, for the person to see before they commit."""
    entity_id: str
    type: str
    name: str
    change: str                     # status | field
    field: str                      # the field, or "status"
    from_value: str
    to_value: str
    links: int                      # relationships to active entities; what a retirement takes out of the pictures


class Updated(BaseModel):
    entity_id: str
    type: str
    name: str
    change: str
    field: str
    value: str
    source: str                     # human
    status: str                     # the entity's status after the change


def _entity(graph: GraphStore, scope: Scope, id: str) -> EntityRecord:
    e = graph.get_entity(scope, id)
    if e is None:
        raise OperationError("no_such_entity", f"No entity {id} in the graph; search for it first.")
    return e


def _check(schema: Schema, e: EntityRecord, inp: UpdateIn) -> tuple[str, str, str]:
    """The one change asked for: (change, field, from). Refuses none, both, an unknown status or no change."""
    if bool(inp.status) == bool(inp.field):
        raise OperationError("nothing_to_change", "Give the status to set, or one field and its value, not both.")
    if inp.status:
        if inp.status not in STATUSES:
            raise OperationError("nothing_to_change", f"The status is one of {', '.join(STATUSES)}.")
        now = str(e.fields.get("status", ""))
        if now == inp.status:
            raise OperationError("nothing_to_change", f"{e.fields.get('name', e.id)} is already {now}.")
        return "status", "status", now
    known_field(schema, e, inp.field)
    now = e.fields.get(inp.field, "")
    now = now if isinstance(now, str) else str(now)
    if now == inp.value:
        raise OperationError("nothing_to_change", f"{inp.field} of {e.fields.get('name', e.id)} is already that.")
    return "field", inp.field, now


def preview_update(graph: GraphStore, schema: Schema):
    def run(ctx: RequestContext, inp: UpdateIn) -> WouldUpdate:
        scope = Scope(ctx.client_id, ctx.scope)
        e = _entity(graph, scope, inp.entity_id)
        change, field, before = _check(schema, e, inp)
        return WouldUpdate(entity_id=e.id, type=e.type, name=str(e.fields.get("name", "")), change=change, field=field,
                           from_value=before, to_value=inp.status or inp.value,
                           links=graph.link_counts(scope, [e.id]).get(e.id, 0))
    return run


def update_entity(graph: GraphStore, workspace: ObjectStore, schema: Schema):
    def run(ctx: RequestContext, inp: UpdateIn) -> Updated:
        scope = Scope(ctx.client_id, ctx.scope)
        e = _entity(graph, scope, inp.entity_id)
        change, field, _ = _check(schema, e, inp)
        if change == "status":
            graph.set_status(scope, e.id, inp.status)
            value = inp.status
        else:
            value = correct(graph, workspace, schema, scope, e, inp.field, inp.value).value
        after = _entity(graph, scope, e.id)
        return Updated(entity_id=e.id, type=e.type, name=str(after.fields.get("name", "")), change=change, field=field,
                       value=value, source="human", status=str(after.fields.get("status", "")))
    return run


def operations(graph: GraphStore, workspace: ObjectStore, schema: Schema) -> list[Operation]:
    return [
        Operation(
            name="maintain_update_entity",
            version=1,
            group="Maintain",
            description=("Proposes one change to one entity for the person to commit on the canvas: retire it "
                         "(status retired) when the user says it no longer exists or is not valid, bring it back "
                         "(status active), or set one field to the value the user gives. Search for the entity "
                         "first to get its id. The tool answers with what the change would do, not with the "
                         "change: nothing moves until the person commits it in the panel. A retirement takes the "
                         "entity out of every picture with its relationships and stands through later loads; a "
                         "field set this way is recorded as the person's and stands through later loads too"),
            input_model=UpdateIn,
            output_model=Updated,
            kind="write",
            risk_tier="confirm",
            preview=preview_update(graph, schema),
            audit_event="entity_updated",
            display_hint="entity",
            errors=(NamedError("no_such_entity", "No entity with that id; search first."),
                    NamedError("no_such_field", "The entity's type has no such field."),
                    NamedError("nothing_to_change", "No change asked for, or the entity is already so.")),
            handler=update_entity(graph, workspace, schema),
        ),
    ]
