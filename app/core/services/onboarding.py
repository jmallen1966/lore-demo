"""Data onboarding: connect a source and define how it maps to the standard schema (architecture.md, section 13).

onboarding_list_sources: what is in the lake to onboard. The lake's source area is laid out as
sources/<source>/<dataset>/<snapshot>/<file>, or sources/<source>/<dataset>/<file> for a dataset pulled without
snapshots; the tool mirrors that and reads nothing inside the files.

onboarding_get_source_profile: what one snapshot's files contain, as counts and kinds, computed by code and kept
in the workspace under profiles/<source>/<dataset>/<snapshot>.json so it is computed once.
"""
from __future__ import annotations

from collections import defaultdict

from pydantic import BaseModel, ConfigDict, Field

from ...shared.context import RequestContext
from ...shared.errors import OperationError
from ..ingest.profile import Profile, profile_files
from ..ports.objectstore import ObjectStore
from ..registry import NamedError, Operation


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
    table: str = Field(default="", description="A table name (the file name without its extension) to see its "
                                               "columns. Empty gives the summary of every table.")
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


def get_source_profile(sources: ObjectStore, workspace: ObjectStore):
    def run(ctx: RequestContext, inp: GetProfileIn) -> Profile:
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
        if inp.table:
            tables = [t for t in profile.tables if t.name == inp.table]
            if not tables:
                raise OperationError("no_such_table", f"No table {inp.table} in this snapshot. Tables: "
                                                      f"{', '.join(t.name for t in profile.tables)}.")
            return profile.model_copy(update={"tables": tables})
        # the summary: every table, counts only, so the result stays small (output budget, section 11)
        return profile.model_copy(update={"tables": [t.model_copy(update={"columns": [], "empty_columns": []})
                                                     for t in profile.tables]})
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
            description=("Profiles one snapshot of a dataset, by code. Without a table name: a summary, each "
                         "file read as a table with its row count and how many columns have values. With a "
                         "table name: that table's columns, each with the kind of value (text, number, boolean, "
                         "date, object, list), how many rows are filled, how many distinct values, the keys of "
                         "object cells, and the columns empty in every row. Counts and kinds only, never cell "
                         "values. Use before proposing a mapping, and to answer what a source's files contain. "
                         "Takes the newest snapshot unless one is named; a flat dataset profiles its own files."),
            input_model=GetProfileIn,
            output_model=Profile,
            kind="read",
            risk_tier="direct",
            audit_event="source_profiled",
            display_hint="profile",
            errors=(NamedError("no_such_dataset", "The source or dataset does not exist; list the sources first."),
                    NamedError("no_such_snapshot", "The snapshot does not exist; the message lists those that do."),
                    NamedError("no_such_table", "The table does not exist; the message lists those that do.")),
            handler=get_source_profile(sources, workspace),
        ),
    ]
