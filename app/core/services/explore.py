"""Explore: read the organisation graph (architecture.md, section 9).

explore_search_entities: find entities by name, by the name a source gives them, or by a source's own id, narrowed
by type and source. Reads the graph through the GraphStore port; nothing else.
"""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from ...shared.context import RequestContext
from ...shared.errors import OperationError
from ..ports.graph import GraphStore, Scope
from ..registry import NamedError, Operation
from ..schema import Schema


class SearchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=1, description="Text to find: part of a name, part of the name a source gives "
                                                 "the entity, or a source's own id for it. Case does not matter.")
    type: str = Field(default="", description="One entity type of the schema, to search that type only.")
    source: str = Field(default="", description="A source, to find only entities it loaded.")
    include_retired: bool = Field(default=False, description="Also return entities no longer seen by their source.")
    limit: int = Field(default=20, ge=1, le=200, description="How many to return; the total found is reported.")


class Entity(BaseModel):
    id: str
    type: str
    kind: str
    name: str
    status: str
    source_keys: list[str]          # "<source>:<id>", paired by position with source_names
    source_names: list[str]


class SearchOut(BaseModel):
    query: str
    total: int                      # how many matched, of which up to `limit` are listed
    entities: list[Entity]


def search_entities(graph: GraphStore, schema: Schema):
    def run(ctx: RequestContext, inp: SearchIn) -> SearchOut:
        if inp.type and inp.type not in schema.entity_types:
            raise OperationError("no_such_type", f"{inp.type} is not an entity type; the types are "
                                                 f"{', '.join(schema.entity_types)}.")
        total, hits = graph.search(Scope(ctx.client_id, ctx.scope), inp.query, inp.type, inp.source,
                                   inp.include_retired, inp.limit)
        return SearchOut(query=inp.query, total=total, entities=[
            Entity(id=e.id, type=e.type, kind=str(e.fields.get("kind", "")), name=str(e.fields.get("name", "")),
                   status=str(e.fields.get("status", "")), source_keys=list(e.fields.get("source_keys", [])),
                   source_names=list(e.fields.get("source_names", []))) for e in hits])
    return run


def explore_search_entities(graph: GraphStore, schema: Schema) -> Operation:
    return Operation(
        name="explore_search_entities",
        version=1,
        group="Explore",
        description=("Finds entities in the graph by name, by the name a source gives them, or by a source's own "
                     "id for them, such as a ServiceNow sys_id: each with its type, kind, status and the source "
                     "keys and names it was loaded under, paired by position. Narrow by type or source when "
                     "asked. Use to answer which services, teams, people or agreements exist, to find the entity "
                     "a question is about before reading more of it, and to tell whether two sources gave the "
                     "same thing. Reads the graph."),
        input_model=SearchIn,
        output_model=SearchOut,
        kind="read",
        risk_tier="direct",
        audit_event="entities_searched",
        display_hint="entities",
        errors=(NamedError("no_such_type", "The type is not in the schema; the message lists the types."),),
        handler=search_entities(graph, schema),
    )
