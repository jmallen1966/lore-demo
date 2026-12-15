"""Maintain: a person changes the graph by hand, through the assistant. Each operation is confirm tier: the call
proposes with a preview, and the person commits it on the canvas. What a person sets is recorded under the source
"human", which heads every trust order, so it stands through later loads until a person changes it again.

maintain_update_entity is one change to one entity, its status (retired or active again) or the values of one or
more fields, each shown old and new before the person commits. A
retirement by a person takes the entity out of every picture with its relationships, and a load that still reports
the entity leaves it retired; setting it active again hands the decision back to the sources.

maintain_delete_relationship is a person's word that one relationship is wrong. It is not deleted: it stays with a
removed mark, so what the sources said is kept, a load that still reports it leaves it removed, and every read
leaves it out.

maintain_create_entity adds something no source has, under the human source with the core's own id as its key;
the preview shows the entities of the type whose names look the same, so a duplicate is in front of the person
before they commit."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from pydantic import BaseModel, ConfigDict, Field

from ...shared.context import RequestContext
from ...shared.errors import OperationError
from ..ports.graph import EntityRecord, GraphStore, Scope, fold_name
from ..ports.objectstore import ObjectStore
from ..registry import NamedError, Operation, PROPOSAL
from ..schema import Schema
from .typed import naming_types
from .trust import HUMAN, order, trust_table
from .work import correct, known_field

STATUSES = ("active", "retired")


class UpdateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    entity_id: str = Field(min_length=1, description="The entity's id, from a search or the graph.")
    status: str = Field(default="", description="To retire the entity, or bring it back: retired or active. "
                                                "Leave blank when setting a field.")
    field: str = Field(default="", description="A field of the entity's type, as the schema names it. Leave blank "
                                               "when setting the status or using fields.")
    value: str = Field(default="", description="The value the person says is right.")
    fields: dict[str, str] = Field(default_factory=dict, description="Several fields at once, by the schema's "
                                                                     "names, with their values; one proposal "
                                                                     "carries them all.")


class FieldChange(BaseModel):
    field: str                      # the field, or "status"
    from_value: str
    to_value: str


class WouldUpdate(BaseModel):
    """What the change would do, for the person to see before they commit."""
    title: str                      # in a few words: the card's title
    entity_id: str
    type: str
    name: str
    change: str                     # status | fields
    changes: list[FieldChange]      # the status, or each field, old and new
    links: int                      # relationships to active entities; what a retirement takes out of the pictures


class DeleteLinkIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: str = Field(min_length=1, description="The relationship type as the schema names it, such as DEPENDS_ON.")
    from_id: str = Field(min_length=1, description="The id of the entity the relationship goes from.")
    to_id: str = Field(min_length=1, description="The id of the entity it goes to.")


class WouldRemove(BaseModel):
    """What the removal would take out of the pictures."""
    title: str
    type: str
    from_id: str
    from_name: str
    to_id: str
    to_name: str
    sources: list[str]              # which sources gave the relationship


class Removed(BaseModel):
    type: str
    from_id: str
    from_name: str
    to_id: str
    to_name: str
    source: str                     # human


class CreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: str = Field(min_length=1, description="The entity type as the schema names it, such as Service or Contact.")
    kind: str = Field(default="", description="The kind, one of the type's kinds; blank for a type without kinds.")
    name: str = Field(min_length=1, description="The name the person gives it.")
    fields: dict[str, str] = Field(default_factory=dict, description="Other fields of the type, by the schema's "
                                                                     "names, with their values.")


class SameName(BaseModel):
    id: str
    name: str
    kind: str
    sources: list[str]


class WouldCreate(BaseModel):
    """What would be created, and what already carries a name like it."""
    title: str
    type: str
    kind: str
    name: str
    fields: dict[str, str]
    same_name: list[SameName]       # entities of the type whose names look the same; a duplicate in waiting


class Created(BaseModel):
    entity_id: str
    type: str
    kind: str
    name: str
    fields: dict[str, str]
    source: str                     # human


class Updated(BaseModel):
    entity_id: str
    type: str
    name: str
    change: str                     # status | fields
    fields: dict[str, str]          # what was set: the status, or each field's new value
    source: str                     # human
    status: str                     # the entity's status after the change


def _entity(graph: GraphStore, scope: Scope, id: str) -> EntityRecord:
    e = graph.get_entity(scope, id)
    if e is None:
        raise OperationError("no_such_entity", f"No entity {id} in the graph; search for it first.")
    return e


def _check(schema: Schema, e: EntityRecord, inp: UpdateIn) -> tuple[str, list[FieldChange]]:
    """The change asked for: the status, or the fields, each old and new. Refuses none, both, an unknown status, a
    field the type lacks, and a value the entity already has."""
    wanted = {**inp.fields, **({inp.field: inp.value} if inp.field else {})}
    if bool(inp.status) == bool(wanted):
        raise OperationError("nothing_to_change", "Give the status to set, or fields and their values, not both.")
    who = e.fields.get("name", e.id)
    if inp.status:
        if inp.status not in STATUSES:
            raise OperationError("nothing_to_change", f"The status is one of {', '.join(STATUSES)}.")
        now = str(e.fields.get("status", ""))
        if now == inp.status:
            raise OperationError("nothing_to_change", f"{who} is already {now}.")
        return "status", [FieldChange(field="status", from_value=now, to_value=inp.status)]
    changes = []
    for field, value in wanted.items():
        known_field(schema, e, field)
        now = e.fields.get(field, "")
        now = now if isinstance(now, str) else str(now)
        if now == value:
            raise OperationError("nothing_to_change", f"{field} of {who} is already that.")
        changes.append(FieldChange(field=field, from_value=now, to_value=value))
    return "fields", changes


def preview_update(graph: GraphStore, schema: Schema):
    def run(ctx: RequestContext, inp: UpdateIn) -> WouldUpdate:
        scope = Scope(ctx.client_id, ctx.scope)
        e = _entity(graph, scope, inp.entity_id)
        change, changes = _check(schema, e, inp)
        name = str(e.fields.get("name", ""))
        if change == "status":
            title = f"Retire {name}" if inp.status == "retired" else f"Bring {name} back"
        elif len(changes) == 1:
            title = f"Set {changes[0].field} of {name} to {changes[0].to_value}"
        else:
            fields = [c.field for c in changes]
            title = f"Set {', '.join(fields[:-1])} and {fields[-1]} of {name}"
        return WouldUpdate(title=title, entity_id=e.id, type=e.type, name=name, change=change, changes=changes,
                           links=graph.link_counts(scope, [e.id]).get(e.id, 0))
    return run


def update_entity(graph: GraphStore, workspace: ObjectStore, schema: Schema):
    def run(ctx: RequestContext, inp: UpdateIn) -> Updated:
        scope = Scope(ctx.client_id, ctx.scope)
        e = _entity(graph, scope, inp.entity_id)
        change, changes = _check(schema, e, inp)
        if change == "status":
            graph.set_status(scope, e.id, inp.status)
        else:
            correct(graph, workspace, schema, scope, e, {c.field: c.to_value for c in changes})
        after = _entity(graph, scope, e.id)
        return Updated(entity_id=e.id, type=e.type, name=str(after.fields.get("name", "")), change=change,
                       fields={c.field: c.to_value for c in changes}, source="human", status=str(after.fields.get("status", "")))
    return run


def _link(graph: GraphStore, scope: Scope, inp: DeleteLinkIn) -> tuple[EntityRecord, EntityRecord, list[str]]:
    """Both ends and the relationship's sources; refuses when either end or the relationship is missing."""
    a, b = _entity(graph, scope, inp.from_id), _entity(graph, scope, inp.to_id)
    for l in graph.links(scope, [a.id], types=(inp.type,)).get(a.id, []):
        if l.direction == "out" and l.other.id == b.id:
            return a, b, [str(s) for s in l.properties.get("sources", [])]
    raise OperationError("no_such_relationship", f"No {inp.type} relationship from {a.fields.get('name', a.id)} to "
                                                 f"{b.fields.get('name', b.id)}; read either entity to see its relationships.")


def preview_delete_link(graph: GraphStore):
    def run(ctx: RequestContext, inp: DeleteLinkIn) -> WouldRemove:
        a, b, sources = _link(graph, Scope(ctx.client_id, ctx.scope), inp)
        a_name, b_name = str(a.fields.get("name", "")), str(b.fields.get("name", ""))
        return WouldRemove(title=f"Remove {inp.type} from {a_name} to {b_name}", type=inp.type, from_id=a.id,
                           from_name=a_name, to_id=b.id, to_name=b_name, sources=sources)
    return run


def delete_link(graph: GraphStore):
    def run(ctx: RequestContext, inp: DeleteLinkIn) -> Removed:
        scope = Scope(ctx.client_id, ctx.scope)
        a, b, _ = _link(graph, scope, inp)
        graph.remove_link(scope, inp.type, a.id, b.id)
        return Removed(type=inp.type, from_id=a.id, from_name=str(a.fields.get("name", "")), to_id=b.id,
                       to_name=str(b.fields.get("name", "")), source="human")
    return run


def _shape(schema: Schema, inp: CreateIn) -> dict[str, str]:
    """The fields as the graph takes them, checked against the type and its kind."""
    if inp.type not in schema.entity_types:
        raise OperationError("no_such_type", f"The schema has no type {inp.type}; its types are "
                                             f"{', '.join(schema.entity_types)}.")
    t = schema.entity_types[inp.type]
    kinds = t.kind_values()
    if kinds and inp.kind not in kinds:
        raise OperationError("no_such_kind", f"{inp.type} is one of {', '.join(kinds)}; say which.")
    if not kinds and inp.kind:
        raise OperationError("no_such_kind", f"{inp.type} has no kinds.")
    known = t.field_names(inp.kind or None)
    for f in inp.fields:
        if f not in known or f in ("kind", "name"):
            raise OperationError("no_such_field", f"{inp.type} has no field {f}; its fields are {', '.join(known)}.")
    fields = {**inp.fields, "name": inp.name}
    if inp.kind:
        fields["kind"] = inp.kind
    return fields


def _alike(graph: GraphStore, scope: Scope, inp: CreateIn) -> list[SameName]:
    key = fold_name(inp.name)
    _, hits = graph.search(scope, inp.name, type=inp.type, limit=5)
    return [SameName(id=e.id, name=str(e.fields.get("name", "")), kind=str(e.fields.get("kind", "")),
                     sources=list(dict.fromkeys(k.split(":")[0] for k in e.fields.get("source_keys", []))))
            for e in hits if key and key in str(e.fields.get("name_key", fold_name(e.fields.get("name"))))]


def preview_create(graph: GraphStore, schema: Schema):
    def run(ctx: RequestContext, inp: CreateIn) -> WouldCreate:
        scope = Scope(ctx.client_id, ctx.scope)
        _shape(schema, inp)
        title = " ".join(x for x in ("Create", inp.kind, inp.type.lower(), inp.name) if x)
        return WouldCreate(title=title, type=inp.type, kind=inp.kind, name=inp.name, fields=dict(inp.fields),
                           same_name=_alike(graph, scope, inp))
    return run


def create_entity(graph: GraphStore, workspace: ObjectStore, schema: Schema):
    def run(ctx: RequestContext, inp: CreateIn) -> Created:
        scope = Scope(ctx.client_id, ctx.scope)
        fields = _shape(schema, inp)
        id = uuid.uuid4().hex
        graph.upsert_entity(scope, id, inp.type, fields, HUMAN, id, datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"),
                            order(trust_table(workspace), inp.type))
        return Created(entity_id=id, type=inp.type, kind=inp.kind, name=inp.name, fields=dict(inp.fields), source=HUMAN)
    return run


def operations(graph: GraphStore, workspace: ObjectStore, schema: Schema) -> list[Operation]:
    return [
        Operation(
            name="maintain_update_entity",
            version=1,
            group="Maintain",
            loading="deferred",   # reached by reference from the entity reads (core rule, 2026-12-15)
            description=("Proposes one change to one entity: retire it (status retired) when the user says it no "
                         "longer exists or is not valid, bring it back (status active), or set one field, or several "
                         "in the fields map, to the values the user gives, a description the user asked you to write "
                         "included. Search for the entity first to get its id. "
                         + PROPOSAL
                         + " A retirement takes the entity out of every picture with its relationships and stands "
                         "through later loads; a field set this way is recorded as the person's and stands through "
                         "later loads too."),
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
        Operation(
            name="maintain_delete_relationship",
            version=1,
            group="Maintain",
            loading="deferred",   # reached by reference from the entity reads (core rule, 2026-12-15)
            description=("Proposes the removal of one relationship, when the user says a dependency, an ownership or "
                         "another link is wrong. Read the entity first: its relationships give the type, the direction"
                         " and the far end's id. "
                         + PROPOSAL
                         + " The relationship then drops out of every picture and stays out through later loads; what "
                         "the sources said is kept."),
            input_model=naming_types(DeleteLinkIn, schema, relationship=True),
            output_model=Removed,
            kind="write",
            risk_tier="confirm",
            preview=preview_delete_link(graph),
            audit_event="relationship_removed",
            display_hint="entity",
            errors=(NamedError("no_such_entity", "No entity with that id; search first."),
                    NamedError("no_such_relationship", "No relationship of that type between the two, that way round.")),
            handler=delete_link(graph),
        ),
        Operation(
            name="maintain_create_entity",
            version=1,
            group="Maintain",
            loading="deferred",   # reached by reference from the entity reads (core rule, 2026-12-15)
            description=("Proposes a new entity, when the user says something exists that no source has: its type, its"
                         " kind where the type has kinds, its name and any other fields by the schema's names. Search "
                         "for the name first, and read the schema when unsure of the type's kinds and fields. "
                         + PROPOSAL
                         + " The answer also lists the entities of the type whose names look the same: say so in a line,"
                         " since the person may mean one of those. The entity is recorded under the human source with "
                         "Lore's own id as its key, and no load touches it."),
            input_model=naming_types(CreateIn, schema),
            output_model=Created,
            kind="write",
            risk_tier="confirm",
            preview=preview_create(graph, schema),
            audit_event="entity_created",
            display_hint="entity",
            errors=(NamedError("no_such_type", "The schema has no such entity type."),
                    NamedError("no_such_kind", "The kind is not one of the type's kinds."),
                    NamedError("no_such_field", "The type has no such field.")),
            handler=create_entity(graph, workspace, schema),
        ),
    ]
