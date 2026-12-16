"""Mapping and ingest: connect a source and define how it maps to the standard schema (architecture.md, section 13).

mapping_list_sources: what is in the lake to onboard. The lake's source area is laid out as
sources/<source>/<dataset>/<snapshot>/<file>, or sources/<source>/<dataset>/<file> for a dataset pulled without
snapshots; the tool mirrors that and reads nothing inside the files.

mapping_get_source_profile: what one snapshot's files contain, as counts and kinds, computed by code and kept
in the workspace under profiles/<source>/<dataset>/<snapshot>.json so it is computed once.

mapping_create_draft, mapping_update_draft and mapping_get_draft: one mapping
(app/core/mapping) per dataset, versioned, validated by code against the standard schema and the dataset's newest
profile. Create starts the first version and refuses when one exists; an update resubmits the whole mapping as a
new version, checked again. Every version is kept under drafts/<source>/<dataset>/<UTC time>.json; the newest file
is the current one. Drafts live in the lake's workspace until the operational store exists.

mapping_preview_draft: a dry run of a draft's current version over the dataset's newest snapshot, by code
(app/core/mapping/apply): counts and samples of what it produces, rejects grouped by reason, relationship ends that
match no entity, and the columns it leaves unread. The result is kept under previews/<source>/<dataset>/<version>.json, and
a version with a preview reports status tested; an update starts a new version, back at draft.

mapping_get_source_template: the starter mapping shipped for a source system (app/core/mapping/templates),
checked against the dataset's newest profile so the notes say what this instance lacks or adds.

ingest_run_load and ingest_get_load: a run executes the dataset's active mapping over its newest
snapshot and writes the full result as a load, the staging copy of what the graph will hold, under
loads/<source>/<dataset>/<run id>/ as entities.jsonl, relationships.jsonl, rejects.jsonl and run.json; the run id
is the UTC time it started. A load never changes once written. The run then applies the load to the graph through
the GraphStore port: each entity is found by its source key or given a new core id and upserted, each relationship
is linked between resolved ends, and entities of the source the run did not see are retired. A record whose source
key is new starts its own entity; records from two sources meet only through a reviewed match (review.py), never
in a load. A failed apply leaves the run at status loaded with the error's kind, so it can be rerun from the file.

mapping_approve_draft: a person, in the web panel, makes a tested version the dataset's active mapping after
looking at its preview. Never offered to a model. The approval is kept under approvals/<source>/<dataset>/<version>.json and the
dataset's active version under active/<source>/<dataset>.json; a version approved earlier and no longer active
reports superseded.
"""
from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from pydantic import BaseModel, ConfigDict, Field

from ...shared.context import RequestContext
from ...shared.errors import OperationError
from ...shared.lake import Dataset as LakeDataset
from ...shared.lake import Lake
from ..ingest.profile import Profile, profile_files
from ..mapping import Mapping, check, split_target
from ..mapping.templates import available, describe, load_template
from ..mapping.apply import Result, apply, tables_from_files
from ..ports.graph import GraphStore, Scope
from ..ports.objectstore import ObjectStore
from ..registry import PROPOSAL, NamedError, Operation, OutputBudget
from ..schema import load as load_schema
from .trust import TrustRow, join_trust, order, placement, trust_table


class ListSourcesIn(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LastLoad(BaseModel):
    run_id: str                     # the UTC time the run started
    snapshot: str                   # the snapshot it loaded; "" for a flat dataset
    status: str                     # applied, or loaded with an error when the apply did not complete
    entities: int
    relationships: int
    rejected: int
    error: str = ""


class Pull(BaseModel):
    name: str                       # the snapshot's name; "" for a flat dataset's own files
    load: LastLoad | None = None    # the newest run that loaded this pull, or none


class Dataset(BaseModel):
    name: str
    template: bool = False          # a source template ships for this dataset, the base of its mapping
    mapping: str = "none"           # none, or the current version's status: draft, tested, active, superseded
    mapping_version: str = ""       # the current version, the UTC time it was saved
    problems: int = 0               # what the checker found on the current version; 0 means consistent
    loads: int = 0                  # runs so far
    last_load: LastLoad | None = None
    pulls: list[Pull] = []          # the last ten pulls, newest first, each with the run that loaded it; one unnamed
                                    # pull for a flat dataset. A load or profile by name takes the pull's name.


PULLS = 10


def _dataset_row(workspace: ObjectStore, source: str, dataset: str, snapshots: list[str], shipped: bool) -> Dataset:
    # snapshots: the pull names newest first, [""] for a flat dataset's own files, [] when nothing has landed
    """What Lore has done with one dataset: its mapping's state, its loads and the newest load's outcome, and which of
    its pulls each load took."""
    versions = _versions(workspace, source, dataset)
    row = Dataset(name=dataset, template=shipped)
    if versions:
        draft = _with_status(workspace, Draft.model_validate_json(workspace.get(versions[-1]) or b""))
        row.mapping, row.mapping_version, row.problems = draft.status, draft.version, len(draft.problems)
    by_pull: dict[str, LastLoad] = {}
    for run_id in _run_ids(workspace, source, dataset):          # oldest first, so the newest run of a pull stands
        r = Run.model_validate_json(workspace.get(_run_key(source, dataset, run_id, "run.json")) or b"")
        by_pull[r.snapshot] = row.last_load = LastLoad(run_id=r.run_id, snapshot=r.snapshot, status=r.status, entities=r.entities,
                                                       relationships=r.relationships, rejected=r.rejected, error=r.error)
        row.loads += 1
    row.pulls = [Pull(name=n, load=by_pull.get(n)) for n in snapshots[:PULLS]]
    return row


class Source(BaseModel):
    name: str
    datasets: list[Dataset]


class IncidentsDataset(BaseModel):
    source: str
    dataset: str


class ListSourcesOut(BaseModel):
    sources: list[Source]                # the inventory datasets, by source
    incidents: list[IncidentsDataset]    # the incidents datasets: read as they are by the incident tools; not mapped today


def _pull_names(store: ObjectStore, e: LakeDataset) -> list[str]:
    """What the lake holds at an inventory entry: the pull names, newest first; [""] for a flat dataset with files;
    [] when nothing has landed yet."""
    rel = [o.key[len(e.prefix):] for o in store.list(e.prefix)]
    if e.pulls:
        return sorted({r.split("/")[0] for r in rel if r.count("/") == 1 and r.split("/")[0]}, reverse=True)
    return [""] if any(r and "/" not in r for r in rel) else []


def list_sources(store: ObjectStore, workspace: ObjectStore, lake: Lake):
    def run(ctx: RequestContext, inp: ListSourcesIn) -> ListSourcesOut:
        templates = set(available())
        tree: dict[str, list[Dataset]] = defaultdict(list)
        for e in sorted(lake.inventory(), key=lambda e: (e.source, e.dataset)):
            tree[e.source].append(_dataset_row(workspace, e.source, e.dataset, _pull_names(store, e),
                                               (e.source, e.dataset) in templates))
        incidents = [IncidentsDataset(source=e.source, dataset=e.dataset)
                     for e in sorted(lake.incidents(), key=lambda e: (e.source, e.dataset))]
        return ListSourcesOut(sources=[Source(name=n, datasets=d) for n, d in tree.items()], incidents=incidents)
    return run


class GetProfileIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: str = Field(description="The source name, as mapping_list_sources reports it.")
    dataset: str = Field(description="The dataset name within the source.")
    snapshot: str = Field(default="", description="A snapshot name; empty means the newest, or the dataset's "
                                                  "own files when it is flat.")
    refresh: bool = Field(default=False, description="Recompute even if a profile is already saved.")


def _estate(lake: Lake, source: str, dataset: str) -> LakeDataset:
    """The lake entry an inventory operation works on. Raises no_such_dataset when the lake file does not list it, or
    lists it as an incidents dataset, which is read as it is and not mapped today."""
    e = lake.find(source, dataset)
    if e is None:
        raise OperationError("no_such_dataset", f"No dataset {dataset} in source {source}. Use mapping_list_sources "
                                                "to see what exists.")
    if e.kind != "inventory":
        raise OperationError("no_such_dataset", f"{e.name} is an incidents dataset: read as it is by the incident tools, "
                                                "not mapped or loaded today.")
    return e


def _snapshot_files(store: ObjectStore, lake: Lake, inp: GetProfileIn) -> tuple[str, list[str]]:
    """The snapshot to profile and its keys. Raises the operation's named errors."""
    e = _estate(lake, inp.source, inp.dataset)
    keys = [o.key for o in store.list(e.prefix)]
    if not keys:
        raise OperationError("no_such_dataset", f"Nothing has landed at {e.path} for {e.name} yet.")
    if not e.pulls:
        if inp.snapshot:
            raise OperationError("no_such_snapshot", f"{e.name} is pulled without snapshots: it has one set of files.")
        return "", [k for k in keys if "/" not in k[len(e.prefix):]]
    snapshots = _pull_names(store, e)
    if inp.snapshot:
        if inp.snapshot not in snapshots:
            raise OperationError("no_such_snapshot", f"No snapshot {inp.snapshot} in {e.name}. "
                                                     f"Snapshots: {', '.join(snapshots) or 'none yet'}.")
        chosen = inp.snapshot
    elif snapshots:
        chosen = snapshots[0]
    else:
        raise OperationError("no_such_dataset", f"No pulls at {e.path} for {e.name} yet.")
    prefix = e.prefix + chosen + "/"
    return chosen, [k for k in keys if k.startswith(prefix) and "/" not in k[len(prefix):]]


def _profile(sources: ObjectStore, workspace: ObjectStore, lake: Lake, inp: GetProfileIn) -> Profile:
    """The profile of the snapshot inp names (or the newest), from the workspace cache or computed and cached."""
    snapshot, keys = _snapshot_files(sources, lake, inp)
    cache = f"profiles/{inp.source}/{inp.dataset}/{snapshot or 'flat'}.json"
    profile = None
    if not inp.refresh:
        saved = workspace.get(cache)
        if saved:
            try:
                profile = Profile.model_validate_json(saved)
            except ValueError:
                profile = None          # written by an older profiler; recompute
    if profile is None:
        files = [(k.rsplit("/", 1)[1], sources.get(k) or b"") for k in keys]
        profile = profile_files(inp.source, inp.dataset, snapshot, files)
        workspace.put(cache, profile.model_dump_json().encode())
    return profile


def get_source_profile(sources: ObjectStore, workspace: ObjectStore, lake: Lake):
    def run(ctx: RequestContext, inp: GetProfileIn) -> Profile:
        # the whole profile in one call: onboarding runs rarely, so completeness beats a small result here
        return _profile(sources, workspace, lake, inp)
    return run


class CreateDraftIn(Mapping):
    """The dataset's first mapping: its source and dataset, the schema version it targets, its entities and
    relationships (see the mapping format), and the pull to check it against. A dataset has one mapping; when it
    exists, update it instead."""
    snapshot: str = Field(default="", description="The pull to check the mapping against, by the name the sources "
                                                  "listing gives it; empty means the newest. Name an older pull when "
                                                  "the user asks to map or remap against it.")


class UpdateDraftIn(Mapping):
    """The whole new mapping for the dataset named by source and dataset: the same fields as when it was created,
    saved as the next version, checked against the pull named or the newest."""
    snapshot: str = Field(default="", description="The pull to check the mapping against, by the name the sources "
                                                  "listing gives it; empty means the newest. Name an older pull when "
                                                  "the user asks to map or remap against it.")


class DatasetIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: str = Field(description="The source the mapping is for, as listed by mapping_list_sources.")
    dataset: str = Field(description="The dataset within the source.")


class TemplateIn(DatasetIn):
    snapshot: str = Field(default="", description="The pull to check the mapping against, by the name the sources "
                                                  "listing gives it; empty means the newest. Name an older pull when "
                                                  "the user asks to map or remap against it.")


class Draft(BaseModel):
    source: str
    dataset: str
    status: str                 # draft, tested, active, superseded (architecture.md, section 13); derived, never stored
    version: str                # the UTC time this version was saved
    created_by: str             # who saved this version
    approved_by: str = ""
    checked_against: str        # the snapshot whose profile the mapping was validated against; "" when flat
    problems: list[str]         # what the checker found; empty means the mapping is consistent
    notes: list[str] = []       # worth knowing, not wrong: what the mapping lists that this snapshot does not show
    mapping: Mapping


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _save(workspace: ObjectStore, draft: Draft) -> None:
    workspace.put(f"drafts/{draft.source}/{draft.dataset}/{draft.version}.json",
                  draft.model_dump_json().encode())


def _preview_key(draft: Draft) -> str:
    return f"previews/{draft.source}/{draft.dataset}/{draft.version}.json"


class ApproveIn(DatasetIn):
    first_for: list[str] = Field(default=[], description="The entity types for which this source is to be trusted "
                                                          "above the sources that mapped them before it; every other "
                                                          "type the mapping produces puts it after them.")


class Approval(BaseModel):
    version: str
    approved_by: str
    approved_at: str
    first_for: list[str] = []       # the types the approval put this source first for


def _approval_key(draft: Draft) -> str:
    return f"approvals/{draft.source}/{draft.dataset}/{draft.version}.json"


def _active_key(draft: Draft) -> str:
    return f"active/{draft.source}/{draft.dataset}.json"


def _with_status(workspace: ObjectStore, draft: Draft) -> Draft:
    """The status is derived from what the workspace holds for the version, never stored: a preview makes it tested,
    an approval makes it active while the dataset points at it, and superseded once the dataset points elsewhere."""
    approved = workspace.get(_approval_key(draft))
    if approved:
        a = Approval.model_validate_json(approved)
        active = workspace.get(_active_key(draft))
        current = Approval.model_validate_json(active) if active else None
        live = current is not None and current.version == draft.version
        return draft.model_copy(update={"status": "active" if live else "superseded", "approved_by": a.approved_by})
    if workspace.get(_preview_key(draft)):
        return draft.model_copy(update={"status": "tested"})
    return draft


def _versions(workspace: ObjectStore, source: str, dataset: str) -> list[str]:
    prefix = f"drafts/{source}/{dataset}/"
    return sorted(o.key for o in workspace.list(prefix) if "/" not in o.key[len(prefix):])   # this dataset's own files


def _current(workspace: ObjectStore, source: str, dataset: str) -> Draft:
    """The newest version of the dataset's mapping. Raises no_such_draft."""
    versions = _versions(workspace, source, dataset)
    if not versions:
        raise OperationError("no_such_draft", f"No mapping draft for {source}/{dataset}; create one.")
    return Draft.model_validate_json(workspace.get(versions[-1]) or b"")


def _later_than(version: str) -> str:
    """A stamp for now that sorts after the given one, even within the same second; "" means none before."""
    now = _now()
    if now > version:
        return now
    last = datetime.strptime(version, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
    return (last + timedelta(seconds=1)).strftime("%Y%m%dT%H%M%SZ")


def _check(sources: ObjectStore, workspace: ObjectStore, lake: Lake, mapping: Mapping, snapshot: str = "") -> tuple[str, list[str], list[str]]:
    """Check against the schema and the profile of the pull named, or the dataset's newest: the snapshot, the
    problems and the notes. Raises no_such_dataset for an unknown dataset, no_such_snapshot for an unknown pull."""
    profile = _profile(sources, workspace, lake, GetProfileIn(source=mapping.source, dataset=mapping.dataset, snapshot=snapshot))
    report = check(mapping, load_schema(), profile)
    return profile.snapshot, report.problems, report.notes


def create_mapping_draft(sources: ObjectStore, workspace: ObjectStore, lake: Lake):
    def run(ctx: RequestContext, inp: CreateDraftIn) -> Draft:
        mapping = Mapping.model_validate(inp.model_dump(exclude={"snapshot"}))
        if _versions(workspace, mapping.source, mapping.dataset):
            raise OperationError("draft_exists", f"{mapping.source}/{mapping.dataset} already has a mapping draft; "
                                                 "read it with mapping_get_draft and update it.")
        snapshot, problems, notes = _check(sources, workspace, lake, mapping, inp.snapshot)
        draft = Draft(source=mapping.source, dataset=mapping.dataset, status="draft", version=_now(),
                      created_by=ctx.user_id, checked_against=snapshot, problems=problems, notes=notes,
                      mapping=mapping)
        _save(workspace, draft)
        return draft
    return run


def update_mapping_draft(sources: ObjectStore, workspace: ObjectStore, lake: Lake):
    def run(ctx: RequestContext, inp: UpdateDraftIn) -> Draft:
        mapping = Mapping.model_validate(inp.model_dump(exclude={"snapshot"}))
        current = _current(workspace, mapping.source, mapping.dataset)
        snapshot, problems, notes = _check(sources, workspace, lake, mapping, inp.snapshot)
        draft = Draft(source=current.source, dataset=current.dataset, status="draft",
                      version=_later_than(current.version), created_by=ctx.user_id,
                      checked_against=snapshot, problems=problems, notes=notes, mapping=mapping)
        _save(workspace, draft)
        return draft
    return run


class TemplateSummary(BaseModel):
    source: str
    dataset: str
    description: str                # the template's own words, from the top of its file
    targets: list[str]              # the entity targets it produces, in the template's order
    relationships: int


class ListTemplatesIn(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ListTemplatesOut(BaseModel):
    templates: list[TemplateSummary]


def list_templates(ctx: RequestContext, inp: ListTemplatesIn) -> ListTemplatesOut:
    out = []
    for source, dataset in available():
        m = load_template(source, dataset)
        targets = []
        for e in m.entities:
            for t in ([e.target] if e.target else list(e.route.values.values())):
                if t not in targets:
                    targets.append(t)
        out.append(TemplateSummary(source=source, dataset=dataset, description=describe(source, dataset),
                                   targets=targets, relationships=len(m.relationships)))
    return ListTemplatesOut(templates=out)


def get_source_template(sources: ObjectStore, workspace: ObjectStore, lake: Lake):
    def run(ctx: RequestContext, inp: TemplateIn) -> Draft:
        mapping = load_template(inp.source, inp.dataset)
        if mapping is None:
            raise OperationError("no_such_template", f"No source template for {inp.source}/{inp.dataset}; write the "
                                                     "mapping from the profile and the schema.")
        snapshot, problems, notes = _check(sources, workspace, lake, mapping, inp.snapshot)
        return Draft(source=inp.source, dataset=inp.dataset, status="template", version="", created_by="",
                     checked_against=snapshot, problems=problems, notes=notes, mapping=mapping)
    return run


def get_mapping_draft(workspace: ObjectStore):
    def run(ctx: RequestContext, inp: DatasetIn) -> Draft:
        return _with_status(workspace, _current(workspace, inp.source, inp.dataset))
    return run


SAMPLE = 3          # records shown per target, relationship type and reject reason


class EntityCount(BaseModel):
    target: str
    count: int
    sample: list[dict]          # key and fields of the first few


class RelationshipSample(BaseModel):
    from_key: str
    to_key: str
    from_name: str | None = None        # the entity's name when the key matched one produced by the mapping
    to_name: str | None = None
    properties: dict[str, str] = {}


class RelationshipCount(BaseModel):
    type: str
    count: int
    unresolved_ends: int        # ends whose key matches no entity the mapping produces
    sample: list[RelationshipSample]


class RejectCount(BaseModel):
    reason: str
    count: int
    examples: list[str]         # table and key of the first few


class PreviewOut(BaseModel):
    source: str
    dataset: str
    version: str
    status: str
    snapshot: str
    rows_in: dict[str, int]
    entities: int
    relationships: int
    rejected: int
    by_target: list[EntityCount]
    by_type: list[RelationshipCount]
    rejects: list[RejectCount]
    unmapped: dict[str, list[str]]
    trust: list[TrustRow] = []      # per type produced, the trust row as it stands once this mapping is approved


def _types_of(out: PreviewOut) -> list[str]:
    return list(dict.fromkeys(split_target(c.target)[0] for c in out.by_target))


def _summary(draft: Draft, snapshot: str, r: Result) -> PreviewOut:
    names = {e.key: str(e.fields.get("name", "")) for e in r.entities}
    by_target: dict[str, EntityCount] = {}
    for e in r.entities:
        c = by_target.setdefault(e.target, EntityCount(target=e.target, count=0, sample=[]))
        c.count += 1
        if len(c.sample) < SAMPLE:
            c.sample.append({"key": e.key, **e.fields})
    by_type: dict[str, RelationshipCount] = {}
    for x in r.relationships:
        c = by_type.setdefault(x.type, RelationshipCount(type=x.type, count=0, unresolved_ends=0, sample=[]))
        c.count += 1
        c.unresolved_ends += (x.from_target is None) + (x.to_target is None)
        if len(c.sample) < SAMPLE:
            c.sample.append(RelationshipSample(from_key=x.from_key, to_key=x.to_key, from_name=names.get(x.from_key),
                                               to_name=names.get(x.to_key), properties=x.properties))
    rejects: dict[str, RejectCount] = {}
    for j in r.rejects:
        c = rejects.setdefault(j.reason, RejectCount(reason=j.reason, count=0, examples=[]))
        c.count += 1
        if len(c.examples) < SAMPLE:
            c.examples.append(f"{j.table} {j.key}".strip())
    return PreviewOut(source=draft.source, dataset=draft.dataset, version=draft.version, status="tested",
                      snapshot=snapshot,
                      rows_in=r.rows_in, entities=len(r.entities), relationships=len(r.relationships),
                      rejected=len(r.rejects), by_target=list(by_target.values()), by_type=list(by_type.values()),
                      rejects=list(rejects.values()), unmapped=r.unmapped)


def preview_mapping(sources: ObjectStore, workspace: ObjectStore, lake: Lake):
    def run(ctx: RequestContext, inp: DatasetIn) -> PreviewOut:
        draft = _current(workspace, inp.source, inp.dataset)
        if draft.problems:
            raise OperationError("draft_has_problems", f"The {draft.source}/{draft.dataset} mapping has "
                                                       f"{len(draft.problems)} problems; fix them with "
                                                       "mapping_update_draft first.")
        where = GetProfileIn(source=draft.source, dataset=draft.dataset)
        profile = _profile(sources, workspace, lake, where)
        snapshot, keys = _snapshot_files(sources, lake, where)
        files = [(k.rsplit("/", 1)[1], sources.get(k) or b"") for k in keys]
        columns = {t.name: [c.name for c in t.columns] for t in profile.tables}
        result = apply(draft.mapping, load_schema(), tables_from_files(files), columns)
        out = _summary(draft, snapshot, result)
        out.trust = placement(trust_table(workspace), _types_of(out), draft.source)
        workspace.put(_preview_key(draft), out.model_dump_json().encode())
        return out.model_copy(update={"status": _with_status(workspace, draft).status})
    return run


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
    error: str = ""             # the kind of failure when the apply did not complete


class GetRunIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: str = Field(description="The source the run was for.")
    dataset: str = Field(description="The dataset within the source.")
    run_id: str = Field(default="", description="A run's id as returned when it started; the newest run when blank.")


class ListRejectsIn(GetRunIn):
    reason: str = Field(default="", description="One reason as ingest_get_load lists it, to see only those rows; "
                                                "every rejected row when blank.")
    limit: int = Field(default=200, ge=1, le=2000, description="At most this many rows.")
    offset: int = Field(default=0, ge=0, description="How many to skip, for the next page; the total is reported.")


class RejectRow(BaseModel):
    table: str
    key: str
    reason: str
    values: dict[str, str] = {} # the row's values of the columns the reason names; a run before they were kept has none


class RejectsOut(BaseModel):
    run_id: str
    source: str
    dataset: str
    reason: str                 # the filter, blank for all
    total: int                  # rows matching the filter, before the limit
    offset: int = 0
    rows: list[RejectRow]


def _run_key(source: str, dataset: str, run_id: str, name: str) -> str:
    return f"loads/{source}/{dataset}/{run_id}/{name}"


def _run_summary(ctx: RequestContext, draft: Draft, snapshot: str, run_id: str, r: Result) -> Run:
    by_target: dict[str, int] = {}
    for e in r.entities:
        by_target[e.target] = by_target.get(e.target, 0) + 1
    by_type: dict[str, int] = {}
    for x in r.relationships:
        by_type[x.type] = by_type.get(x.type, 0) + 1
    rejects: dict[str, RejectCount] = {}
    for j in r.rejects:
        c = rejects.setdefault(j.reason, RejectCount(reason=j.reason, count=0, examples=[]))
        c.count += 1
        if len(c.examples) < SAMPLE:
            c.examples.append(f"{j.table} {j.key}".strip())
    return Run(run_id=run_id, source=draft.source, dataset=draft.dataset, snapshot=snapshot,
               mapping_version=draft.version, started_by=ctx.user_id, status="loaded", rows_in=r.rows_in,
               entities=len(r.entities), relationships=len(r.relationships), rejected=len(r.rejects),
               by_target=by_target, by_type=by_type, rejects=list(rejects.values()))


def _apply(graph: GraphStore, scope: Scope, source: str, run_id: str, result: Result, summary: Run,
           trust: dict[str, list[str]] | None = None) -> Run:
    """The load into the graph. Ids are the core's own; a source key seen before finds its entity again, and a new
    one starts its own entity: two sources' records meet only through a reviewed match, never here. On an entity
    with several sources, the type's trust order says whose field stands."""
    ids: dict[str, str] = {}
    created = updated = 0
    for e in result.entities:
        id = graph.find_by_source_key(scope, source, e.key) or uuid.uuid4().hex
        type = split_target(e.target)[0]
        outcome = graph.upsert_entity(scope, id, type, e.fields, source, e.key, run_id, order(trust or {}, type))
        ids[e.key] = id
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
    return summary.model_copy(update={"status": "applied", "created": created, "updated": updated, "linked": linked,
                                      "unresolved_ends": unresolved, "retired": retired})


class RunIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: str = Field(description="The source name, as mapping_list_sources reports it.")
    dataset: str = Field(description="The dataset name within the source.")
    snapshot: str = Field(default="", description="The snapshot to load, as mapping_list_sources names it; empty "
                                                  "means the newest.")


def _run_one(ctx: RequestContext, sources: ObjectStore, workspace: ObjectStore, graph: GraphStore, lake: Lake,
             inp: RunIn) -> Run:
    """One dataset's run: the load written to the lake, then applied to the graph. Raises the named errors."""
    draft = _with_status(workspace, _current(workspace, inp.source, inp.dataset))
    if draft.status != "active":
        raise OperationError("no_active_mapping", f"The {inp.source}/{inp.dataset} mapping is {draft.status}; "
                                                  "only an approved mapping loads data. Preview it and approve "
                                                  "it in the web panel first.")
    where = GetProfileIn(source=draft.source, dataset=draft.dataset, snapshot=inp.snapshot)
    snapshot, keys = _snapshot_files(sources, lake, where)
    files = [(k.rsplit("/", 1)[1], sources.get(k) or b"") for k in keys]
    result = apply(draft.mapping, load_schema(), tables_from_files(files))
    run_id = _later_than(max(_run_ids(workspace, draft.source, draft.dataset), default=""))
    lines = lambda rows: "".join(x.model_dump_json() + "\n" for x in rows).encode()  # noqa: E731
    workspace.put(_run_key(draft.source, draft.dataset, run_id, "entities.jsonl"), lines(result.entities))
    workspace.put(_run_key(draft.source, draft.dataset, run_id, "relationships.jsonl"), lines(result.relationships))
    workspace.put(_run_key(draft.source, draft.dataset, run_id, "rejects.jsonl"), lines(result.rejects))
    summary = _run_summary(ctx, draft, snapshot, run_id, result)
    workspace.put(_run_key(draft.source, draft.dataset, run_id, "run.json"), summary.model_dump_json().encode())
    try:
        summary = _apply(graph, Scope(ctx.client_id, ctx.scope), draft.source, run_id, result, summary,
                         trust_table(workspace))
    except Exception as e:
        failed = summary.model_copy(update={"error": type(e).__name__})
        workspace.put(_run_key(draft.source, draft.dataset, run_id, "run.json"), failed.model_dump_json().encode())
        raise OperationError("apply_failed", f"Run {run_id} wrote its load but the graph refused it "
                                             f"({type(e).__name__}); tell the user, a repeat run is safe.") from e
    workspace.put(_run_key(draft.source, draft.dataset, run_id, "run.json"), summary.model_dump_json().encode())
    return summary


def run_ingest(sources: ObjectStore, workspace: ObjectStore, graph: GraphStore, lake: Lake):
    def run(ctx: RequestContext, inp: RunIn) -> Run:
        return _run_one(ctx, sources, workspace, graph, lake, inp)
    return run


class BatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    datasets: list[RunIn] = Field(default_factory=list,
                                  description="The datasets to load, each as {source, dataset, snapshot}; snapshot "
                                              "blank means the newest. Empty means every dataset that has an active "
                                              "mapping, at its newest snapshot.")


class Skipped(BaseModel):
    source: str
    dataset: str
    snapshot: str
    reason: str                 # the named error: no_active_mapping, no_such_snapshot, apply_failed, ...
    detail: str


class Batch(BaseModel):
    batch_id: str               # the UTC time the batch started
    started_by: str
    chosen: str                 # "all active" or "named"
    runs: list[Run]
    skipped: list[Skipped]


class Picked(BaseModel):
    source: str
    dataset: str
    snapshot: str               # as named, or empty for the newest
    mapping: str                # the mapping's status: active runs; anything else is skipped with that reason


class WouldRunBatch(BaseModel):
    """What ingest_run_batch would do: the datasets it would load and which it would skip."""
    title: str
    chosen: str                 # "all active" or "named"
    datasets: list[Picked]


class GetBatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    batch_id: str = Field(default="", description="A batch's id as returned when it ran; the newest batch when blank.")


def _batch_ids(workspace: ObjectStore) -> list[str]:
    return sorted(o.key[len("batches/"):-len(".json")] for o in workspace.list("batches/") if o.key.endswith(".json"))


def _active_datasets(workspace: ObjectStore) -> list[RunIn]:
    """Every dataset with an active mapping pointer, in source and dataset order."""
    out = []
    for o in workspace.list("active/"):
        parts = o.key[len("active/"):].split("/")
        if len(parts) == 2 and parts[1].endswith(".json"):
            out.append(RunIn(source=parts[0], dataset=parts[1][:-len(".json")]))
    return out


def preview_batch(workspace: ObjectStore):
    def run(ctx: RequestContext, inp: BatchIn) -> WouldRunBatch:
        picks = inp.datasets or _active_datasets(workspace)
        out = []
        for pick in picks:
            try:
                status = _with_status(workspace, _current(workspace, pick.source, pick.dataset)).status
            except OperationError as e:
                status = e.code
            out.append(Picked(source=pick.source, dataset=pick.dataset, snapshot=pick.snapshot, mapping=status))
        n = len(inp.datasets)
        title = f"Load {n} dataset{'s' if n != 1 else ''}" if n else "Load every dataset with an active mapping"
        return WouldRunBatch(title=title, chosen="named" if inp.datasets else "all active", datasets=out)
    return run


def run_batch(sources: ObjectStore, workspace: ObjectStore, graph: GraphStore, lake: Lake):
    def run(ctx: RequestContext, inp: BatchIn) -> Batch:
        picks = inp.datasets or _active_datasets(workspace)
        batch = Batch(batch_id=_later_than(max(_batch_ids(workspace), default="")), started_by=ctx.user_id,
                      chosen="named" if inp.datasets else "all active", runs=[], skipped=[])
        for pick in picks:
            try:
                batch.runs.append(_run_one(ctx, sources, workspace, graph, lake, pick))
            except OperationError as e:
                batch.skipped.append(Skipped(source=pick.source, dataset=pick.dataset, snapshot=pick.snapshot,
                                             reason=e.code, detail=str(e)))
        workspace.put(f"batches/{batch.batch_id}.json", batch.model_dump_json().encode())
        return batch
    return run


def get_batch(workspace: ObjectStore):
    def run(ctx: RequestContext, inp: GetBatchIn) -> Batch:
        ids = _batch_ids(workspace)
        if not ids:
            raise OperationError("no_such_batch", "No batch has run yet.")
        batch_id = inp.batch_id or ids[-1]
        if batch_id not in ids:
            raise OperationError("no_such_batch", f"No batch {batch_id}; the batches are {', '.join(ids)}.")
        return Batch.model_validate_json(workspace.get(f"batches/{batch_id}.json") or b"")
    return run


def _run_ids(workspace: ObjectStore, source: str, dataset: str) -> list[str]:
    prefix = f"loads/{source}/{dataset}/"
    return sorted({o.key[len(prefix):].split("/")[0] for o in workspace.list(prefix) if o.key.endswith("/run.json")})


def get_run_status(workspace: ObjectStore):
    def run(ctx: RequestContext, inp: GetRunIn) -> Run:
        runs = _run_ids(workspace, inp.source, inp.dataset)
        if not runs:
            raise OperationError("no_such_run", f"No runs for {inp.source}/{inp.dataset}.")
        run_id = inp.run_id or runs[-1]
        if run_id not in runs:
            raise OperationError("no_such_run", f"No run {run_id} for {inp.source}/{inp.dataset}; the runs are "
                                                f"{', '.join(runs)}.")
        return Run.model_validate_json(workspace.get(_run_key(inp.source, inp.dataset, run_id, "run.json")) or b"")
    return run


def list_rejects(workspace: ObjectStore):
    """The rejected rows of a run as the load wrote them, each with the values its reason names."""
    def run(ctx: RequestContext, inp: ListRejectsIn) -> RejectsOut:
        runs = _run_ids(workspace, inp.source, inp.dataset)
        if not runs:
            raise OperationError("no_such_run", f"No runs for {inp.source}/{inp.dataset}.")
        run_id = inp.run_id or runs[-1]
        if run_id not in runs:
            raise OperationError("no_such_run", f"No run {run_id} for {inp.source}/{inp.dataset}; the runs are "
                                                f"{', '.join(runs)}.")
        raw = (workspace.get(_run_key(inp.source, inp.dataset, run_id, "rejects.jsonl")) or b"").decode("utf-8")
        rows = [RejectRow.model_validate_json(line) for line in raw.splitlines() if line.strip()]
        if inp.reason:
            rows = [r for r in rows if r.reason == inp.reason]
        return RejectsOut(run_id=run_id, source=inp.source, dataset=inp.dataset, reason=inp.reason, total=len(rows),
                          offset=inp.offset, rows=rows[inp.offset:inp.offset + inp.limit])
    return run


def approve_mapping(workspace: ObjectStore):
    def run(ctx: RequestContext, inp: ApproveIn) -> Draft:
        draft = _with_status(workspace, _current(workspace, inp.source, inp.dataset))
        if draft.status == "draft":
            raise OperationError("not_tested", f"Version {draft.version} of the {draft.source}/{draft.dataset} "
                                               "mapping has not been previewed; preview it and look at the result first.")
        if draft.status == "active":
            return draft
        preview = PreviewOut.model_validate_json(workspace.get(_preview_key(draft)) or b"")
        types = _types_of(preview)
        unknown = [t for t in inp.first_for if t not in types]
        if unknown:
            raise OperationError("bad_types", f"This mapping produces no {', '.join(unknown)}; its types are "
                                              f"{', '.join(types)}.")
        approval = Approval(version=draft.version, approved_by=ctx.user_id, approved_at=_now(), first_for=inp.first_for)
        workspace.put(_approval_key(draft), approval.model_dump_json().encode())
        workspace.put(_active_key(draft), approval.model_dump_json().encode())
        join_trust(workspace, types, draft.source, inp.first_for)    # the source joins the trust rows of its types
        return _with_status(workspace, draft)
    return run


# The listing's description, written with the owner on 2026-12-16 to Anthropic's guidance for tool descriptions.
LIST_SOURCES_DESCRIPTION = """\
Lists the inventory datasets and what Lore has done with each. Inventory datasets are those the lake file names as inventory. Takes no parameters.

Returns, grouped by source, for each dataset:
- whether a template ships for it
- mapping status (none, draft, tested, active), mapping version, and the number of problems the checker found
- how many loads have run and the outcome of the newest load
- the last ten pulls, newest first, each with the load that used it
A pull is one landing of the dataset's files in the lake, named by the UTC time it landed. A load is one run of the dataset's active mapping over one pull, into the graph. A dataset with no pulls has nothing to load. The result also lists the incidents datasets (tickets, episodes, pages, channels, wiki pages) separately. Those are read directly by incident_list_tickets and incident_get_records and are not mapped or loaded.

When to use:
- As the first step of onboarding.
- To answer which datasets exist, which are mapped or loaded, which have a template, or whether a pull is newer than the last load.
- When the user asks for "inventory data" by name. Use this tool rather than explore_count_entities, even if the graph already holds data, because the graph is built from these datasets.
- Before mapping_get_source_template: read a template only for a dataset this result shows as having one.
- Before mapping_get_source_profile or mapping_get_source_template with a pull named: both take the pull's name from this result.

What it does not do:
- It does not show file contents. Use mapping_get_source_profile for that.
- It does not start a load. Only an administrator can, by ticking the dataset in this listing. When the user asks to load inventory data or a named dataset, call this tool, tell them an administrator starts the load from the listing, and make no further tool calls. If the dataset's mapping is not active, say so and offer to map it.

If the user asks about sources, datasets or loading and it is unclear whether they mean inventory or incidents data, ask which before calling any tool. Inventory data is this tool; incidents data is incident_list_tickets. Loads of incidents data are not available."""


def operations(sources: ObjectStore, workspace: ObjectStore, graph: GraphStore, lake: Lake) -> list[Operation]:
    return [
        Operation(
            name="mapping_list_sources",
        leads_to=('mapping_get_source_profile', 'mapping_get_source_template', 'mapping_get_draft', 'mapping_create_draft'),
            version=1,
            group="Mapping",
            description=(LIST_SOURCES_DESCRIPTION),
            input_model=ListSourcesIn,
            output_model=ListSourcesOut,
            kind="read",
            risk_tier="direct",
            audit_event="sources_listed",
            display_hint="sources",
            handler=list_sources(sources, workspace, lake),
        ),
        Operation(
            name="mapping_get_source_profile",
        leads_to=('mapping_get_source_template', 'mapping_create_draft'),
            version=1,
            group="Mapping",
            description=("Profiles one snapshot of a dataset, by code. Each file is read as a table; a list of records"
                         " inside a row becomes a nested table named <parent>.<column>, and nested objects become "
                         "dotted columns. For every table: its row count and its columns, each with the kind of value "
                         "(text, number, boolean, date, object, list), how many rows are filled, how many distinct "
                         "values, and the columns empty in every row. A column with few repeating values (codes, "
                         "classes, statuses, names that recur) lists them with their counts; use those exact values in"
                         " a mapping's route, lookups and filters. Read it before proposing a mapping and before "
                         "saying anything about what a source's files contain. Takes the newest snapshot unless one is"
                         " named; a flat dataset profiles its own files."),
            input_model=GetProfileIn,
            output_model=Profile,
            kind="read",
            risk_tier="direct",
            audit_event="source_profiled",
            display_hint="profile",
            errors=(NamedError("no_such_dataset", "The source or dataset does not exist; list the sources first."),
                    NamedError("no_such_snapshot", "The snapshot does not exist; the message lists those that do.")),
            handler=get_source_profile(sources, workspace, lake),
        ),
        Operation(
            name="mapping_list_templates",
            version=1,
            group="Mapping",
            description=("Lists the source templates shipped with Lore: for each, the source system and dataset, what "
                         "it says about itself, the entity targets it produces and how many relationship rules it has."
                         " For when the user asks to see the templates, the standard templates, or which source "
                         "systems are supported out of the box. Whether a particular dataset has one is in "
                         "mapping_list_sources."),
            input_model=ListTemplatesIn,
            output_model=ListTemplatesOut,
            kind="read",
            risk_tier="direct",
            audit_event="templates_listed",
            display_hint="templates",
            handler=list_templates,
        ),
        Operation(
            name="mapping_get_source_template",
            version=1,
            group="Mapping",
            description=("Returns the starter mapping shipped for a source system's dataset, such as the standard "
                         "ServiceNow CMDB, checked against the dataset's newest profile: its problems, and notes on "
                         "what the template lists that this snapshot does not show. Use it, after the profile and the "
                         "schema, as the base of the dataset's mapping draft: keep it whole and add what this instance"
                         " has of its own (its own classes and choice values, columns it names differently). A note "
                         "needs no change; a problem does. Only for a dataset mapping_list_sources marks as having one."),
            input_model=TemplateIn,
            output_model=Draft,
            kind="read",
            risk_tier="direct",
            audit_event="source_template_read",
            display_hint="mapping",
            errors=(NamedError("no_such_template", "No template is shipped for that source and dataset; write the "
                                                   "mapping from the profile and the schema."),
                    NamedError("no_such_dataset", "The source or dataset does not exist; list the sources first."),
                    NamedError("no_such_snapshot", "The dataset has no pull of that name; the sources listing names them.")),
            handler=get_source_template(sources, workspace, lake),
        ),
        Operation(
            name="mapping_create_draft",
        leads_to=('mapping_update_draft', 'mapping_preview_draft', 'mapping_get_draft'),
            version=1,
            group="Mapping",
            description=("Saves the dataset's first mapping draft and checks it, by code, against the standard schema "
                         "and the dataset's newest profile. Returns the draft with a list of problems; an empty list "
                         "means the mapping is consistent. A draft with problems is still saved: fix them and update "
                         "it. A dataset has one mapping: read it first, and when one exists do not create or change "
                         "it; tell the user its status and version and ask whether to update it, saying that a change "
                         "to an active mapping means approving it again before the next run. Read the schema, the "
                         "source profile and the source template before creating one, and start from the template when"
                         " there is one, keeping it whole and adding what this instance has of its own. A mapping is "
                         "proposed with this tool, never described in chat: only a saved draft is checked and can be "
                         "previewed."),
            input_model=CreateDraftIn,
            output_model=Draft,
            kind="write",
            risk_tier="direct",
            audit_event="mapping_draft_created",
            display_hint="mapping",
            errors=(NamedError("no_such_dataset", "The source or dataset does not exist; list the sources first."),
                    NamedError("draft_exists", "The dataset already has a mapping draft; read and update it."),
                    NamedError("no_such_snapshot", "The dataset has no pull of that name; the sources listing names them.")),
            handler=create_mapping_draft(sources, workspace, lake),
        ),
        Operation(
            name="mapping_update_draft",
        leads_to=('mapping_preview_draft',),
            version=1,
            group="Mapping",
            description=("Replaces the dataset's mapping with the whole mapping given, checks it again against the "
                         "standard schema and the dataset's newest profile, and saves it as the next version; earlier "
                         "versions are kept. Returns the draft with its problems; an empty list means the mapping is "
                         "consistent. Use to fix the problems a draft reports, until there are none, or to change it "
                         "as asked. Notes from the checker need no change; problems do."),
            input_model=UpdateDraftIn,
            output_model=Draft,
            kind="write",
            risk_tier="direct",
            audit_event="mapping_draft_updated",
            display_hint="mapping",
            errors=(NamedError("no_such_draft", "The dataset has no mapping draft yet; create one."),
                    NamedError("no_such_dataset", "The source or dataset does not exist; list the sources first."),
                    NamedError("no_such_snapshot", "The dataset has no pull of that name; the sources listing names them.")),
            handler=update_mapping_draft(sources, workspace, lake),
        ),
        Operation(
            name="mapping_preview_draft",
        leads_to=('mapping_update_draft', 'ingest_run_load'),
            version=1,
            group="Mapping",
            description=("Dry-runs the current version of the dataset's mapping over its newest snapshot, by code, and"
                         " writes nothing to the graph: how many entities of each type and kind and relationships of "
                         "each type it produces, with a few samples; rows rejected, grouped by reason; relationship "
                         "ends that match no entity; the columns the mapping leaves unread; and per type produced, the"
                         " trust row as it will stand once approved, this source after those that mapped the type "
                         "before it. The draft becomes tested. Use once a draft has no problems, and again after "
                         "changing it; a mapping waiting for approval is shown through its preview, so the person "
                         "approves with the counts in front of them. Questions about what the data would become are "
                         "answered from it, never guessed. Where a type is already given by another source, the trust "
                         "rows let the person put this source first on approval: say so in a line and do not ask about"
                         " trust."),
            input_model=DatasetIn,
            output_model=PreviewOut,
            kind="read",
            risk_tier="direct",
            audit_event="mapping_previewed",
            display_hint="preview",
            errors=(NamedError("no_such_draft", "The dataset has no mapping draft yet."),
                    NamedError("draft_has_problems", "The draft still has problems; update it until it has none."),
                    NamedError("no_such_dataset", "The draft's dataset no longer exists in the lake.")),
            handler=preview_mapping(sources, workspace, lake),
        ),
        Operation(
            name="mapping_approve_draft",
            version=1,
            group="Mapping",
            description=("Makes the tested current version of the dataset's mapping its active one, replacing any "
                         "earlier one, and puts the source into the trust row of every type the preview produced: "
                         "first for the types the person chose on the preview, after the sources that mapped the "
                         "type before it otherwise. Done by a person in the panel after looking at the preview. "
                         "Writes workspace/approvals/<source>/<dataset>/<version>.json, the pointer "
                         "workspace/active/<source>/<dataset>.json and workspace/trust.json in the lake."),
            input_model=ApproveIn,
            output_model=Draft,
            kind="write",
            risk_tier="direct",
            audit_event="mapping_approved",
            display_hint="mapping",
            exposure="panel",
            errors=(NamedError("no_such_draft", "The dataset has no mapping draft yet."),
                    NamedError("not_tested", "The current version has not been previewed."),
                    NamedError("bad_types", "A type in first_for is not one the mapping produces.")),
            handler=approve_mapping(workspace),
        ),
        Operation(
            name="ingest_run_load",
        leads_to=('ingest_get_load', 'ingest_list_rejects'),
            version=1,
            group="Ingest",
            description=("Runs the dataset's approved mapping over its newest snapshot, or the snapshot named, writes "
                         "the full result as a load (every entity, relationship and rejected row, with a summary), and"
                         " applies the load to the graph: entities are created or updated by their source key, "
                         "relationships linked, and entities the run no longer sees retired. Refuses while the mapping"
                         " is not active. Run by the person from the sources listing, by a schedule or by an agent, "
                         "never on an ask in the chat: asked to load, read mapping_list_sources and stop, since a "
                         "load is started by the person on that listing. mapping_preview_draft is for seeing what a "
                         "mapping would do."),
            input_model=RunIn,
            output_model=Run,
            kind="write",
            risk_tier="direct",
            audit_event="ingest_run",
            display_hint="run",
            errors=(NamedError("no_such_draft", "The dataset has no mapping."),
                    NamedError("no_active_mapping", "The mapping has not been approved; preview and approve first."),
                    NamedError("no_such_dataset", "The dataset no longer exists in the lake."),
                    NamedError("no_such_snapshot", "The dataset has no snapshot of that name."),
                    NamedError("apply_failed", "The load was written but the graph refused it; tell the user, a repeat run is safe.")),
            handler=run_ingest(sources, workspace, graph, lake),
        ),
        Operation(
            name="ingest_run_batch",
            version=1,
            group="Ingest",
            description=("Runs several datasets in one go, each as ingest_run_load would: every dataset that has an "
                         "active mapping at its newest snapshot when none are named, or exactly the datasets and "
                         "snapshots named. A dataset that cannot run (no active mapping, no such snapshot, the graph "
                         "refused its load) is skipped with the reason and the rest still run. For a schedule or an "
                         "agent, never on an ask in the chat: asked to load everything, read mapping_list_sources and "
                         "stop, since the person ticks every dataset there. " + PROPOSAL),
            input_model=BatchIn,
            output_model=Batch,
            kind="write",
            risk_tier="confirm",
            preview=preview_batch(workspace),
            audit_event="ingest_batch_run",
            display_hint="batch",
            handler=run_batch(sources, workspace, graph, lake),
        ),
        Operation(
            name="ingest_get_batch",
            version=1,
            group="Ingest",
            description=("The outcome of a batch run: each dataset's run summary and the datasets skipped with their "
                         "reasons. The newest batch unless a batch id is given."),
            input_model=GetBatchIn,
            output_model=Batch,
            kind="read",
            risk_tier="direct",
            audit_event="batch_status_read",
            display_hint="batch",
            errors=(NamedError("no_such_batch", "No batch with that id, or none has run."),),
            handler=get_batch(workspace),
        ),
        Operation(
            name="ingest_get_load",
        leads_to=('ingest_list_rejects',),
            version=1,
            group="Ingest",
            description=("The outcome of an ingest run: what it loaded, by entity type and relationship type, and what"
                         " it rejected and why, with the counts by reason. The newest run of the dataset unless a run "
                         "id is given."),
            input_model=GetRunIn,
            output_model=Run,
            kind="read",
            risk_tier="direct",
            audit_event="run_status_read",
            display_hint="run",
            errors=(NamedError("no_such_run", "The dataset has no run with that id, or no runs at all."),),
            handler=get_run_status(workspace),
        ),
        Operation(
            name="ingest_list_rejects",
            version=1,
            group="Ingest",
            description=("The rows an ingest run rejected, each with its table, its source key, the reason and the "
                         "row's values of the columns the reason names. Use to see whether the mapping or the source "
                         "needs a change: an unrouted class, a value that is not a number or a required field the "
                         "mapping left empty point at the mapping; a row the source itself left incomplete or a "
                         "relationship to something the source never gave points at the source. The run status gives "
                         "the counts by reason; one reason narrows this to those rows. The newest run unless a run id "
                         "is given."),
            input_model=ListRejectsIn,
            output_model=RejectsOut,
            kind="read",
            risk_tier="direct",
            audit_event="rejects_read",
            display_hint="rejects",
            errors=(NamedError("no_such_run", "The dataset has no run with that id, or no runs at all."),),
            output_budget=OutputBudget(limit=2000),
            handler=list_rejects(workspace),
        ),
        Operation(
            name="mapping_get_draft",
            version=1,
            group="Mapping",
            description=("Returns the current version of the dataset's mapping draft: its status, the problems found "
                         "when it was last checked, the mapping itself, and its preview and approval. Read it before "
                         "creating a draft, to learn whether the dataset already has one, and when the user asks about"
                         " the mapping itself; a mapping waiting for approval is better shown through its preview."),
            input_model=DatasetIn,
            output_model=Draft,
            kind="read",
            risk_tier="direct",
            audit_event="mapping_draft_read",
            display_hint="mapping",
            errors=(NamedError("no_such_draft", "The dataset has no mapping draft yet."),),
            handler=get_mapping_draft(workspace),
        ),
    ]
