"""The lake file: every dataset Lore reads from the client's lake, what it is and where it is. Read once at start
from the file LORE_LAKE_CONFIG names (lake.toml.example is the demo's); the tests build theirs from the same text.
Two kinds and nothing inferred: a dataset not listed is not read, and a missing field stops the start naming the
entry."""
from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

Kind = Literal["inventory", "incidents"]
KINDS: tuple[Kind, ...] = ("inventory", "incidents")
FIELDS = {"kind", "path", "pulls"}


class LakeConfigError(ValueError):
    """The lake file is not usable; the message names the entry and the field."""


@dataclass(frozen=True)
class Dataset:
    source: str
    dataset: str
    kind: Kind
    path: str           # under the bucket's source area, no leading or trailing slash
    pulls: bool         # True: one folder per pull under the path; False: one file per record

    @property
    def name(self) -> str:
        return f"{self.source} {self.dataset}"

    @property
    def prefix(self) -> str:
        return self.path + "/"


@dataclass(frozen=True)
class Lake:
    entries: tuple[Dataset, ...] = ()

    def inventory(self) -> list[Dataset]:
        return [e for e in self.entries if e.kind == "inventory"]

    def incidents(self) -> list[Dataset]:
        return [e for e in self.entries if e.kind == "incidents"]

    def find(self, source: str, dataset: str) -> Dataset | None:
        return next((e for e in self.entries if e.source == source and e.dataset == dataset), None)


def parse_lake(text: str, where: str = "lake.toml") -> Lake:
    """The file's text as a Lake. Every entry is [source.dataset] with exactly kind, path and pulls."""
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise LakeConfigError(f"{where}: not valid TOML: {e}") from e
    entries: list[Dataset] = []
    for source, datasets in data.items():
        if not isinstance(datasets, dict) or not datasets or not all(isinstance(v, dict) for v in datasets.values()):
            raise LakeConfigError(f"{where}: [{source}] is not a source with datasets; entries are [source.dataset]")
        for dataset, fields in datasets.items():
            entry = f"[{source}.{dataset}]"
            missing = FIELDS - fields.keys()
            extra = fields.keys() - FIELDS
            if missing:
                raise LakeConfigError(f"{where}: {entry} has no {', '.join(sorted(missing))}")
            if extra:
                raise LakeConfigError(f"{where}: {entry} has a field Lore does not read: {', '.join(sorted(extra))}")
            kind, path, pulls = fields["kind"], fields["path"], fields["pulls"]
            if kind not in KINDS:
                raise LakeConfigError(f"{where}: {entry} kind must be one of {', '.join(KINDS)}; it is {kind!r}")
            if not isinstance(path, str) or not path or path != path.strip("/") or ".." in path.split("/"):
                raise LakeConfigError(f"{where}: {entry} path must be a folder under the source area, without a "
                                      f"leading or trailing slash; it is {path!r}")
            if not isinstance(pulls, bool):
                raise LakeConfigError(f"{where}: {entry} pulls must be true or false; it is {pulls!r}")
            entries.append(Dataset(source=source, dataset=dataset, kind=kind, path=path, pulls=pulls))
    paths = [e.path for e in entries]
    if len(set(paths)) != len(paths):
        dup = next(p for p in paths if paths.count(p) > 1)
        raise LakeConfigError(f"{where}: two entries share the path {dup!r}")
    return Lake(tuple(entries))


def load_lake(path: str | Path) -> Lake:
    p = Path(path)
    if not p.is_file():
        raise LakeConfigError(f"{p}: no such lake file; copy lake.toml.example and name it in LORE_LAKE_CONFIG")
    return parse_lake(p.read_text(encoding="utf-8"), str(p))
