"""Explore: read the organisation graph (architecture.md, section 9).

explore_search_entities: find entities by name, by the name a source gives them, or by a source's own id, narrowed
by type and source.

explore_get_entity: everything one entity carries, with every relationship in both directions and the entity at
the far end of each.

Both read the graph through the GraphStore port; nothing else.
"""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ...shared.context import RequestContext
from ...shared.errors import OperationError
from ..ports.graph import EntityRecord, GraphStore, Scope
from ..ports.objectstore import ObjectStore
from .review import Proposal, decided_between, open_proposals, open_proposals_among, unjudged_pairs
from .trust import trust_table
from .work import Conflict, ConfirmationOut, confirmation_of, conflicts, latest_records
from ..registry import NamedError, Operation, OutputBudget
from ..schema import Schema
from .typed import naming_types


class SearchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(default="", description="Text to find: part of a name, part of the name a source gives "
                                               "the entity, or a source's own id for it. Case does not matter. "
                                               "Blank with a type lists that type.")
    type: str = Field(default="", description="One entity type of the schema, to search that type only, or to "
                                              "list it when the query is blank.")
    source: str = Field(default="", description="A source, to find only entities it loaded.")
    include_retired: bool = Field(default=False, description="Also return entities no longer seen by their source.")
    limit: int = Field(default=20, ge=1, le=200, description="How many to return; the total found is reported.")
    offset: int = Field(default=0, ge=0, description="How many to skip, for the next page; the total is reported.")

    @model_validator(mode="after")
    def _text_or_type(self):
        if not self.query.strip() and not self.type:
            raise ValueError("give text to find, or a type to list")
        return self


class Entity(BaseModel):
    id: str
    type: str
    kind: str
    name: str
    status: str
    source_keys: list[str]          # "<source>:<id>", paired by position with source_names
    source_names: list[str]
    links: int = 0                  # relationships, both directions


class Pair(BaseModel):
    a_id: str
    b_id: str
    rule: list[str]                 # the schema rule that makes them look alike


class SearchOut(BaseModel):
    query: str
    total: int                      # how many matched, of which up to `limit` are listed from `offset` on
    offset: int = 0
    entities: list[Entity]
    proposals: list[Proposal]       # undecided match proposals between two of the entities listed
    pairs: list[Pair]               # entities listed that look alike across sources and nobody has judged


def search_entities(graph: GraphStore, schema: Schema, workspace: ObjectStore):
    def run(ctx: RequestContext, inp: SearchIn) -> SearchOut:
        if inp.type and inp.type not in schema.entity_types:
            raise OperationError("no_such_type", f"{inp.type} is not an entity type; the types are "
                                                 f"{', '.join(schema.entity_types)}.")
        scope = Scope(ctx.client_id, ctx.scope)
        total, hits = graph.search(scope, inp.query, inp.type, inp.source, inp.include_retired, inp.limit, inp.offset)
        counts = graph.link_counts(scope, [e.id for e in hits])
        return SearchOut(query=inp.query, total=total, offset=inp.offset, entities=[
            Entity(id=e.id, type=e.type, kind=str(e.fields.get("kind", "")), name=str(e.fields.get("name", "")),
                   status=str(e.fields.get("status", "")), source_keys=list(e.fields.get("source_keys", [])),
                   source_names=list(e.fields.get("source_names", [])), links=counts.get(e.id, 0)) for e in hits],
            proposals=open_proposals_among(workspace, [e.id for e in hits]),
            pairs=[Pair(a_id=a, b_id=b, rule=rule) for a, b, rule in unjudged_pairs(workspace, schema, hits)])
    return run


class GetEntityIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    entity_id: str = Field(min_length=1, description="The entity's id, as a search result gives it.")


class Relationship(BaseModel):
    type: str
    direction: str                  # "out": this entity is the from end; "in": it is the to end
    other_id: str
    other_type: str
    other_name: str
    other_sources: list[str]        # the sources the far end was loaded from, in the order its keys were added
    sources: list[str]              # the sources that gave this relationship
    properties: dict[str, Any]      # the relationship's own properties


class NotThis(BaseModel):
    id: str
    name: str
    decision: str = ""              # in words: a person judged this entity and that one not the same thing, by whom and when
    decided_by: str = ""
    decided_at: str = ""


def not_this_of(workspace: ObjectStore, graph: GraphStore, scope: Scope, e: EntityRecord) -> list[NotThis]:
    """The entities a person has said are not this one, each with the decision said in words: a bare id under a key
    was read past (the Match evaluation's decided task, 2026-12-15), the sentence is not."""
    out = []
    for other_id in e.fields.get("not_this", []):
        other = graph.get_entity(scope, other_id)
        other_name = str(other.fields.get("name", "")) if other else other_id
        p = decided_between(workspace, e.id, other_id)
        when = f" on {p.decided_at[:4]}-{p.decided_at[4:6]}-{p.decided_at[6:8]}" if p and len(p.decided_at) >= 8 else ""
        who = f" by {p.decided_by}" if p and p.decided_by else ""
        out.append(NotThis(id=other_id, name=other_name, decided_by=p.decided_by if p else "", decided_at=p.decided_at if p else "",
                           decision=f"A person decided that {e.fields.get('name', e.id)} and {other_name} are not the same thing{who}{when}; "
                                    "the pair is not proposed again."))
    return out


class RemovedRel(BaseModel):
    """A relationship of this entity a person removed; kept out of the links and the pictures."""
    type: str
    direction: str
    other_id: str
    other_type: str
    other_name: str
    sources: list[str]


class EntityOut(Entity):
    status_by: str                  # "human" while a person's retirement stands, else ""
    removed: list[RemovedRel]       # relationships a person removed
    last_seen_run: str
    fields: dict[str, Any]          # every schema field the entity carries, beyond kind and name
    field_sources: dict[str, str]   # which source gave each field, name and kind included
    missing: list[str]              # the schema's fields for this type and kind that no source has given
    relationships: list[Relationship]
    proposals: list[Proposal]       # match proposals touching this entity that a person has not decided
    not_this: list[NotThis]         # entities a person has said are not this one, each decision said in words
    trust: list[str]                # the type's sources in order of trust; empty when none is set
    conflicts: list[Conflict] = []  # fields two sources disagree on, with every source's value
    confirmation: ConfirmationOut | None = None     # a person's confirmation, with what has moved since


SYSTEM = ("status", "status_by", "last_seen_run", "source_keys", "source_names", "field_sources", "name_key", "not_this", "kind",
          "name")


def get_entity(graph: GraphStore, schema: Schema, workspace: ObjectStore):
    def run(ctx: RequestContext, inp: GetEntityIn) -> EntityOut:
        scope = Scope(ctx.client_id, ctx.scope)
        e = graph.get_entity(scope, inp.entity_id)
        if e is None:
            raise OperationError("no_such_entity", f"No entity {inp.entity_id} in the graph; search for it first.")
        links = [Relationship(type=l.type, direction=l.direction, other_id=l.other.id, other_type=l.other.type,
                              other_name=str(l.other.fields.get("name", "")),
                              other_sources=list(dict.fromkeys(k.split(":")[0] for k in l.other.fields.get("source_keys", []))),
                              sources=list(l.properties.get("sources", [])),
                              properties={k: v for k, v in l.properties.items() if k not in ("last_seen_run", "sources")})
                 for l in graph.neighbours(scope, inp.entity_id)]
        removed = [RemovedRel(type=l.type, direction="out" if l.a.id == e.id else "in",
                              other_id=l.b.id if l.a.id == e.id else l.a.id,
                              other_type=l.b.type if l.a.id == e.id else l.a.type,
                              other_name=str((l.b if l.a.id == e.id else l.a).fields.get("name", "")),
                              sources=[str(s) for s in l.properties.get("sources", [])])
                   for l in graph.removed_links(scope, [e.id])]
        kind = str(e.fields.get("kind", ""))
        known = schema.entity_types[e.type].field_names(kind or None) if e.type in schema.entity_types else []
        gave = dict(entry.rpartition(":")[::2] for entry in e.fields.get("field_sources", []))
        return EntityOut(id=e.id, type=e.type, kind=kind, name=str(e.fields.get("name", "")),
                         status=str(e.fields.get("status", "")), status_by=str(e.fields.get("status_by", "")), removed=removed,
                         last_seen_run=str(e.fields.get("last_seen_run", "")),
                         source_keys=list(e.fields.get("source_keys", [])),
                         source_names=list(e.fields.get("source_names", [])),
                         fields={k: v for k, v in e.fields.items() if k not in SYSTEM},
                         field_sources={k: s for k, s in gave.items() if k in e.fields},
                         missing=[f for f in known if f not in e.fields], relationships=links,
                         proposals=open_proposals(workspace, e.id), trust=trust_table(workspace).get(e.type, []),
                         conflicts=conflicts(e, latest_records(workspace)) if len(set(k.split(":")[0] for k in e.fields.get("source_keys", []))) > 1 else [],
                         confirmation=confirmation_of(workspace, e, len(links)),
                         not_this=not_this_of(workspace, graph, scope, e))
    return run


def explore_get_entity(graph: GraphStore, schema: Schema, workspace: ObjectStore) -> Operation:
    return Operation(
        name="explore_get_entity",
        leads_to=("maintain_update_entity", "maintain_delete_relationship",   # an entity read, then a change to it,
                  "review_propose_match"),                                       # or a judgement on the pair just read
        version=1,
        group="Explore",
        loading="core",
        description=("Everything held about one entity: its fields with the source that gave each, the fields no "
                     "source has given, the fields its sources disagree on with every value, every relationship in"
                     " both directions, the proposals waiting on it, what a person has said it is not, and a "
                     "person's confirmation with what moved since. For a question about a field or a source value:"
                     " its repo, its tier, which source gave its name, which value stands where sources disagree, "
                     "whether anyone has confirmed it. Not for what it depends on, who owns it or what is "
                     "connected to it; explore_get_graph shows those."),
        input_model=GetEntityIn,
        output_model=EntityOut,
        kind="read",
        risk_tier="direct",
        audit_event="entity_read",
        display_hint="entity",
        errors=(NamedError("no_such_entity", "No entity has that id; search for it first."),),
        handler=get_entity(graph, schema, workspace),
    )


def explore_search_entities(graph: GraphStore, schema: Schema, workspace: ObjectStore) -> Operation:
    return Operation(
        name="explore_search_entities",
        leads_to=("maintain_create_entity",),       # a search that finds nothing, then the thing is created
        version=1,
        group="Explore",
        loading="core",
        description=("Finds entities by name, by the name a source gives them, or by a source's own id, such as a "
                     "ServiceNow sys_id. Each comes with its type, kind, status, the sources it was loaded from "
                     "and how many links it has. Also lists the pairs among the results that look like one thing "
                     "across sources and nobody has judged yet, with any proposal waiting on them: when there are "
                     "such pairs, stop here and propose a judgement on each before going further. The first call "
                     "for anything the user names, to find the entity before reading more; narrow by type or "
                     "source when asked. A blank query with a type lists that type."),
        input_model=naming_types(SearchIn, schema),
        output_model=SearchOut,
        kind="read",
        risk_tier="direct",
        audit_event="entities_searched",
        display_hint="entities",
        output_budget=OutputBudget(limit=200),
        errors=(NamedError("no_such_type", "The type is not in the schema; the message lists the types."),),
        handler=search_entities(graph, schema, workspace),
    )
