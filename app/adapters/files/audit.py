"""The file-backed AuditSink: one append-only JSON Lines file, hash-chained so tampering is detectable.

Each line is the record's fields plus `prev`, the hash of the line before it, and `hash`, the SHA-256 of `prev` and
the record. The chain continues across restarts: the sink reads the last line's hash when it opens. `verify`
walks a file and reports the first break. Records hold names, ids, outcomes and times; never argument values,
which the dispatcher keeps out of them before they reach any sink.
"""
from __future__ import annotations

import hashlib
import json
import threading
from dataclasses import asdict
from pathlib import Path

from app.core.ports.audit import AuditRecord

FIRST = "0" * 64


class FileAuditSink:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._last = _last_hash(self.path)

    def append(self, record: AuditRecord) -> None:
        body = asdict(record)
        body["target_ids"] = list(record.target_ids)
        with self._lock:
            digest = _hash(self._last, body)
            line = json.dumps({**body, "prev": self._last, "hash": digest}, sort_keys=True, separators=(",", ":"))
            with self.path.open("a", encoding="utf-8") as f:
                f.write(line + "\n")
                f.flush()
            self._last = digest


def verify(path: str | Path) -> tuple[int, int | None]:
    """(records, first bad line number or None): a line is bad when its prev is not the hash before it or its hash
    is not the hash of prev and its own fields."""
    prev, n = FIRST, 0
    with Path(path).open(encoding="utf-8") as f:
        for n, raw in enumerate(f, start=1):
            line = json.loads(raw)
            body = {k: v for k, v in line.items() if k not in ("prev", "hash")}
            if line.get("prev") != prev or line.get("hash") != _hash(prev, body):
                return n - 1, n
            prev = line["hash"]
    return n, None


def _hash(prev: str, body: dict) -> str:
    return hashlib.sha256((prev + json.dumps(body, sort_keys=True, separators=(",", ":"))).encode()).hexdigest()


def _last_hash(path: Path) -> str:
    if not path.exists() or path.stat().st_size == 0:
        return FIRST
    with path.open("rb") as f:
        f.seek(0, 2)
        size = f.tell()
        f.seek(max(0, size - 65536))
        tail = f.read().splitlines()
    return json.loads(tail[-1])["hash"] if tail else FIRST
