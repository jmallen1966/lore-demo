"""Local-folder record store under data/records/incidents/<id>/."""
from __future__ import annotations

from pathlib import Path

from .. import config
from .base import RecordStore


class LocalStore(RecordStore):
    name = "local"

    def __init__(self, root: Path | None = None):
        self.root = Path(root or config.RECORDS_DIR) / "incidents"

    def list_incidents(self) -> list[str]:
        if not self.root.exists():
            return []
        return sorted(p.name for p in self.root.iterdir() if p.is_dir())

    def _path(self, incident_id: str, filename: str) -> Path:
        if "/" in incident_id or ".." in incident_id or "/" in filename or ".." in filename:
            raise ValueError("bad record path")
        return self.root / incident_id / filename

    def read_text(self, incident_id: str, filename: str) -> str:
        p = self._path(incident_id, filename)
        if not p.exists():
            raise FileNotFoundError(f"{incident_id}/{filename}")
        return p.read_text()

    def write_text(self, incident_id: str, filename: str, text: str) -> None:
        p = self._path(incident_id, filename)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
