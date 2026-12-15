"""Data quality: what the graph is missing, what in it looks like the same thing twice, and what the sources have
stopped reporting. Three reads, nothing written; editors, reviewers and administrators see them.

quality_get_coverage counts, per type and kind, how many entities carry each of the kind's fields and how many have
no relationship at all; a type without kinds is one block. quality_list_duplicates is the match rules' pairs across sources that nobody has judged or
decided, as review_list_candidates finds them, without the review's own actions. quality_list_stale is the
entities a source has stopped reporting: retired by a load, not by a person, with what still points at them."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from ...shared.context import RequestContext
from ...shared.errors import OperationError
from ..ports.graph import GraphStore, Scope, all_entities
from ..ports.objectstore import ObjectStore
from ..registry import NamedError, Operation, OutputBudget
from ..schema import Schema
from .typed import naming_types
from .explore import Entity, SearchOut
from .review import find_candidates
from .trust import HUMAN


class TypeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: str = Field(default="", description="One entity type of the schema; blank for every type.")


class PageIn(TypeIn):
    limit: int = Field(default=20, ge=1, le=200, description="How many to return; the total found is reported.")
    offset: int = Field(default=0, ge=0, description="How many to skip, for the next page; the total is reported.")


class FieldCoverage(BaseModel):
    field: str
    required: bool
    filled: int                     # entities of the type that carry a value
    share: float                    # filled over total, 0 to 1


class TypeCoverage(BaseModel):
    type: str
    kind: str                       # one block per kind of the type; "" for a type without kinds
    total: int                      # active entities of the type and kind
    unlinked: int                   # of them, with no relationship to an active entity
    fields: list[FieldCoverage]     # the fields that kind has


class CoverageOut(BaseModel):
    type: str
    types: list[TypeCoverage]


def _type(schema: Schema, type: str) -> None:
    if type and type not in schema.entity_types:
        raise OperationError("no_such_type", f"{type} is not an entity type; the types are {', '.join(schema.entity_types)}.")


def get_coverage(graph: GraphStore, schema: Schema):
    def run(ctx: RequestContext, inp: TypeIn) -> CoverageOut:
        _type(schema, inp.type)
        scope = Scope(ctx.client_id, ctx.scope)
        out = []
        for type, t in schema.entity_types.items():
            if inp.type and type != inp.type:
                continue
            all = all_entities(graph, scope, type=type)
            if not all:
                continue
            counts = graph.link_counts(scope, [e.id for e in all])
            required = {f for f, fd in t.fields.items() if fd.required}
            for kind in (t.kind_values() or [""]):
                entities = [e for e in all if str(e.fields.get("kind", "")) == kind] if kind else all
                if not entities:
                    continue
                fields = []
                for f in t.field_names(kind or None):
                    if f == "kind":
                        continue
                    filled = sum(1 for e in entities if e.fields.get(f) not in (None, "", [], {}))
                    fields.append(FieldCoverage(field=f, required=f in required, filled=filled, share=round(filled / len(entities), 3)))
                out.append(TypeCoverage(type=type, kind=kind, total=len(entities),
                                        unlinked=sum(1 for e in entities if not counts.get(e.id)), fields=fields))
        return CoverageOut(type=inp.type, types=out)
    return run


class Twin(BaseModel):
    id: str
    name: str
    kind: str
    sources: list[str]


class Duplicate(BaseModel):
    type: str
    rule: list[str]                 # the fields the schema rule compares
    a: Twin
    b: Twin
    judgement: str                  # the assistant's judgement waiting on a person, or "" when nobody has judged


class DuplicatesOut(BaseModel):
    type: str
    total: int                      # pairs found, of which up to `limit` are listed from `offset` on
    offset: int = 0
    duplicates: list[Duplicate]


def list_duplicates(graph: GraphStore, workspace: ObjectStore, schema: Schema):
    def run(ctx: RequestContext, inp: PageIn) -> DuplicatesOut:
        _type(schema, inp.type)
        found = find_candidates(graph, workspace, schema, Scope(ctx.client_id, ctx.scope), inp.type)
        return DuplicatesOut(type=inp.type, total=len(found), offset=inp.offset, duplicates=[
            Duplicate(type=c.type, rule=c.rule, a=Twin(id=c.a.id, name=c.a.name, kind=c.a.kind, sources=c.a.sources),
                      b=Twin(id=c.b.id, name=c.b.name, kind=c.b.kind, sources=c.b.sources),
                      judgement=c.proposal.judgement if c.proposal else "")
            for c in found[inp.offset:inp.offset + inp.limit]])
    return run


def list_stale(graph: GraphStore, schema: Schema):
    def run(ctx: RequestContext, inp: PageIn) -> SearchOut:
        _type(schema, inp.type)
        scope = Scope(ctx.client_id, ctx.scope)
        stale = []
        for type in schema.entity_types:
            if inp.type and type != inp.type:
                continue
            stale += [e for e in all_entities(graph, scope, type=type, status="retired") if e.fields.get("status_by") != HUMAN]
        counts = graph.link_counts(scope, [e.id for e in stale]) if stale else {}
        stale.sort(key=lambda e: (str(e.fields.get("last_seen_run", "")), str(e.fields.get("name", ""))))
        return SearchOut(query="stale", total=len(stale), offset=inp.offset, proposals=[], pairs=[], entities=[
            Entity(id=e.id, type=e.type, kind=str(e.fields.get("kind", "")), name=str(e.fields.get("name", "")),
                   status=str(e.fields.get("status", "")), source_keys=list(e.fields.get("source_keys", [])),
                   source_names=list(e.fields.get("source_names", [])), links=counts.get(e.id, 0))
            for e in stale[inp.offset:inp.offset + inp.limit]])
    return run


def operations(graph: GraphStore, workspace: ObjectStore, schema: Schema) -> list[Operation]:
    no_type = (NamedError("no_such_type", "The schema has no such entity type."),)
    return [
        Operation(
            name="quality_get_coverage",
            version=1,
            group="Data quality",
            loading="core",
            description=("Returns, per entity type and kind, how many active entities there are, how many of them have"
                         " no relationship at all, and for each of the kind's fields how many carry a value and the "
                         "share, with required fields marked; one type when named. Use when the user asks what is "
                         "missing, how complete the graph is, or which fields the sources do not give; worth saying: "
                         "the weakest fields."),
            input_model=naming_types(TypeIn, schema),
            output_model=CoverageOut,
            kind="read",
            risk_tier="direct",
            audit_event="coverage_read",
            display_hint="coverage",
            errors=no_type,
            handler=get_coverage(graph, schema),
        ),
        Operation(
            name="quality_list_duplicates",
            version=1,
            group="Data quality",
            loading="core",
            description=("Returns the pairs of entities across sources that the schema's match rules say look like the"
                         " same thing and nobody has decided: both entities with their sources, the rule that paired "
                         "them, and the assistant's judgement when one waits on a person; one type when named. Use "
                         "when the user asks what is duplicated or which entities may be one thing. This only lists; "
                         "to judge a pair, propose a match."),
            input_model=naming_types(PageIn, schema),
            output_budget=OutputBudget(limit=200),
            output_model=DuplicatesOut,
            kind="read",
            risk_tier="direct",
            audit_event="duplicates_read",
            display_hint="duplicates",
            errors=no_type,
            handler=list_duplicates(graph, workspace, schema),
        ),
        Operation(
            name="quality_list_stale",
            version=1,
            group="Data quality",
            loading="core",
            description=("Returns the entities a source has stopped reporting: retired by a load, not by a person, "
                         "oldest first, each with how many active entities still point at it; one type when named. Use"
                         " when the user asks what is stale, what has gone from the sources, or what still depends on "
                         "something that is gone; worth saying: the count and what still depends on something gone."),
            input_model=naming_types(PageIn, schema),
            output_budget=OutputBudget(limit=200),
            output_model=SearchOut,
            kind="read",
            risk_tier="direct",
            audit_event="stale_read",
            display_hint="entities",
            errors=no_type,
            handler=list_stale(graph, schema),
        ),
    ]
