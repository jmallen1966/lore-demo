"""What the onboarding modules share (architecture.md, section 13): where a dataset's pulls lie in the lake and
how their files are read, the UTC stamps that name a mapping's versions and a load's runs, and the one way rejects
are counted for a preview and a load alike. No operation is defined here."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from pydantic import BaseModel

from ....shared.errors import OperationError
from ....shared.lake import Dataset as LakeDataset
from ....shared.lake import Lake
from ...mapping.apply import Reject
from ...ports.objectstore import ObjectStore

SAMPLE = 3          # records shown per target, relationship type and reject reason


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def later_than(stamp: str) -> str:
    """A stamp for now that sorts after the given one, even within the same second; "" means none before."""
    current = now()
    if current > stamp:
        return current
    last = datetime.strptime(stamp, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
    return (last + timedelta(seconds=1)).strftime("%Y%m%dT%H%M%SZ")


def pull_names(store: ObjectStore, e: LakeDataset) -> list[str]:
    """What the lake holds at an inventory entry: the pull names, newest first; [""] for a flat dataset with files;
    [] when nothing has landed yet."""
    rel = [o.key[len(e.prefix):] for o in store.list(e.prefix)]
    if e.pulls:
        return sorted({r.split("/")[0] for r in rel if r.count("/") == 1 and r.split("/")[0]}, reverse=True)
    return [""] if any(r and "/" not in r for r in rel) else []


def estate(lake: Lake, source: str, dataset: str) -> LakeDataset:
    """The lake entry an inventory operation works on. Raises no_such_dataset when the lake file does not list it, or
    lists it as an incidents dataset, which is read as it is and not mapped today."""
    e = lake.find(source, dataset)
    if e is None:
        raise OperationError("no_such_dataset", f"No dataset {dataset} in source {source}. Use explore_list_inventory "
                                                "to see what exists.")
    if e.kind != "inventory":
        raise OperationError("no_such_dataset", f"{e.name} is an incidents dataset: read as it is by the incident tools, "
                                                "not mapped or loaded today.")
    return e


def snapshot_files(store: ObjectStore, lake: Lake, source: str, dataset: str, snapshot: str = "") -> tuple[str, list[str]]:
    """The pull to work on and its file keys: the pull named, or the newest, or a flat dataset's own files with ""
    for its name. Raises the operations' named errors: no_such_dataset when the lake file lacks the dataset or
    nothing has landed, no_such_snapshot for a pull it does not have."""
    e = estate(lake, source, dataset)
    keys = [o.key for o in store.list(e.prefix)]
    if not keys:
        raise OperationError("no_such_dataset", f"Nothing has landed at {e.path} for {e.name} yet.")
    if not e.pulls:
        if snapshot:
            raise OperationError("no_such_snapshot", f"{e.name} is pulled without snapshots: it has one set of files.")
        return "", [k for k in keys if "/" not in k[len(e.prefix):]]
    names = pull_names(store, e)
    if snapshot:
        if snapshot not in names:
            raise OperationError("no_such_snapshot", f"No snapshot {snapshot} in {e.name}. "
                                                     f"Snapshots: {', '.join(names) or 'none yet'}.")
        chosen = snapshot
    elif names:
        chosen = names[0]
    else:
        raise OperationError("no_such_dataset", f"No pulls at {e.path} for {e.name} yet.")
    prefix = e.prefix + chosen + "/"
    return chosen, [k for k in keys if k.startswith(prefix) and "/" not in k[len(prefix):]]


def read_files(store: ObjectStore, keys: list[str]) -> list[tuple[str, bytes]]:
    """Each file as (name, bytes), the shape the profiler and the mapping engine read."""
    return [(k.rsplit("/", 1)[1], store.get(k) or b"") for k in keys]


class RejectCount(BaseModel):
    reason: str
    count: int
    examples: list[str]         # table and key of the first few


def reject_counts(rejects: list[Reject]) -> list[RejectCount]:
    """The rejects grouped by reason in order of first appearance, each with its count and its first few rows."""
    out: dict[str, RejectCount] = {}
    for j in rejects:
        c = out.setdefault(j.reason, RejectCount(reason=j.reason, count=0, examples=[]))
        c.count += 1
        if len(c.examples) < SAMPLE:
            c.examples.append(f"{j.table} {j.key}".strip())
    return list(out.values())
