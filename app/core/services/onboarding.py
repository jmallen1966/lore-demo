"""Data onboarding: connect a source and define how it maps to the standard schema (architecture.md, section 13).

onboarding_list_sources: what is in the lake to onboard. The lake's source area is laid out as
sources/<source>/<dataset>/<snapshot>/<file>, or sources/<source>/<dataset>/<file> for a dataset pulled without
snapshots; the tool mirrors that and reads nothing inside the files.

onboarding_get_source_profile: what one snapshot's files contain, as counts and kinds, computed by code and kept
in the workspace under profiles/<source>/<dataset>/<snapshot>.json so it is computed once.

onboarding_create_mapping_draft, onboarding_update_mapping_draft and onboarding_get_mapping_draft: a mapping
(app/core/mapping) saved as a draft, validated by code against the standard schema and the dataset's newest profile.
An update resubmits the whole mapping and saves a new version under the same id, checked again. Every version of a
draft is kept under drafts/<source>/<dataset>/<draft id>/<UTC time>.json; the newest file is the current one. Drafts
live in the lake's workspace until the operational store exists.

onboarding_preview_mapping: a dry run of a draft's current version over the dataset's newest snapshot, by code
(app/core/mapping/apply): counts and samples of what it produces, rejects grouped by reason, relationship ends that
match no entity, and the columns it leaves unread. The result is kept under previews/<source>/<dataset>/<draft id>/
<version>.json, and a version with a preview reports status tested; an update starts a new version, back at draft.

onboarding_approve_mapping: a person, in the web panel, makes a tested version the dataset's active mapping after
looking at its preview. Never offered to a model. The approval is kept under approvals/<source>/<dataset>/<draft id>/
<version>.json and the dataset's active version under active/<source>/<dataset>.json; a version approved earlier
and no longer active reports superseded.
"""
from __future__ import annotations

import secrets
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from pydantic import BaseModel, ConfigDict, Field

from ...shared.context import RequestContext
from ...shared.errors import OperationError
from ..ingest.profile import Profile, profile_files
from ..mapping import Mapping, validate
from ..mapping.apply import Result, apply, tables_from_files
from ..ports.objectstore import ObjectStore
from ..registry import NamedError, Operation
from ..schema import load as load_schema


class ListSourcesIn(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Snapshot(BaseModel):
    name: str
    files: int
    bytes: int
    taken: str          # when the newest file in it was written


class Dataset(BaseModel):
    name: str
    layout: str                     # "snapshots": files under dated snapshot folders; "flat": files directly
    snapshots: list[Snapshot]       # newest first; empty when flat
    latest_files: list[str]         # file names in the newest snapshot, or the dataset's files when flat


class Source(BaseModel):
    name: str
    datasets: list[Dataset]


class ListSourcesOut(BaseModel):
    sources: list[Source]


def list_sources(store: ObjectStore):
    def run(ctx: RequestContext, inp: ListSourcesIn) -> ListSourcesOut:
        tree: dict[str, dict[str, dict[str, list]]] = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
        for obj in store.list(""):
            parts = obj.key.split("/")
            if len(parts) == 4 and all(parts):
                source, dataset, snapshot, file = parts
            elif len(parts) == 3 and all(parts):
                source, dataset, file = parts
                snapshot = ""          # a flat dataset: files directly under it
            else:
                continue               # anything else is ignored, never reported
            tree[source][dataset][snapshot].append((file, obj.size, obj.modified))
        sources = []
        for source in sorted(tree):
            datasets = []
            for dataset in sorted(tree[source]):
                by_snapshot = tree[source][dataset]
                flat = by_snapshot.pop("", [])
                snaps = [Snapshot(name=s, files=len(f), bytes=sum(x[1] for x in f), taken=max(x[2] for x in f))
                         for s, f in by_snapshot.items()]
                snaps.sort(key=lambda s: s.name, reverse=True)
                if snaps:
                    latest = sorted(x[0] for x in by_snapshot[snaps[0].name])
                    datasets.append(Dataset(name=dataset, layout="snapshots", snapshots=snaps, latest_files=latest))
                else:
                    datasets.append(Dataset(name=dataset, layout="flat", snapshots=[],
                                            latest_files=sorted(x[0] for x in flat)))
            sources.append(Source(name=source, datasets=datasets))
        return ListSourcesOut(sources=sources)
    return run


class GetProfileIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: str = Field(description="The source name, as onboarding_list_sources reports it.")
    dataset: str = Field(description="The dataset name within the source.")
    snapshot: str = Field(default="", description="A snapshot name; empty means the newest, or the dataset's "
                                                  "own files when it is flat.")
    refresh: bool = Field(default=False, description="Recompute even if a profile is already saved.")


def _snapshot_files(store: ObjectStore, inp: GetProfileIn) -> tuple[str, list[str]]:
    """The snapshot to profile and its keys. Raises the operation's named errors."""
    keys = [o.key for o in store.list(f"{inp.source}/{inp.dataset}/")]
    if not keys:
        raise OperationError("no_such_dataset", f"No dataset {inp.dataset} in source {inp.source}. Use "
                                                "onboarding_list_sources to see what exists.")
    depth = {len(k.split("/")) for k in keys}
    snapshots = sorted({k.split("/")[2] for k in keys if len(k.split("/")) == 4}, reverse=True)
    if inp.snapshot:
        if inp.snapshot not in snapshots:
            raise OperationError("no_such_snapshot", f"No snapshot {inp.snapshot} in {inp.source}/{inp.dataset}. "
                                                     f"Snapshots: {', '.join(snapshots) or 'none, it is flat'}.")
        chosen = inp.snapshot
    elif snapshots:
        chosen = snapshots[0]
    elif 3 in depth:
        chosen = ""                                    # flat: the dataset's own files
    else:
        raise OperationError("no_such_dataset", f"No files in {inp.source}/{inp.dataset}.")
    prefix = f"{inp.source}/{inp.dataset}/" + (f"{chosen}/" if chosen else "")
    return chosen, [k for k in keys if k.startswith(prefix) and len(k.split("/")) == (4 if chosen else 3)]


def _profile(sources: ObjectStore, workspace: ObjectStore, inp: GetProfileIn) -> Profile:
    """The profile of the snapshot inp names (or the newest), from the workspace cache or computed and cached."""
    snapshot, keys = _snapshot_files(sources, inp)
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


def get_source_profile(sources: ObjectStore, workspace: ObjectStore):
    def run(ctx: RequestContext, inp: GetProfileIn) -> Profile:
        # the whole profile in one call: onboarding runs rarely, so completeness beats a small result here
        return _profile(sources, workspace, inp)
    return run


class CreateDraftIn(Mapping):
    """The mapping to save as a new draft: its source and dataset, the schema version it targets, its entities and
    relationships (see the mapping format)."""


class UpdateDraftIn(Mapping):
    """The draft to replace, by id, and its whole new mapping: the same fields as when it was created. The source
    and dataset must stay those of the draft."""
    draft_id: str = Field(description="The id of the draft to update, as returned when it was created.")


class GetDraftIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    draft_id: str = Field(description="The draft's id, as returned when it was created.")


class Draft(BaseModel):
    draft_id: str
    source: str
    dataset: str
    status: str                 # draft, tested, active, superseded (architecture.md, section 13); derived, never stored
    version: str                # the UTC time this version was saved
    created_by: str
    approved_by: str = ""
    checked_against: str        # the snapshot whose profile the mapping was validated against; "" when flat
    problems: list[str]         # what the validator found; empty means the mapping is consistent
    mapping: Mapping


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _save(workspace: ObjectStore, draft: Draft) -> None:
    workspace.put(f"drafts/{draft.source}/{draft.dataset}/{draft.draft_id}/{draft.version}.json",
                  draft.model_dump_json().encode())


def _preview_key(draft: Draft) -> str:
    return f"previews/{draft.source}/{draft.dataset}/{draft.draft_id}/{draft.version}.json"


class Approval(BaseModel):
    draft_id: str
    version: str
    approved_by: str
    approved_at: str


def _approval_key(draft: Draft) -> str:
    return f"approvals/{draft.source}/{draft.dataset}/{draft.draft_id}/{draft.version}.json"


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
        live = current is not None and (current.draft_id, current.version) == (draft.draft_id, draft.version)
        return draft.model_copy(update={"status": "active" if live else "superseded", "approved_by": a.approved_by})
    if workspace.get(_preview_key(draft)):
        return draft.model_copy(update={"status": "tested"})
    return draft


def _current(workspace: ObjectStore, draft_id: str) -> Draft:
    """The newest version of a draft. Raises no_such_draft."""
    versions = sorted(o.key for o in workspace.list("drafts/") if f"/{draft_id}/" in o.key)
    if not versions:
        raise OperationError("no_such_draft", f"No draft {draft_id}.")
    return Draft.model_validate_json(workspace.get(versions[-1]) or b"")


def _later_than(version: str) -> str:
    """A version stamp for now that sorts after the given one, even within the same second."""
    now = _now()
    if now > version:
        return now
    last = datetime.strptime(version, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
    return (last + timedelta(seconds=1)).strftime("%Y%m%dT%H%M%SZ")


def _check(sources: ObjectStore, workspace: ObjectStore, mapping: Mapping) -> tuple[str, list[str]]:
    """Validate against the schema and the dataset's newest profile. Raises no_such_dataset for an unknown one."""
    profile = _profile(sources, workspace, GetProfileIn(source=mapping.source, dataset=mapping.dataset))
    return profile.snapshot, validate(mapping, load_schema(), profile)


def create_mapping_draft(sources: ObjectStore, workspace: ObjectStore):
    def run(ctx: RequestContext, inp: CreateDraftIn) -> Draft:
        mapping = Mapping.model_validate(inp.model_dump())
        snapshot, problems = _check(sources, workspace, mapping)
        draft = Draft(draft_id=f"draft-{_now()}-{secrets.token_hex(2)}", source=mapping.source, dataset=mapping.dataset,
                      status="draft", version=_now(), created_by=ctx.user_id, checked_against=snapshot,
                      problems=problems, mapping=mapping)
        _save(workspace, draft)
        return draft
    return run


def update_mapping_draft(sources: ObjectStore, workspace: ObjectStore):
    def run(ctx: RequestContext, inp: UpdateDraftIn) -> Draft:
        current = _current(workspace, inp.draft_id)
        mapping = Mapping.model_validate(inp.model_dump(exclude={"draft_id"}))
        if (mapping.source, mapping.dataset) != (current.source, current.dataset):
            raise OperationError("wrong_dataset", f"Draft {inp.draft_id} maps {current.source}/{current.dataset}; "
                                                  "create a new draft for another dataset.")
        snapshot, problems = _check(sources, workspace, mapping)
        draft = Draft(draft_id=current.draft_id, source=current.source, dataset=current.dataset, status="draft",
                      version=_later_than(current.version), created_by=current.created_by,
                      checked_against=snapshot, problems=problems, mapping=mapping)
        _save(workspace, draft)
        return draft
    return run


def get_mapping_draft(workspace: ObjectStore):
    def run(ctx: RequestContext, inp: GetDraftIn) -> Draft:
        return _with_status(workspace, _current(workspace, inp.draft_id))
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
    draft_id: str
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
    return PreviewOut(draft_id=draft.draft_id, version=draft.version, status="tested", snapshot=snapshot,
                      rows_in=r.rows_in, entities=len(r.entities), relationships=len(r.relationships),
                      rejected=len(r.rejects), by_target=list(by_target.values()), by_type=list(by_type.values()),
                      rejects=list(rejects.values()), unmapped=r.unmapped)


def preview_mapping(sources: ObjectStore, workspace: ObjectStore):
    def run(ctx: RequestContext, inp: GetDraftIn) -> PreviewOut:
        draft = _current(workspace, inp.draft_id)
        if draft.problems:
            raise OperationError("draft_has_problems", f"Draft {draft.draft_id} has {len(draft.problems)} problems; "
                                                       "fix them with onboarding_update_mapping_draft first.")
        where = GetProfileIn(source=draft.source, dataset=draft.dataset)
        profile = _profile(sources, workspace, where)
        snapshot, keys = _snapshot_files(sources, where)
        files = [(k.rsplit("/", 1)[1], sources.get(k) or b"") for k in keys]
        columns = {t.name: [c.name for c in t.columns] for t in profile.tables}
        result = apply(draft.mapping, load_schema(), tables_from_files(files), columns)
        out = _summary(draft, snapshot, result)
        workspace.put(_preview_key(draft), out.model_dump_json().encode())
        return out.model_copy(update={"status": _with_status(workspace, draft).status})
    return run


def approve_mapping(workspace: ObjectStore):
    def run(ctx: RequestContext, inp: GetDraftIn) -> Draft:
        draft = _with_status(workspace, _current(workspace, inp.draft_id))
        if draft.status == "draft":
            raise OperationError("not_tested", f"Draft {draft.draft_id} version {draft.version} has not been "
                                               "previewed; preview it and look at the result first.")
        if draft.status == "active":
            return draft
        approval = Approval(draft_id=draft.draft_id, version=draft.version, approved_by=ctx.user_id,
                            approved_at=_now())
        workspace.put(_approval_key(draft), approval.model_dump_json().encode())
        workspace.put(_active_key(draft), approval.model_dump_json().encode())
        return _with_status(workspace, draft)
    return run


def operations(sources: ObjectStore, workspace: ObjectStore) -> list[Operation]:
    return [
        Operation(
            name="onboarding_list_sources",
            version=1,
            group="Data onboarding",
            description=("Lists the data sources in the lake that can be onboarded: each source, its datasets, "
                         "the snapshots taken of each dataset (newest first) and the files in the newest one. A "
                         "dataset with layout 'flat' was pulled without snapshots and lists its files directly. "
                         "Use first, before creating a mapping draft, or when asked what sources or snapshots "
                         "exist. Reads nothing inside the files; use the source profile for that."),
            input_model=ListSourcesIn,
            output_model=ListSourcesOut,
            kind="read",
            risk_tier="direct",
            audit_event="sources_listed",
            display_hint="sources",
            handler=list_sources(sources),
        ),
        Operation(
            name="onboarding_get_source_profile",
            version=1,
            group="Data onboarding",
            description=("Profiles one snapshot of a dataset, by code. Each file is read as a table; a list of "
                         "records inside a row becomes a nested table named <parent>.<column>, and nested objects "
                         "become dotted columns. For every table: its row count and its columns, each with the kind "
                         "of value (text, number, boolean, date, object, list), how many rows are filled, how many "
                         "distinct values, and the columns empty in every row. A column with few repeating values "
                         "(codes, classes, statuses, names that recur) lists them with their counts; use those exact "
                         "values in a mapping's route, lookups and filters. Use before proposing a "
                         "mapping, and to answer what a source's files contain. "
                         "Takes the newest snapshot unless one is named; a flat dataset profiles its own files."),
            input_model=GetProfileIn,
            output_model=Profile,
            kind="read",
            risk_tier="direct",
            audit_event="source_profiled",
            display_hint="profile",
            errors=(NamedError("no_such_dataset", "The source or dataset does not exist; list the sources first."),
                    NamedError("no_such_snapshot", "The snapshot does not exist; the message lists those that do.")),
            handler=get_source_profile(sources, workspace),
        ),
        Operation(
            name="onboarding_create_mapping_draft",
            version=1,
            group="Data onboarding",
            description=("Saves a mapping as a new draft and checks it, by code, against the standard schema and "
                         "the dataset's newest profile. Returns the draft with its id and a list of problems; an "
                         "empty list means the mapping is consistent. A draft with problems is still saved: fix "
                         "them and update it. Read the schema and the source profile before proposing a mapping."),
            input_model=CreateDraftIn,
            output_model=Draft,
            kind="write",
            risk_tier="direct",
            audit_event="mapping_draft_created",
            display_hint="mapping",
            errors=(NamedError("no_such_dataset", "The source or dataset does not exist; list the sources first."),),
            handler=create_mapping_draft(sources, workspace),
        ),
        Operation(
            name="onboarding_update_mapping_draft",
            version=1,
            group="Data onboarding",
            description=("Replaces a draft's mapping with the whole mapping given, checks it again against the "
                         "standard schema and the dataset's newest profile, and saves it as a new version of the "
                         "same draft; earlier versions are kept. Returns the draft with its problems; an empty "
                         "list means the mapping is consistent. Use to fix the problems a draft reports or to "
                         "change it as asked. The source and dataset cannot change."),
            input_model=UpdateDraftIn,
            output_model=Draft,
            kind="write",
            risk_tier="direct",
            audit_event="mapping_draft_updated",
            display_hint="mapping",
            errors=(NamedError("no_such_draft", "No draft has that id."),
                    NamedError("wrong_dataset", "The mapping names another source or dataset than the draft."),
                    NamedError("no_such_dataset", "The source or dataset does not exist; list the sources first.")),
            handler=update_mapping_draft(sources, workspace),
        ),
        Operation(
            name="onboarding_preview_mapping",
            version=1,
            group="Data onboarding",
            description=("Dry-runs a draft's current version over the dataset's newest snapshot, by code, and "
                         "writes nothing to the graph: how many entities of each type and kind and relationships "
                         "of each type it produces, with a few samples; rows rejected, grouped by reason; "
                         "relationship ends that match no entity; and the columns the mapping leaves unread. The "
                         "draft becomes tested. Use once a draft has no problems, to show what the mapping would "
                         "load before it is submitted; after changing the draft, preview again."),
            input_model=GetDraftIn,
            output_model=PreviewOut,
            kind="read",
            risk_tier="direct",
            audit_event="mapping_previewed",
            display_hint="preview",
            errors=(NamedError("no_such_draft", "No draft has that id."),
                    NamedError("draft_has_problems", "The draft still has problems; update it until it has none."),
                    NamedError("no_such_dataset", "The draft's dataset no longer exists in the lake.")),
            handler=preview_mapping(sources, workspace),
        ),
        Operation(
            name="onboarding_approve_mapping",
            version=1,
            group="Data onboarding",
            description=("Makes a tested version of a draft the dataset's active mapping, replacing any earlier "
                         "one. Done by a person in the web panel after looking at the preview."),
            input_model=GetDraftIn,
            output_model=Draft,
            kind="write",
            risk_tier="direct",
            audit_event="mapping_approved",
            display_hint="mapping",
            exposure="panel",
            errors=(NamedError("no_such_draft", "No draft has that id."),
                    NamedError("not_tested", "The current version has not been previewed.")),
            handler=approve_mapping(workspace),
        ),
        Operation(
            name="onboarding_get_mapping_draft",
            version=1,
            group="Data onboarding",
            description=("Returns the current version of a mapping draft: its status, the problems found when it "
                         "was last checked, and the mapping itself."),
            input_model=GetDraftIn,
            output_model=Draft,
            kind="read",
            risk_tier="direct",
            audit_event="mapping_draft_read",
            display_hint="mapping",
            errors=(NamedError("no_such_draft", "No draft has that id."),),
            handler=get_mapping_draft(workspace),
        ),
    ]
