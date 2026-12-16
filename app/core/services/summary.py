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
        leads_to=("mapping_list_sources",),   # a count of what reached the graph, then what the lake holds
        description=("How many entities of each type the graph holds, by kind, which sources loaded them and when "
                     "the last load ran. The right call for what is in the graph now or how much of something there "
                     "is. Its sources are the ones whose data reached the graph. For the sources the lake holds, the "
                     "templates and the mappings, loaded or not, read mapping_list_sources, which this result leads "
                     "to. Asked to list data with no word on which kind, ask whether inventory data or incidents "
                     "data is meant before reading anything, since the two are in different tools: inventory data is "
                     "mapping_list_sources, incidents data is incident_list_tickets. Asked to load a dataset or "
                     "inventory data, read mapping_list_sources and stop: a load is started by the person on that "
                     "listing, by ticking the dataset. Asked to load data with no word on which kind, ask the same "
                     "question first; incidents data loads are not available yet. Not for what the workspace "
                     "holds, has onboarded, loaded or drafted: admin_get_workspace holds that, and this tool cannot see it. Worth "
                     "saying from it: the largest type or the one notable thing."),
        input_model=CountIn,
        output_model=GraphOut,
        kind="read",
        risk_tier="direct",
        audit_event="graph_counted",
        display_hint="counts",
        errors=(),
        handler=count_entities(graph, workspace, schema),
    )
