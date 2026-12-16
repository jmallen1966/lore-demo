"""The Mapping group (architecture.md, section 13): the profile of a pull, a dataset's mapping as versioned drafts
checked by code against the standard schema and the pull, the preview that dry-runs a version, and the approval a
person gives in the panel. Every operation here is panel-exposed: the mapping job's, run as the person, never a
model's (ruling of 2026-12-16).

A dataset has one mapping, versioned. Every version is kept under drafts/<source>/<dataset>/<UTC time>.json in the
workspace and the newest file is the current one. A version's status is derived on every read from what else the
workspace holds for it: a preview under previews/ makes it tested; an approval under approvals/ makes it active
while the dataset's pointer under active/ names it, and superseded once the pointer has moved on. A pull's profile
is computed once and kept under profiles/. Drafts live in the lake's workspace until the operational store exists."""
from __future__ import annotations

from typing import Any, Callable

from pydantic import BaseModel, ConfigDict, Field

from ....shared.context import RequestContext
from ....shared.errors import OperationError
from ....shared.lake import Lake
from ....shared.stamps import later_than, now
from ...ingest.profile import Profile, profile_files
from ...mapping import EntityMap, Gap, Mapping, RelationshipMap, Report, check, split_target
from ...mapping.apply import Result, apply, tables_from_files
from ...mapping.templates import load_template
from ...ports.objectstore import ObjectStore
from ...registry import NamedError, Operation
from ...schema import load as load_schema
from ..trust import TrustRow, join_trust, placement, trust_table
from .common import SAMPLE, RejectCount, estate, read_files, reject_counts, snapshot_files


# The profile of one pull.

class GetProfileIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: str = Field(description="The source name, as explore_list_inventory reports it.")
    dataset: str = Field(description="The dataset name within the source.")
    snapshot: str = Field(default="", description="A snapshot name; empty means the newest, or the dataset's "
                                                  "own files when it is flat.")
    refresh: bool = Field(default=False, description="Recompute even if a profile is already saved.")


def cached_profile(workspace: ObjectStore, source: str, dataset: str, snapshot: str,
                   files: Callable[[], list[tuple[str, bytes]]], refresh: bool = False) -> Profile:
    """The pull's profile from the workspace, or computed from its files, which are read only then, and kept."""
    cache = f"profiles/{source}/{dataset}/{snapshot or 'flat'}.json"
    if not refresh:
        saved = workspace.get(cache)
        if saved:
            try:
                return Profile.model_validate_json(saved)
            except ValueError:
                pass            # written by an older profiler; recompute
    profile = profile_files(source, dataset, snapshot, files())
    workspace.put(cache, profile.model_dump_json().encode())
    return profile


def profile_of(sources: ObjectStore, workspace: ObjectStore, lake: Lake, source: str, dataset: str,
               snapshot: str = "", refresh: bool = False) -> Profile:
    """The profile of the pull named, or the newest. Raises no_such_dataset and no_such_snapshot."""
    chosen, keys = snapshot_files(sources, lake, source, dataset, snapshot)
    return cached_profile(workspace, source, dataset, chosen, lambda: read_files(sources, keys), refresh)


def get_source_profile(sources: ObjectStore, workspace: ObjectStore, lake: Lake):
    def run(ctx: RequestContext, inp: GetProfileIn) -> Profile:
        # the whole profile in one call: onboarding runs rarely, so completeness beats a small result here
        return profile_of(sources, workspace, lake, inp.source, inp.dataset, inp.snapshot, inp.refresh)
    return run


# The drafts: one mapping per dataset, versioned.

class CreateDraftIn(BaseModel):
    """The dataset's first mapping. With no entities given, the shipped template is copied as version one; with
    them, the mapping given is saved. Either way it is checked against the pull named or the newest. A dataset has
    one mapping; when it exists, update it instead."""
    model_config = ConfigDict(extra="forbid")
    source: str
    dataset: str
    snapshot: str = ""                          # the pull to check against; empty means the newest
    schema_version: int | None = None           # with entities: the schema version the mapping targets
    entities: list[EntityMap] | None = None     # omitted: start from the shipped template
    relationships: list[RelationshipMap] = []
    open_questions: list[str] = []              # what the mapping job could not decide, for a person
    additions: list[dict[str, Any]] = []        # the rules the mapping model added to the template, as it wrote them


class UpdateDraftIn(Mapping):
    """The whole new mapping for the dataset named by source and dataset, saved as the next version and checked
    against the pull named or the newest."""
    snapshot: str = ""
    open_questions: list[str] = []
    additions: list[dict[str, Any]] = []        # carried from version to version by the job that made them


class DatasetIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: str = Field(description="The source the mapping is for, as listed by explore_list_inventory.")
    dataset: str = Field(description="The dataset within the source.")


class Draft(BaseModel):
    source: str
    dataset: str
    status: str                 # draft, tested, active, superseded (architecture.md, section 13); derived on read
    version: str                # the UTC time this version was saved
    created_by: str             # who saved this version
    approved_by: str = ""
    checked_against: str        # the snapshot whose profile the mapping was validated against; "" when flat
    problems: list[str]         # what the checker found; empty means the mapping is consistent
    notes: list[str] = []       # worth knowing, not wrong: what the mapping lists that this snapshot does not show
    gaps: list[Gap] = []        # the problems and notes a mapping job can close, structured
    open_questions: list[str] = []   # what the mapping job could not decide; a person answers with a change
    template: bool = False      # version one was the shipped template
    additions: list[dict[str, Any]] = []    # what the mapping model added to the template, so a reader can tell
                                            # the template's choices from the model's
    mapping: Mapping


class Approval(BaseModel):
    version: str
    approved_by: str
    approved_at: str
    first_for: list[str] = []       # the types the approval put this source first for


def draft_key(source: str, dataset: str, version: str) -> str:
    return f"drafts/{source}/{dataset}/{version}.json"


def preview_key(draft: Draft) -> str:
    return f"previews/{draft.source}/{draft.dataset}/{draft.version}.json"


def approval_key(draft: Draft) -> str:
    return f"approvals/{draft.source}/{draft.dataset}/{draft.version}.json"


def active_key(draft: Draft) -> str:
    return f"active/{draft.source}/{draft.dataset}.json"


def save(workspace: ObjectStore, draft: Draft) -> None:
    workspace.put(draft_key(draft.source, draft.dataset, draft.version), draft.model_dump_json().encode())


def versions(workspace: ObjectStore, source: str, dataset: str) -> list[str]:
    """The keys of the dataset's versions, oldest first."""
    prefix = f"drafts/{source}/{dataset}/"
    return sorted(o.key for o in workspace.list(prefix) if "/" not in o.key[len(prefix):])   # this dataset's own files


def current(workspace: ObjectStore, source: str, dataset: str) -> Draft:
    """The newest version of the dataset's mapping, status as stored. Raises no_such_draft."""
    found = versions(workspace, source, dataset)
    if not found:
        raise OperationError("no_such_draft", f"No mapping draft for {source}/{dataset}; create one.")
    return Draft.model_validate_json(workspace.get(found[-1]) or b"")


def with_status(workspace: ObjectStore, draft: Draft) -> Draft:
    """The draft with its status derived from what the workspace holds for the version: a preview makes it tested,
    an approval makes it active while the dataset points at it, and superseded once the dataset points elsewhere."""
    approved = workspace.get(approval_key(draft))
    if approved:
        a = Approval.model_validate_json(approved)
        active = workspace.get(active_key(draft))
        pointer = Approval.model_validate_json(active) if active else None
        live = pointer is not None and pointer.version == draft.version
        return draft.model_copy(update={"status": "active" if live else "superseded", "approved_by": a.approved_by})
    if workspace.get(preview_key(draft)):
        return draft.model_copy(update={"status": "tested"})
    return draft


def _check(sources: ObjectStore, workspace: ObjectStore, lake: Lake, mapping: Mapping, snapshot: str = "") -> tuple[str, Report]:
    """Check against the schema and the profile of the pull named, or the dataset's newest: the snapshot and the
    report. Raises no_such_dataset for an unknown dataset, no_such_snapshot for an unknown pull."""
    profile = profile_of(sources, workspace, lake, mapping.source, mapping.dataset, snapshot)
    return profile.snapshot, check(mapping, load_schema(), profile)


def _draft(ctx: RequestContext, mapping: Mapping, version: str, snapshot: str, report: Report, open_questions: list[str],
           template: bool, additions: list[dict[str, Any]]) -> Draft:
    return Draft(source=mapping.source, dataset=mapping.dataset, status="draft", version=version, created_by=ctx.user_id,
                 checked_against=snapshot, problems=report.problems, notes=report.notes, gaps=report.gaps,
                 open_questions=open_questions, template=template, additions=additions, mapping=mapping)


def create_mapping_draft(sources: ObjectStore, workspace: ObjectStore, lake: Lake):
    def run(ctx: RequestContext, inp: CreateDraftIn) -> Draft:
        if versions(workspace, inp.source, inp.dataset):
            raise OperationError("draft_exists", f"{inp.source}/{inp.dataset} already has a mapping draft; "
                                                 "read it with mapping_get_draft and update it.")
        estate(lake, inp.source, inp.dataset)
        if inp.entities is None:                    # version one is the shipped template, copied by code
            mapping = load_template(inp.source, inp.dataset)
            if mapping is None:
                raise OperationError("no_template", f"No source template ships for {inp.source}/{inp.dataset}; "
                                                    "the whole mapping is written from the profile and the schema.")
            template = True
        else:
            if inp.schema_version is None:
                raise OperationError("invalid_input", "A mapping given in full names its schema_version.")
            mapping = Mapping(source=inp.source, dataset=inp.dataset, schema_version=inp.schema_version,
                              entities=inp.entities, relationships=inp.relationships)
            template = False
        snapshot, report = _check(sources, workspace, lake, mapping, inp.snapshot)
        draft = _draft(ctx, mapping, now(), snapshot, report, inp.open_questions, template, inp.additions)
        save(workspace, draft)
        return draft
    return run


def update_mapping_draft(sources: ObjectStore, workspace: ObjectStore, lake: Lake):
    def run(ctx: RequestContext, inp: UpdateDraftIn) -> Draft:
        mapping = Mapping.model_validate(inp.model_dump(exclude={"snapshot", "open_questions", "additions"}))
        before = current(workspace, mapping.source, mapping.dataset)
        snapshot, report = _check(sources, workspace, lake, mapping, inp.snapshot)
        draft = _draft(ctx, mapping, later_than(before.version), snapshot, report, inp.open_questions, before.template,
                       inp.additions)
        save(workspace, draft)
        return draft
    return run


def get_mapping_draft(workspace: ObjectStore):
    def run(ctx: RequestContext, inp: DatasetIn) -> Draft:
        return with_status(workspace, current(workspace, inp.source, inp.dataset))
    return run


# The preview: a dry run of the current version.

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
    left_out: dict[str, dict[str, int]] = {}    # rows an entity table dropped with nothing to map, by rule: where, skip, blank
    trust: list[TrustRow] = []      # per type produced, the trust row as it stands once this mapping is approved
    open_questions: list[str] = []  # the draft's, so the person approving sees what the mapping job could not decide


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
    return PreviewOut(source=draft.source, dataset=draft.dataset, version=draft.version, status="tested",
                      snapshot=snapshot,
                      rows_in=r.rows_in, entities=len(r.entities), relationships=len(r.relationships),
                      rejected=len(r.rejects), by_target=list(by_target.values()), by_type=list(by_type.values()),
                      rejects=reject_counts(r.rejects), unmapped=r.unmapped, left_out=r.left_out)


def preview_mapping(sources: ObjectStore, workspace: ObjectStore, lake: Lake):
    def run(ctx: RequestContext, inp: DatasetIn) -> PreviewOut:
        draft = current(workspace, inp.source, inp.dataset)
        if draft.problems:
            raise OperationError("draft_has_problems", f"The {draft.source}/{draft.dataset} mapping has "
                                                       f"{len(draft.problems)} problems; fix them with "
                                                       "mapping_update_draft first.")
        snapshot, keys = snapshot_files(sources, lake, draft.source, draft.dataset)
        files = read_files(sources, keys)           # read once: for the profile when it is not kept yet, and for the run
        profile = cached_profile(workspace, draft.source, draft.dataset, snapshot, lambda: files)
        columns = {t.name: [c.name for c in t.columns] for t in profile.tables}
        result = apply(draft.mapping, load_schema(), tables_from_files(files), columns)
        out = _summary(draft, snapshot, result)
        out.open_questions = draft.open_questions
        out.trust = placement(trust_table(workspace), _types_of(out), draft.source)
        workspace.put(preview_key(draft), out.model_dump_json().encode())
        return out.model_copy(update={"status": with_status(workspace, draft).status})
    return run


# The approval: a person's act in the panel.

class ApproveIn(DatasetIn):
    first_for: list[str] = Field(default=[], description="The entity types for which this source is to be trusted "
                                                          "above the sources that mapped them before it; every other "
                                                          "type the mapping produces puts it after them.")


def approve_mapping(workspace: ObjectStore):
    def run(ctx: RequestContext, inp: ApproveIn) -> Draft:
        draft = with_status(workspace, current(workspace, inp.source, inp.dataset))
        if draft.status == "draft":
            raise OperationError("not_tested", f"Version {draft.version} of the {draft.source}/{draft.dataset} "
                                               "mapping has not been previewed; preview it and look at the result first.")
        if draft.status == "active":
            return draft
        preview = PreviewOut.model_validate_json(workspace.get(preview_key(draft)) or b"")
        types = _types_of(preview)
        unknown = [t for t in inp.first_for if t not in types]
        if unknown:
            raise OperationError("bad_types", f"This mapping produces no {', '.join(unknown)}; its types are "
                                              f"{', '.join(types)}.")
        approval = Approval(version=draft.version, approved_by=ctx.user_id, approved_at=now(), first_for=inp.first_for)
        workspace.put(approval_key(draft), approval.model_dump_json().encode())
        workspace.put(active_key(draft), approval.model_dump_json().encode())
        join_trust(workspace, types, draft.source, inp.first_for)    # the source joins the trust rows of its types
        return with_status(workspace, draft)
    return run


# Panel-only, every one: no model reads these descriptions, so each is one line of contract.

def operations(sources: ObjectStore, workspace: ObjectStore, lake: Lake) -> list[Operation]:
    return [
        Operation(
            name="mapping_get_source_profile",
            version=1,
            group="Mapping",
            description=("Profiles one pull of a dataset by code, the newest unless one is named: each table's rows "
                         "and columns, each column's kind of value, fill, distinct count and, for codes, every value "
                         "with its count."),
            input_model=GetProfileIn,
            output_model=Profile,
            kind="read",
            risk_tier="direct",
            audit_event="source_profiled",
            display_hint="profile",
            exposure="panel",
            errors=(NamedError("no_such_dataset", "The source or dataset does not exist; list the sources first."),
                    NamedError("no_such_snapshot", "The snapshot does not exist; the message lists those that do.")),
            handler=get_source_profile(sources, workspace, lake),
        ),
        Operation(
            name="mapping_get_draft",
            version=1,
            group="Mapping",
            description=("Returns the current version of the dataset's mapping: its status, the problems, notes and "
                         "gaps of its last check, its open questions, and the mapping itself."),
            input_model=DatasetIn,
            output_model=Draft,
            kind="read",
            risk_tier="direct",
            audit_event="mapping_draft_read",
            display_hint="mapping",
            exposure="panel",
            errors=(NamedError("no_such_draft", "The dataset has no mapping draft yet."),),
            handler=get_mapping_draft(workspace),
        ),
        Operation(
            name="mapping_create_draft",
            version=1,
            group="Mapping",
            description=("Saves version one of the dataset's mapping, the shipped template when no entities are "
                         "given, checked against the standard schema and the pull named or the newest."),
            input_model=CreateDraftIn,
            output_model=Draft,
            kind="write",
            risk_tier="direct",
            audit_event="mapping_draft_created",
            display_hint="mapping",
            exposure="panel",
            errors=(NamedError("no_such_dataset", "The source or dataset does not exist, or is an incidents dataset."),
                    NamedError("draft_exists", "The dataset already has a mapping draft; update it."),
                    NamedError("no_template", "No template ships for the dataset: give the whole mapping."),
                    NamedError("invalid_input", "A mapping given in full needs its schema_version."),
                    NamedError("no_such_snapshot", "The dataset has no pull of that name.")),
            handler=create_mapping_draft(sources, workspace, lake),
        ),
        Operation(
            name="mapping_update_draft",
            version=1,
            group="Mapping",
            description=("Saves the whole mapping given as the dataset's next version, checked against the standard "
                         "schema and the pull named or the newest; earlier versions are kept."),
            input_model=UpdateDraftIn,
            output_model=Draft,
            kind="write",
            risk_tier="direct",
            audit_event="mapping_draft_updated",
            display_hint="mapping",
            exposure="panel",
            errors=(NamedError("no_such_draft", "The dataset has no mapping draft yet; create one."),
                    NamedError("no_such_dataset", "The source or dataset does not exist; list the sources first."),
                    NamedError("no_such_snapshot", "The dataset has no pull of that name; the sources listing names them.")),
            handler=update_mapping_draft(sources, workspace, lake),
        ),
        Operation(
            name="mapping_preview_draft",
            version=1,
            group="Mapping",
            description=("Dry-runs the current version of the dataset's mapping over its newest pull, writing nothing "
                         "to the graph, and marks it tested: counts and samples per target and type, rejects by "
                         "reason, unresolved ends, unread columns, the open questions and the trust rows as they "
                         "would stand."),
            input_model=DatasetIn,
            output_model=PreviewOut,
            kind="read",
            risk_tier="direct",
            audit_event="mapping_previewed",
            display_hint="preview",
            exposure="panel",
            errors=(NamedError("no_such_draft", "The dataset has no mapping draft yet."),
                    NamedError("draft_has_problems", "The draft still has problems; update it until it has none."),
                    NamedError("no_such_dataset", "The draft's dataset no longer exists in the lake.")),
            handler=preview_mapping(sources, workspace, lake),
        ),
        Operation(
            name="mapping_approve_draft",
            version=1,
            group="Mapping",
            description=("Makes the tested current version the dataset's active mapping and puts the source into the "
                         "trust row of every type the preview produced, first for the types the person chose."),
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
    ]
