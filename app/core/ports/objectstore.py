"""The ObjectStore port: put, get, list, delete. Defined by behaviour; the first adapter is S3-compatible.

It runs as two configured instances: the client's lake as a read-only source, and the workspace the app owns.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class ObjectInfo:
    key: str
    size: int
    modified: str   # ISO 8601, UTC
    version_id: str = ""   # the store's version of this object when it keeps versions; "" when it does not


class ObjectStore(Protocol):
    def put(self, key: str, body: bytes) -> None: ...

    def get(self, key: str) -> bytes | None:
        """The object's bytes, or None when there is no such key."""
        ...

    def head(self, key: str) -> ObjectInfo | None:
        """The object's size, time and version without its bytes, or None when there is no such key. The version
        is what a manifest records so a later reader can get the same bytes back."""
        ...

    def list(self, prefix: str = "") -> list[ObjectInfo]:
        """Every object under the prefix, sorted by key."""
        ...

    def delete(self, key: str) -> None: ...


class ReadOnly(Exception):
    pass
