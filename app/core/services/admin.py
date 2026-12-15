"""Administration: reset the workspace and the graph, whole or in part (architecture.md, section 13).

Every tool takes the same scope: a source and a dataset, both optional. Nothing named means everything, a source
alone means all of that source's datasets, source and dataset mean the one dataset. Deletes work on the lake's
workspace and on the graph only; the lake's source area is never touched.

admin_get_workspace: what the workspace holds for the scope, per dataset, and what the graph holds. Read it before
a delete so the person sees what would go.

admin_delete_mappings: the drafts, previews, approvals and active pointers under the scope, and its profiles when
asked. A dataset with no mapping afterwards is onboarded again from the start.

admin_delete_loads: the loads under the scope. Batch records are history across datasets, so they go only when
everything goes.

admin_delete_graph: every entity and relationship in the caller's scope of the graph, and the match proposals, which
are about entities and die with them. The lake's source area is never touched by any of these, so a batch run
rebuilds the graph from the active mappings.
"""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from ...shared.context import RequestContext
from ...shared.errors import OperationError
from ..ports.graph import GraphStore, Scope
from .trust import HUMAN
from ..ports.objectstore import ObjectStore
from ..registry import NamedError, Operation, PROPOSAL

AREAS = ("profiles", "drafts", "previews", "approvals", "active", "loads")
MAPPING_AREAS = ("drafts", "previews", "approvals", "active")


class ScopeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: str = Field(default="", description="A source, to act on its datasets only; blank for every source.")
    dataset: str = Field(default="", description="A dataset within the source, to act on it alone; blank for all.")


class DeleteMappingsIn(ScopeIn):
    profiles: bool = Field(default=False, description="Also delete the saved profiles; they are recomputed on request.")


class NoArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DatasetHoldings(BaseModel):
    source: str
    dataset: str
    profiles: int
    drafts: int
    previews: int
    approvals: int
    active: bool
    loads: int


class WorkspaceOut(BaseModel):
    source: str
    dataset: str
    datasets: list[DatasetHoldings]     # every dataset in scope that the workspace holds anything for
    batches: int                        # batch records, which span datasets
    matches: int                        # match proposals, which are about entities in the graph
    entities: dict[str, int]            # active entities in the graph by type; the graph is not scoped


class Deleted(BaseModel):
    source: str
    dataset: str
    deleted: int                        # objects removed, all areas together
    profiles: int = 0
    drafts: int = 0
    previews: int = 0
    approvals: int = 0
    active: int = 0
    loads: int = 0                      # runs, not files
    batches: int = 0
    matches: int = 0
    confirmations: int = 0
    entities: int = 0


def _check(inp: ScopeIn) -> None:
    if inp.dataset and not inp.source:
        raise OperationError("scope_invalid", "A dataset needs its source.")


def _prefix(area: str, inp: ScopeIn) -> str:
    """The workspace prefix the scope covers in one area. The active area keeps one file per dataset, not a folder."""
    if not inp.source:
        return f"{area}/"
    if not inp.dataset:
        return f"{area}/{inp.source}/"
    return f"{area}/{inp.source}/{inp.dataset}.json" if area == "active" else f"{area}/{inp.source}/{inp.dataset}/"


def _keys(workspace: ObjectStore, area: str, inp: ScopeIn) -> list[str]:
    return [o.key for o in workspace.list(_prefix(area, inp))]


def _dataset_of(area: str, key: str) -> tuple[str, str] | None:
    """(source, dataset) a workspace key belongs to, or None for a key outside the layout."""
    parts = key[len(area) + 1:].split("/")
    if area == "active":
        return (parts[0], parts[1][:-len(".json")]) if len(parts) == 2 and parts[1].endswith(".json") else None
    return (parts[0], parts[1]) if len(parts) >= 3 else None


def _runs(keys: list[str]) -> int:
    return len({k.rsplit("/", 1)[0] for k in keys})     # loads/<source>/<dataset>/<run id>/<file>


def get_workspace(workspace: ObjectStore, graph: GraphStore):
    def run(ctx: RequestContext, inp: ScopeIn) -> WorkspaceOut:
        _check(inp)
        rows: dict[tuple[str, str], dict[str, set[str]]] = {}
        for area in AREAS:
            for key in _keys(workspace, area, inp):
                at = _dataset_of(area, key)
                if at:
                    rows.setdefault(at, {a: set() for a in AREAS})[area].add(
                        key.rsplit("/", 1)[0] if area == "loads" else key)
        datasets = [DatasetHoldings(source=s, dataset=d, profiles=len(h["profiles"]), drafts=len(h["drafts"]),
                                    previews=len(h["previews"]), approvals=len(h["approvals"]),
                                    active=bool(h["active"]), loads=len(h["loads"]))
                    for (s, d), h in sorted(rows.items())]
        return WorkspaceOut(source=inp.source, dataset=inp.dataset, datasets=datasets,
                            batches=len(workspace.list("batches/")), matches=len(workspace.list("matches/")),
                            entities=graph.count(Scope(ctx.client_id, ctx.scope)))
    return run


def _delete_all(workspace: ObjectStore, keys: list[str]) -> int:
    for k in keys:
        workspace.delete(k)
    return len(keys)


def delete_mappings(workspace: ObjectStore):
    def run(ctx: RequestContext, inp: DeleteMappingsIn) -> Deleted:
        _check(inp)
        out = Deleted(source=inp.source, dataset=inp.dataset, deleted=0)
        for area in MAPPING_AREAS + (("profiles",) if inp.profiles else ()):
            n = _delete_all(workspace, _keys(workspace, area, inp))
            setattr(out, area, n)
            out.deleted += n
        return out
    return run


def delete_loads(workspace: ObjectStore):
    def run(ctx: RequestContext, inp: ScopeIn) -> Deleted:
        _check(inp)
        keys = _keys(workspace, "loads", inp)
        out = Deleted(source=inp.source, dataset=inp.dataset, deleted=0, loads=_runs(keys))
        out.deleted += _delete_all(workspace, keys)
        if not inp.source:
            out.batches = _delete_all(workspace, [o.key for o in workspace.list("batches/")])
            out.deleted += out.batches
        return out
    return run


def delete_graph(workspace: ObjectStore, graph: GraphStore):
    def run(ctx: RequestContext, inp: NoArgs) -> Deleted:
        n = graph.clear(Scope(ctx.client_id, ctx.scope))
        matches = _delete_all(workspace, [o.key for o in workspace.list("matches/")])
        confirmations = _delete_all(workspace, [o.key for o in workspace.list("confirmations/")])
        return Deleted(source="", dataset="", deleted=n + matches + confirmations, entities=n, matches=matches,
                       confirmations=confirmations)
    return run


class DeletePreview(BaseModel):
    """What a delete would remove, counted but untouched: shown to the person before they commit."""
    title: str
    source: str
    dataset: str
    would_delete: int
    by_area: dict[str, int]


def _title(what: str, every: str, inp: ScopeIn) -> str:
    where = "/".join(x for x in (inp.source, inp.dataset) if x)
    return f"Delete the {what} of {where}" if where else f"Delete {every}"


def preview_mappings(workspace: ObjectStore):
    def run(ctx: RequestContext, inp: DeleteMappingsIn) -> DeletePreview:
        _check(inp)
        by = {area: len(_keys(workspace, area, inp)) for area in MAPPING_AREAS + (("profiles",) if inp.profiles else ())}
        return DeletePreview(title=_title("mappings", "every mapping", inp), source=inp.source, dataset=inp.dataset,
                             would_delete=sum(by.values()), by_area=by)
    return run


def preview_loads(workspace: ObjectStore):
    def run(ctx: RequestContext, inp: ScopeIn) -> DeletePreview:
        _check(inp)
        keys = _keys(workspace, "loads", inp)
        by = {"loads": _runs(keys), "objects": len(keys)}
        if not inp.source:
            by["batches"] = len(workspace.list("batches/"))
        return DeletePreview(title=_title("loads", "every load", inp), source=inp.source, dataset=inp.dataset,
                             would_delete=by["objects"] + by.get("batches", 0), by_area=by)
    return run


def preview_graph(workspace: ObjectStore, graph: GraphStore):
    def run(ctx: RequestContext, inp: NoArgs) -> DeletePreview:
        by = {"entities": sum(graph.count(Scope(ctx.client_id, ctx.scope)).values()),
              "matches": len(workspace.list("matches/")), "confirmations": len(workspace.list("confirmations/"))}
        return DeletePreview(title="Empty the graph", source="", dataset="", would_delete=sum(by.values()), by_area=by)
    return run


class NoIn(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DecidedEntity(BaseModel):
    id: str
    type: str
    kind: str
    name: str
    status: str
    retired_by_person: bool
    fields: dict[str, str]          # the fields a person set, with their values


class RemovedRelationship(BaseModel):
    type: str
    from_id: str
    from_name: str
    to_id: str
    to_name: str
    sources: list[str]              # the sources that still give it


class DecisionsOut(BaseModel):
    retired: int
    corrected: int
    removed: int
    entities: list[DecidedEntity]
    relationships: list[RemovedRelationship]


def list_decisions(graph: GraphStore):
    def run(ctx: RequestContext, inp: NoIn) -> DecisionsOut:
        scope = Scope(ctx.client_id, ctx.scope)
        entities = []
        for e in graph.decided_entities(scope):
            gave = dict(entry.rpartition(":")[::2] for entry in e.fields.get("field_sources", []))
            mine = {k: str(e.fields[k]) for k, s in gave.items() if s == HUMAN and k in e.fields and k != "kind"}
            entities.append(DecidedEntity(id=e.id, type=e.type, kind=str(e.fields.get("kind", "")),
                                          name=str(e.fields.get("name", "")), status=str(e.fields.get("status", "")),
                                          retired_by_person=e.fields.get("status_by") == HUMAN, fields=mine))
        links = [RemovedRelationship(type=l.type, from_id=l.a.id, from_name=str(l.a.fields.get("name", "")), to_id=l.b.id,
                                     to_name=str(l.b.fields.get("name", "")), sources=[str(s) for s in l.properties.get("sources", [])])
                 for l in graph.removed_links(scope)]
        return DecisionsOut(retired=sum(1 for e in entities if e.retired_by_person),
                            corrected=sum(1 for e in entities if e.fields), removed=len(links),
                            entities=entities, relationships=links)
    return run


def operations(workspace: ObjectStore, graph: GraphStore) -> list[Operation]:
    scope_errors = (NamedError("scope_invalid", "A dataset was named without its source."),)
    return [
        Operation(
            name="admin_get_workspace",
        leads_to=('admin_delete_graph', 'admin_delete_loads', 'admin_delete_mappings'),
            version=1,
            group="Audit",
            loading="deferred",
            description=("Returns what Lore holds for a source or dataset, or for everything when none is named: per "
                         "dataset, how many profiles, mapping drafts, previews and approvals are saved, whether a "
                         "mapping is active, and how many loads have run; the number of batch records; and the active "
                         "entities in the graph by type. Use before any delete, so the user sees what would go, and "
                         "when asked what has been onboarded or loaded."),
            input_model=ScopeIn,
            output_model=WorkspaceOut,
            kind="read",
            risk_tier="direct",
            audit_event="workspace_read",
            display_hint="workspace",
            errors=scope_errors,
            handler=get_workspace(workspace, graph),
        ),
        Operation(
            name="admin_list_decisions",
            version=1,
            group="Audit",
            loading="deferred",
            description=("Returns what people have set in the graph by hand, which the sources cannot undo: the "
                         "entities a person retired, the fields a person corrected with their values, and the "
                         "relationships a person removed with both ends and the sources that still give them. Use when"
                         " the user asks what has been changed by hand, what is retired or removed by a person, or why"
                         " something does not show; worth saying: the counts."),
            input_model=NoIn,
            output_model=DecisionsOut,
            kind="read",
            risk_tier="direct",
            audit_event="decisions_read",
            display_hint="decisions",
            handler=list_decisions(graph),
        ),
        Operation(
            name="admin_delete_mappings",
            version=1,
            group="Reset",
            loading="deferred",
            description=("Deletes the mapping work for a source or dataset, or for every source when none is named: "
                         "drafts, previews, approvals and active pointers, and the saved profiles when asked. Loads "
                         "and the graph stay. Afterwards the dataset has no mapping and is onboarded from the start. "
                         "Only for the scope the user named and asked to reset, with admin_get_workspace read first so they "
                         "see what would go. "
                         + PROPOSAL),
            input_model=DeleteMappingsIn,
            output_model=Deleted,
            kind="write",
            risk_tier="confirm",
            preview=preview_mappings(workspace),
            audit_event="mappings_deleted",
            display_hint="workspace",
            errors=scope_errors,
            handler=delete_mappings(workspace),
        ),
        Operation(
            name="admin_delete_loads",
            version=1,
            group="Reset",
            loading="deferred",
            description=("Deletes the loads of a source or dataset, or of every source when none is named, and with "
                         "them the batch records when everything goes. Mappings and the graph stay, so a run loads the"
                         " dataset again from its active mapping. Only for the scope the user named and asked to "
                         "reset, with admin_get_workspace read first so they see what would go. "
                         + PROPOSAL),
            input_model=ScopeIn,
            output_model=Deleted,
            kind="write",
            risk_tier="confirm",
            preview=preview_loads(workspace),
            audit_event="loads_deleted",
            display_hint="workspace",
            errors=scope_errors,
            handler=delete_loads(workspace),
        ),
        Operation(
            name="admin_delete_graph",
            version=1,
            group="Reset",
            loading="deferred",
            description=("Empties the graph: every entity and relationship, whatever source loaded it, and with them "
                         "the match proposals, which are about those entities. Mappings, loads and the lake's sources "
                         "stay, so a batch run rebuilds the graph from the active mappings. Only when the user asks to"
                         " clear the graph or reset everything, with admin_get_workspace read first so they see what would "
                         "go. "
                         + PROPOSAL),
            input_model=NoArgs,
            output_model=Deleted,
            kind="write",
            risk_tier="confirm",
            preview=preview_graph(workspace, graph),
            audit_event="graph_deleted",
            display_hint="workspace",
            handler=delete_graph(workspace, graph),
        ),
    ]
