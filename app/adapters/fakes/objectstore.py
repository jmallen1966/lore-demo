from __future__ import annotations

from datetime import datetime, timezone

from app.core.ports.objectstore import ObjectInfo, ReadOnly


class InMemoryObjectStore:
    def __init__(self, read_only: bool = False) -> None:
        self._objects: dict[str, tuple[bytes, str]] = {}
        self._versions: dict[str, int] = {}          # every put is a new version, as a versioned bucket does
        self.read_only = read_only

    def seed(self, key: str, body: bytes = b"{}") -> None:
        """For tests: put even when read-only."""
        self._objects[key] = (body, datetime.now(timezone.utc).isoformat())
        self._versions[key] = self._versions.get(key, 0) + 1

    def put(self, key: str, body: bytes) -> None:
        if self.read_only:
            raise ReadOnly(key)
        self.seed(key, body)

    def get(self, key: str) -> bytes | None:
        item = self._objects.get(key)
        return item[0] if item else None

    def head(self, key: str) -> ObjectInfo | None:
        item = self._objects.get(key)
        return ObjectInfo(key, len(item[0]), item[1], f"v{self._versions[key]}") if item else None

    def list(self, prefix: str = "") -> list[ObjectInfo]:
        return [ObjectInfo(k, len(b), m) for k, (b, m) in sorted(self._objects.items()) if k.startswith(prefix)]

    def delete(self, key: str) -> None:
        if self.read_only:
            raise ReadOnly(key)
        self._objects.pop(key, None)
