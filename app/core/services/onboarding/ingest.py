"""The Ingest group (architecture.md, section 13): the load, and the rows a load rejected.

A load is the person's Load selected on the inventory listing, one run per dataset ticked; a schedule or a script
with an administrator's token may run it too, a model never. A run executes the dataset's active mapping over the
pull named, or its newest, and writes the full result as a load, the staging copy of what the graph will hold, under
loads/<source>/<dataset>/<run id>/ as entities.jsonl, relationships.jsonl, rejects.jsonl and run.json; the run id is
the UTC time it started. A load never changes once written. The run then applies the load to the graph through the
GraphStore port: each entity is found by its source key or given a new core id and upserted, each relationship is
linked between resolved ends, and entities of the source the run did not see are retired. A record whose source key
is new starts its own entity; records from two sources meet only through a reviewed match (review.py), never in a
load. A failed apply leaves the run at status loaded with the error's kind, so it can be rerun. The inventory
listing carries each pull's run record, so a load is read back from it; the rejects are read here, each tagged with
its cause (mapping, source, or either) by the loader that wrote it (app/core/mapping/apply.py)."""
from __future__ import annotations

import uuid
from collections import Counter

from pydantic import BaseModel, ConfigDict, Field

from ....shared.context import RequestContext
from ....shared.errors import OperationError
from ....shared.lake import Lake
from ....shared.settings import Settings
from ....shared.stamps import later_than
from ...mapping import split_target
from ...mapping.apply import Result, apply, tables_from_files
from ...ports.graph import GraphStore, Scope
from ...ports.objectstore import ObjectStore
from ...ports.vector import Embedder, VectorStore
from ...registry import NamedError, Operation, OutputBudget
from ...schema import load as load_schema
from ..descriptions import description
from ..embedding import index_entities
from ..trust import order, trust_table
from .common import RejectCount, read_files, reject_counts, snapshot_files
from .mapping import Draft, current, with_status


class Run(BaseModel):
    run_id: str                 # the UTC time the run started
    source: str
    dataset: str
    snapshot: str
    mapping_version: str
    started_by: str
    status: str                 # loaded: the load is written; applied comes with the graph step
    rows_in: dict[str, int]
    entities: int
    relationships: int
    rejected: int
    by_target: dict[str, int]
    by_type: dict[str, int]
    rejects: list[RejectCount]
    created: int = 0            # the apply, once status is applied
    updated: int = 0
    linked: int = 0
    unresolved_ends: int = 0    # relationships skipped because an end matched no entity
    retired: int = 0
    indexed: int = 0            # entities whose entry in the vector index was written as the load landed
    error: str = ""             # the kind of failure when the apply did not complete


def run_key(source: str, dataset: str, run_id: str, name: str) -> str:
    return f"loads/{source}/{dataset}/{run_id}/{name}"


def run_ids(workspace: ObjectStore, source: str, dataset: str) -> list[str]:
    """The dataset's runs, oldest first; a run exists once its run.json is written."""
    prefix = f"loads/{source}/{dataset}/"
    return sorted({o.key[len(prefix):].split("/")[0] for o in workspace.list(prefix) if o.key.endswith("/run.json")})


def newest_runs(workspace: ObjectStore) -> dict[tuple[str, str], str]:
    """The newest run of every dataset that has one, (source, dataset) -> run id: what each source last said."""
    out: dict[tuple[str, str], str] = {}
    for o in workspace.list("loads/"):
        parts = o.key[len("loads/"):].split("/")
        if len(parts) == 4 and parts[3] == "run.json" and parts[2] > out.get((parts[0], parts[1]), ""):
            out[(parts[0], parts[1])] = parts[2]
    return out


def _run_summary(ctx: RequestContext, draft: Draft, snapshot: str, run_id: str, r: Result) -> Run:
    return Run(run_id=run_id, source=draft.source, dataset=draft.dataset, snapshot=snapshot,
               mapping_version=draft.version, started_by=ctx.user_id, status="loaded", rows_in=r.rows_in,
               entities=len(r.entities), relationships=len(r.relationships), rejected=len(r.rejects),
               by_target=dict(Counter(e.target for e in r.entities)),
               by_type=dict(Counter(x.type for x in r.relationships)), rejects=reject_counts(r.rejects))


def apply_load(graph: GraphStore, scope: Scope, source: str, run_id: str, result: Result, summary: Run,
               trust: dict[str, list[str]] | None = None, vectors: VectorStore | None = None,
               embedder: Embedder | None = None) -> Run:
    """The load into the graph. Ids are the core's own; a source key seen before finds its entity again, and a new
    one starts its own entity: two sources' records meet only through a reviewed match, never here. On an entity
    with several sources, the type's trust order says whose field stands. With the index and the embedder, the
    entities loaded are embedded as they stand after the load, one batch, so the index follows the graph."""
    ids: dict[str, str] = {}
    orders: dict[str, list[str]] = {}       # the trust order per type, looked up once
    created = updated = 0
    for e in result.entities:
        entity_id = graph.find_by_source_key(scope, source, e.key) or uuid.uuid4().hex
        entity_type = split_target(e.target)[0]
        if entity_type not in orders:
            orders[entity_type] = order(trust or {}, entity_type)
        outcome = graph.upsert_entity(scope, entity_id, entity_type, e.fields, source, e.key, run_id, orders[entity_type])
        ids[e.key] = entity_id
        created += outcome == "created"
        updated += outcome == "updated"
    linked = unresolved = 0
    for x in result.relationships:
        a, b = ids.get(x.from_key), ids.get(x.to_key)
        if a is None or b is None:
            unresolved += 1
            continue
        graph.link(scope, x.type, a, b, x.properties, run_id, source=source)
        linked += 1
    retired = graph.retire(scope, source, run_id)
    indexed = 0
    if vectors is not None and embedder is not None and ids:
        indexed = index_entities(vectors, embedder, load_schema(), scope, list(graph.get_entities(scope, list(ids.values())).values()))
    return summary.model_copy(update={"status": "applied", "created": created, "updated": updated, "linked": linked,
                                      "unresolved_ends": unresolved, "retired": retired, "indexed": indexed})


class RunIn(BaseModel):
    """One dataset to load, with the pull."""
    model_config = ConfigDict(extra="forbid")
    source: str = Field(description="The source name, as explore_list_inventory reports it.")
    dataset: str = Field(description="The dataset name within the source.")
    snapshot: str = Field(default="", description="The pull to load, as explore_list_inventory names it; empty "
                                                  "means the newest.")


def _lines(rows) -> bytes:
    return "".join(x.model_dump_json() + "\n" for x in rows).encode()


def _run_one(ctx: RequestContext, sources: ObjectStore, workspace: ObjectStore, graph: GraphStore, lake: Lake,
             inp: RunIn, vectors: VectorStore | None = None, embedder: Embedder | None = None) -> Run:
    """One dataset's run: the load written to the lake, then applied to the graph. Raises the named errors."""
    draft = with_status(workspace, current(workspace, inp.source, inp.dataset))
    if draft.status != "active":
        raise OperationError("no_active_mapping", f"The {inp.source}/{inp.dataset} mapping is {draft.status}; "
                                                  "only an approved mapping loads data. Preview it and approve "
                                                  "it in the web panel first.")
    snapshot, keys = snapshot_files(sources, lake, draft.source, draft.dataset, inp.snapshot)
    result = apply(draft.mapping, load_schema(), tables_from_files(read_files(sources, keys)))
    run_id = later_than(max(run_ids(workspace, draft.source, draft.dataset), default=""))
    workspace.put(run_key(draft.source, draft.dataset, run_id, "entities.jsonl"), _lines(result.entities))
    workspace.put(run_key(draft.source, draft.dataset, run_id, "relationships.jsonl"), _lines(result.relationships))
    workspace.put(run_key(draft.source, draft.dataset, run_id, "rejects.jsonl"), _lines(result.rejects))
    summary = _run_summary(ctx, draft, snapshot, run_id, result)
    workspace.put(run_key(draft.source, draft.dataset, run_id, "run.json"), summary.model_dump_json().encode())
    try:
        summary = apply_load(graph, Scope(ctx.client_id, ctx.scope), draft.source, run_id, result, summary,
                             trust_table(workspace), vectors, embedder)
    except Exception as e:
        failed = summary.model_copy(update={"error": type(e).__name__})
        workspace.put(run_key(draft.source, draft.dataset, run_id, "run.json"), failed.model_dump_json().encode())
        raise OperationError("apply_failed", f"Run {run_id} wrote its load but the graph refused it "
                                             f"({type(e).__name__}); tell the user, a repeat run is safe.") from e
    workspace.put(run_key(draft.source, draft.dataset, run_id, "run.json"), summary.model_dump_json().encode())
    return summary


class LoadIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    datasets: list[RunIn] = Field(min_length=1,
                                  description="The datasets to load, each as {source, dataset, snapshot}; snapshot "
                                              "blank means the newest pull.")


class Skipped(BaseModel):
    source: str
    dataset: str
    snapshot: str
    reason: str                 # the named error: no_active_mapping, no_such_snapshot, apply_failed, ...
    detail: str


class Loads(BaseModel):
    runs: list[Run]             # one per dataset that ran, in the order given
    skipped: list[Skipped]      # the datasets that could not run, each with the reason


def run_loads(sources: ObjectStore, workspace: ObjectStore, graph: GraphStore, lake: Lake,
              vectors: VectorStore | None = None, embedder: Embedder | None = None):
    def run(ctx: RequestContext, inp: LoadIn) -> Loads:
        out = Loads(runs=[], skipped=[])
        for pick in inp.datasets:
            try:
                out.runs.append(_run_one(ctx, sources, workspace, graph, lake, pick, vectors, embedder))
            except OperationError as e:
                out.skipped.append(Skipped(source=pick.source, dataset=pick.dataset, snapshot=pick.snapshot,
                                           reason=e.code, detail=str(e)))
        return out
    return run


class ListRejectsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: str = Field(description="The source, as the inventory listing names it.")
    dataset: str = Field(description="The dataset within the source.")
    run_id: str = Field(default="", description="The load to inspect, from the load on a pull's row in the inventory "
                                                "listing; blank means the dataset's newest load.")
    reason: str = Field(default="", description="One reason, exactly as this tool returns it, to see only the rows "
                                                "rejected for it; every rejected row when blank.")
    limit: int = Field(default=200, ge=1, le=2000, description="At most this many rows.")
    offset: int = Field(default=0, ge=0, description="How many to skip, for the next page; the total is reported.")


class RejectRow(BaseModel):
    table: str
    key: str
    reason: str
    cause: str = ""             # mapping, source or either, as the loader judged it from the reason; "" before it did
    values: dict[str, str] = {} # the row's values of the columns the reason names; a run before they were kept has none


class ReasonCount(BaseModel):
    reason: str
    cause: str
    count: int


class RejectsOut(BaseModel):
    run_id: str
    source: str
    dataset: str
    reason: str                 # the filter, blank for all
    total: int                  # rows matching the filter, before the limit
    offset: int = 0
    reasons: list[ReasonCount]  # every reason of the load with its count, whatever the filter
    rows: list[RejectRow]
    file: str = ""              # where the load's rejects.jsonl is under the bucket, for a person who wants the file


def list_rejects(workspace: ObjectStore, settings: Settings | None = None):
    """The rejected rows of a run as the load wrote them, each with the values its reason names, and where the file is."""
    settings = settings or Settings()

    def run(ctx: RequestContext, inp: ListRejectsIn) -> RejectsOut:
        runs = run_ids(workspace, inp.source, inp.dataset)
        if not runs:
            raise OperationError("no_such_run", f"No loads for {inp.source}/{inp.dataset}.")
        run_id = inp.run_id or runs[-1]
        if run_id not in runs:
            raise OperationError("no_such_run", f"No load {run_id} for {inp.source}/{inp.dataset}; the loads are "
                                                f"{', '.join(runs)}.")
        raw = (workspace.get(run_key(inp.source, inp.dataset, run_id, "rejects.jsonl")) or b"").decode("utf-8")
        rows = [RejectRow.model_validate_json(line) for line in raw.splitlines() if line.strip()]
        counts: dict[str, ReasonCount] = {}
        for r in rows:
            c = counts.setdefault(r.reason, ReasonCount(reason=r.reason, cause=r.cause, count=0))
            c.count += 1
        if inp.reason:
            rows = [r for r in rows if r.reason == inp.reason]
        return RejectsOut(run_id=run_id, source=inp.source, dataset=inp.dataset, reason=inp.reason, total=len(rows),
                          offset=inp.offset, reasons=list(counts.values()), rows=rows[inp.offset:inp.offset + inp.limit],
                          file=settings.in_workspace(run_key(inp.source, inp.dataset, run_id, "rejects.jsonl")))
    return run


def operations(sources: ObjectStore, workspace: ObjectStore, graph: GraphStore, lake: Lake,
               settings: Settings | None = None, vectors: VectorStore | None = None,
               embedder: Embedder | None = None) -> list[Operation]:
    return [
        Operation(
            name="ingest_run_loads",
            leads_to=('ingest_list_rejects',),
            version=1,
            group="Ingest",
            description=("Runs the active mapping of each dataset given over its pull, the newest when none is named, "
                         "writes each load to the lake and applies it to the graph; a dataset that cannot run is "
                         "skipped with the reason and the others still run."),
            input_model=LoadIn,
            output_model=Loads,
            kind="write",
            risk_tier="direct",
            audit_event="ingest_run",
            display_hint="loads",
            exposure="panel",       # the person's Load selected, a schedule or a script; never a model
            errors=(NamedError("no_active_mapping", "A dataset's mapping is not active: skipped with the reason; approve it first."),
                    NamedError("no_such_draft", "A dataset has no mapping: skipped with the reason."),
                    NamedError("no_such_dataset", "A dataset is not in the lake file, or nothing has landed: skipped with the reason."),
                    NamedError("no_such_snapshot", "A dataset has no pull of that name: skipped with the reason."),
                    NamedError("apply_failed", "A load was written but the graph refused it: skipped with the reason; a repeat run is safe.")),
            handler=run_loads(sources, workspace, graph, lake, vectors, embedder),
        ),
        Operation(
            name="ingest_list_rejects",
            version=1,
            group="Ingest",
            description=description("ingest_list_rejects"),     # the owner's text, in descriptions/
            input_model=ListRejectsIn,
            output_model=RejectsOut,
            kind="read",
            risk_tier="direct",
            audit_event="rejects_read",
            display_hint="rejects",
            errors=(NamedError("no_such_run", "The dataset has no run with that id, or no runs at all."),),
            output_budget=OutputBudget(limit=2000),
            handler=list_rejects(workspace, settings),
        ),
    ]
