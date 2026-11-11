"""Record store: one folder per incident, read through a storage interface."""
from __future__ import annotations

from .. import config
from .base import RecordStore

_store: RecordStore | None = None


def get_store() -> RecordStore:
    global _store
    if _store is None:
        kind = config.store_kind()
        if kind in ("s3", "lake"):
            from .s3 import S3Store
            _store = S3Store()
        else:
            from .local import LocalStore
            _store = LocalStore()
    return _store


def set_store(store: RecordStore | None) -> None:
    global _store
    _store = store
