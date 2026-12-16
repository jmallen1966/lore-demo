"""The settings file: Lore's own settings that are neither secrets nor the lake's datasets, where things live. Read
once at start from the file LORE_SETTINGS names (lore.toml.example is the demo's); empty means the defaults, so a
deployment without the file runs as before. Two tables and nothing else: a key Lore does not read stops the start
naming it, as the lake file does."""
from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

TABLES = {"lake": {"sources", "workspace"}, "audit": {"path"}}


class SettingsError(ValueError):
    """The settings file is not usable; the message names the table and the key."""


@dataclass(frozen=True)
class Settings:
    sources: str = "sources"                            # the bucket area Lore reads the datasets from, read-only
    workspace: str = "workspace"                        # the bucket area Lore writes its own records to
    audit_path: str = "data/state/audit/audit.jsonl"    # the audit log file, with LORE_AUDIT_SINK=file

    def in_workspace(self, key: str) -> str:
        """Where a workspace object is under the bucket, for a person who wants the file."""
        return f"{self.workspace}/{key}"


def _area(value: object, where: str, key: str) -> str:
    if not isinstance(value, str) or not value or value != value.strip("/") or ".." in value.split("/"):
        raise SettingsError(f"{where}: [lake] {key} must be a folder under the bucket, without a leading or trailing "
                            f"slash; it is {value!r}")
    return value


def parse_settings(text: str, where: str = "lore.toml") -> Settings:
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise SettingsError(f"{where}: not valid TOML: {e}") from e
    for table, keys in data.items():
        if table not in TABLES:
            raise SettingsError(f"{where}: [{table}] is not a table Lore reads; the tables are "
                                f"{', '.join(f'[{t}]' for t in TABLES)}")
        if not isinstance(keys, dict):
            raise SettingsError(f"{where}: [{table}] is not a table")
        extra = keys.keys() - TABLES[table]
        if extra:
            raise SettingsError(f"{where}: [{table}] has a key Lore does not read: {', '.join(sorted(extra))}")
    lake, audit = data.get("lake", {}), data.get("audit", {})
    defaults = Settings()
    sources = _area(lake.get("sources", defaults.sources), where, "sources")
    workspace = _area(lake.get("workspace", defaults.workspace), where, "workspace")
    if sources == workspace:
        raise SettingsError(f"{where}: [lake] sources and workspace are the same area {sources!r}; the source area is "
                            "read-only and the workspace is written")
    path = audit.get("path", defaults.audit_path)
    if not isinstance(path, str) or not path:
        raise SettingsError(f"{where}: [audit] path must be a file path; it is {path!r}")
    return Settings(sources=sources, workspace=workspace, audit_path=path)


def load_settings(path: str | Path) -> Settings:
    p = Path(path)
    if not p.is_file():
        raise SettingsError(f"{p}: no such settings file; copy lore.toml.example and name it in LORE_SETTINGS")
    return parse_settings(p.read_text(encoding="utf-8"), str(p))
