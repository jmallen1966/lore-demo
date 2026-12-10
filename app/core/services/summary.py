"""explore_count_entities: what the graph holds, by type, kind and source, and when it was last loaded."""
from __future__ import annotations

from collections import Counter

from pydantic import BaseModel, ConfigDict

from ...shared.context import RequestContext
from ..ports.graph import GraphStore, Scope
from ..ports.objectstore import ObjectStore
from ..registry import Operation
from ..schema import Schema

SCAN = 100_000          # entities looked at; a counting port method replaces this when graphs grow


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
        _, entities = graph.search(scope, "", limit=SCAN)
        kinds: dict[str, Counter[str]] = {}
        sources: dict[str, Counter[str]] = {}
        for e in entities:
            kinds.setdefault(e.type, Counter())[str(e.fields.get("kind", ""))] += 1
            for s in {k.split(":")[0] for k in e.fields.get("source_keys", [])}:
                sources.setdefault(e.type, Counter())[s] += 1
        order = list(schema.entity_types) + sorted(t for t in kinds if t not in schema.entity_types)
        types = [TypeCount(type=t, count=sum(kinds[t].values()),
                           kinds=[KindCount(kind=k, count=n) for k, n in kinds[t].most_common()],
                           sources=[s for s, _ in sources.get(t, Counter()).most_common()])
                 for t in order if t in kinds]
        runs = [o.key.split("/")[3] for o in workspace.list("loads/") if o.key.endswith("/run.json") and o.key.count("/") == 4]
        return GraphOut(entities=len(entities), last_load=max(runs, default=""), types=types)
    return run


def explore_count_entities(graph: GraphStore, workspace: ObjectStore, schema: Schema) -> Operation:
    return Operation(
        name="explore_count_entities",
        version=1,
        group="Explore",
        loading="core",
        description=("What the graph holds: how many entities of each type, by kind, which sources loaded them, "
                     "and when the last load ran. Use when the user asks what is in the graph, what Lore knows, "
                     "or how much of something there is; the canvas shows one row per type. Reads the graph and "
                     "the run ids under workspace/loads/."),
        input_model=CountIn,
        output_model=GraphOut,
        kind="read",
        risk_tier="direct",
        audit_event="graph_counted",
        display_hint="counts",
        errors=(),
        handler=count_entities(graph, workspace, schema),
    )
