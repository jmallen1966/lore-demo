"""The inventory listing, explore_list_inventory (architecture.md, section 13): what the lake holds to onboard and
what Lore has done with each dataset. The lake's source area is laid out as sources/<source>/<dataset>/<pull>/<file>,
or sources/<source>/<dataset>/<file> for a dataset pulled without snapshots; the listing walks the lake file's
inventory entries over it and reads nothing inside the files. In Explore, where general questions about the data
land, and an administrator's read; the one onboarding tool a model is listed."""
from __future__ import annotations

from collections import defaultdict

from pydantic import BaseModel, ConfigDict

from ....shared.context import RequestContext
from ....shared.lake import Lake
from ...mapping import Mapping
from ...mapping.templates import available, load_template
from ...ports.objectstore import ObjectStore
from ...registry import Operation
from ..descriptions import description
from .common import pull_names
from .ingest import Run, run_ids, run_key
from .mapping import Draft, versions, with_status

PULLS = 10


class ListSourcesIn(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Pull(BaseModel):
    name: str                       # the snapshot's name; "" for a flat dataset's own files
    load: Run | None = None         # the newest run that loaded this pull, the whole record, or none


class Dataset(BaseModel):
    name: str
    template: bool = False          # a source template ships for this dataset, the base of its mapping
    template_targets: list[str] = []    # the entity targets the template produces, in its order; [] without one
    mapping: str = "none"           # none, or the current version's status: draft, tested, active, superseded
    mapping_version: str = ""       # the current version, the UTC time it was saved
    problems: int = 0               # what the checker found on the current version; 0 means consistent
    open_questions: int = 0         # what the mapping job could not decide on the current version
    loads: int = 0                  # runs so far
    last_load: Run | None = None    # the newest run, the whole record
    pulls: list[Pull] = []          # the last ten pulls, newest first, each with the run that loaded it; one unnamed
                                    # pull for a flat dataset. A profile by name takes the pull's name.


class Source(BaseModel):
    name: str
    datasets: list[Dataset]


class IncidentsDataset(BaseModel):
    source: str
    dataset: str


class ListSourcesOut(BaseModel):
    sources: list[Source]                # the inventory datasets, by source
    incidents: list[IncidentsDataset]    # the incidents datasets: read as they are by the incident tools; not mapped today


def _targets(m: Mapping | None) -> list[str]:
    """The entity targets a mapping produces, in its order."""
    out: list[str] = []
    for e in (m.entities if m else []):
        for t in e.targets():
            if t not in out:
                out.append(t)
    return out


def _dataset_row(workspace: ObjectStore, source: str, dataset: str, snapshots: list[str], shipped: bool) -> Dataset:
    """What Lore has done with one dataset: its mapping's state, its loads and the newest load's outcome, and which of
    its pulls each load took. `snapshots` is the pull names newest first, [""] for a flat dataset's own files, []
    when nothing has landed."""
    row = Dataset(name=dataset, template=shipped, template_targets=_targets(load_template(source, dataset)) if shipped else [])
    found = versions(workspace, source, dataset)
    if found:
        draft = with_status(workspace, Draft.model_validate_json(workspace.get(found[-1]) or b""))
        row.mapping, row.mapping_version, row.problems = draft.status, draft.version, len(draft.problems)
        row.open_questions = len(draft.open_questions)
    by_pull: dict[str, Run] = {}
    for run_id in run_ids(workspace, source, dataset):           # oldest first, so the newest run of a pull stands
        r = Run.model_validate_json(workspace.get(run_key(source, dataset, run_id, "run.json")) or b"")
        by_pull[r.snapshot] = row.last_load = r
        row.loads += 1
    row.pulls = [Pull(name=n, load=by_pull.get(n)) for n in snapshots[:PULLS]]
    return row


def list_sources(store: ObjectStore, workspace: ObjectStore, lake: Lake):
    def run(ctx: RequestContext, inp: ListSourcesIn) -> ListSourcesOut:
        templates = set(available())
        tree: dict[str, list[Dataset]] = defaultdict(list)
        for e in sorted(lake.inventory(), key=lambda e: (e.source, e.dataset)):
            tree[e.source].append(_dataset_row(workspace, e.source, e.dataset, pull_names(store, e),
                                               (e.source, e.dataset) in templates))
        incidents = [IncidentsDataset(source=e.source, dataset=e.dataset)
                     for e in sorted(lake.incidents(), key=lambda e: (e.source, e.dataset))]
        return ListSourcesOut(sources=[Source(name=n, datasets=d) for n, d in tree.items()], incidents=incidents)
    return run


def operation(sources: ObjectStore, workspace: ObjectStore, lake: Lake) -> Operation:
    return Operation(
        name="explore_list_inventory",
        leads_to=('ingest_list_rejects',),
        version=1,
        group="Explore",
        excluded_roles=frozenset({"viewer", "reviewer", "editor"}),   # the inventory is an administrator's read, as its tools are
        description=description("explore_list_inventory"),          # the owner's text, in descriptions/
        input_model=ListSourcesIn,
        output_model=ListSourcesOut,
        kind="read",
        risk_tier="direct",
        audit_event="sources_listed",
        display_hint="sources",
        handler=list_sources(sources, workspace, lake),
    )
