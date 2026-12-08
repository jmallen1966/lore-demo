"""Data onboarding: connect a source and define how it maps to the standard schema (architecture.md, section 13).

onboarding_list_sources: what is in the lake to onboard. The lake's source area is laid out as
sources/<source>/<dataset>/<snapshot>/<file>; the tool mirrors that and reads nothing inside the files.
"""
from __future__ import annotations

from collections import defaultdict

from pydantic import BaseModel, ConfigDict

from ...shared.context import RequestContext
from ..ports.objectstore import ObjectStore
from ..registry import Operation


class ListSourcesIn(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Snapshot(BaseModel):
    name: str
    files: int
    bytes: int
    taken: str          # when the newest file in it was written


class Dataset(BaseModel):
    name: str
    snapshots: list[Snapshot]       # newest first
    latest_files: list[str]         # file names in the newest snapshot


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
            if len(parts) != 4 or not all(parts):
                continue    # not source/dataset/snapshot/file; ignored, never reported
            source, dataset, snapshot, file = parts
            tree[source][dataset][snapshot].append((file, obj.size, obj.modified))
        sources = []
        for source in sorted(tree):
            datasets = []
            for dataset in sorted(tree[source]):
                snaps = [Snapshot(name=s, files=len(f), bytes=sum(x[1] for x in f), taken=max(x[2] for x in f))
                         for s, f in tree[source][dataset].items()]
                snaps.sort(key=lambda s: s.name, reverse=True)
                latest = sorted(x[0] for x in tree[source][dataset][snaps[0].name])
                datasets.append(Dataset(name=dataset, snapshots=snaps, latest_files=latest))
            sources.append(Source(name=source, datasets=datasets))
        return ListSourcesOut(sources=sources)
    return run


def operations(sources: ObjectStore) -> list[Operation]:
    return [
        Operation(
            name="onboarding_list_sources",
            version=1,
            group="Data onboarding",
            description=("Lists the data sources in the lake that can be onboarded: each source, its datasets, "
                         "the snapshots taken of each dataset (newest first) and the files in the newest one. Use "
                         "first, before creating a mapping draft, or when asked what sources or snapshots exist. "
                         "Reads nothing inside the files; use the source profile for that."),
            input_model=ListSourcesIn,
            output_model=ListSourcesOut,
            kind="read",
            risk_tier="direct",
            audit_event="sources_listed",
            display_hint="sources",
            handler=list_sources(sources),
        ),
    ]
