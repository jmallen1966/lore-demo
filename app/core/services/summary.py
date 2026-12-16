"""explore_count_entities: what the graph holds, by type, kind and source, and when it was last loaded."""
from __future__ import annotations


from pydantic import BaseModel, ConfigDict

from ...shared.context import RequestContext
from ..ports.graph import GraphStore, Scope
from ..ports.objectstore import ObjectStore
from ..registry import Operation
from ..schema import Schema



class CountIn(BaseModel):
    model_config = ConfigDict(extra="forbid")


class KindCount(BaseModel):
    kind: str                       # blank for a type without kinds
    count: int


class TypeCount(BaseModel):
    type: str
    count: int
    kinds: list[KindCount]          # most numerous first
    sources: list[str]              # the sources that loaded entities of the type, most entities first


class GraphOut(BaseModel):
    entities: int
    last_load: str                  # the newest run id across every dataset, blank when nothing was loaded
    types: list[TypeCount]          # in the schema's order; types with nothing are left out


def count_entities(graph: GraphStore, workspace: ObjectStore, schema: Schema):
    def run(ctx: RequestContext, inp: CountIn) -> GraphOut:
        scope = Scope(ctx.client_id, ctx.scope)
        tally = graph.tally(scope)
        order = list(schema.entity_types) + sorted(t for t in tally if t not in schema.entity_types)
        types = [TypeCount(type=t, count=sum(tally[t].kinds.values()),
                           kinds=[KindCount(kind=k, count=n) for k, n in tally[t].kinds.items()],
                           sources=list(tally[t].sources))
                 for t in order if t in tally]
        runs = [o.key.split("/")[3] for o in workspace.list("loads/") if o.key.endswith("/run.json") and o.key.count("/") == 4]
        return GraphOut(entities=sum(t.count for t in types), last_load=max(runs, default=""), types=types)
    return run


def explore_count_entities(graph: GraphStore, workspace: ObjectStore, schema: Schema) -> Operation:
    return Operation(
        name="explore_count_entities",
        version=1,
        group="Explore",
        loading="core",
        leads_to=("explore_list_inventory",),   # a count of what reached the graph, then what the lake holds
        description=("Returns a summary of what is currently loaded in the graph. The result gives the total number of "
                     "entities, the most recent load run as an id that is the UTC time it started, and, for each "
                     "entity type with at least one entity: its count, the breakdown by kind, the type's "
                     "sub-classification, and the sources whose loads produced it. Use this when the user asks how "
                     "many entities of a type exist or what the graph contains right now. It takes no parameters and "
                     "returns totals only; it cannot filter or return individual entities, which "
                     "explore_search_entities does. It covers loaded data only. For the lake's datasets and their "
                     "mappings, whether or not they have been loaded, use explore_list_inventory."),
        input_model=CountIn,
        output_model=GraphOut,
        kind="read",
        risk_tier="direct",
        audit_event="graph_counted",
        display_hint="counts",
        errors=(),
        handler=count_entities(graph, workspace, schema),
    )
