"""The file-backed AuditSink: one append-only JSON Lines file, hash-chained so tampering is detectable.

Each line is the record's fields plus `prev`, the hash of the line before it, and `hash`, the SHA-256 of `prev` and
the record. The chain continues across restarts and across processes: every append takes a lock on the file,
re-reads the last line's hash, writes, and releases, so the API and the MCP server writing the same file keep one
chain. `verify` walks a file and reports the first break. Records hold names, ids, outcomes and times; never
argument values, which the dispatcher keeps out of them before they reach any sink.
"""
from __future__ import annotations

import hashlib
import json
import threading
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path

try:
    import fcntl
except ImportError:                 # not a POSIX system: the lock is per process only
    fcntl = None

from app.core.ports.audit import AuditRecord

FIRST = "0" * 64


class FileAuditSink:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        _last_hash(self.path)       # fail at start, not at the first write, if the file cannot be read

    def append(self, record: AuditRecord) -> None:
        body = asdict(record)
        body["target_ids"] = list(record.target_ids)
        with self._lock, self.path.open("a", encoding="utf-8") as f, _locked(f):
            prev = _last_hash(self.path)
            digest = _hash(prev, body)
            f.write(json.dumps({**body, "prev": prev, "hash": digest}, sort_keys=True, separators=(",", ":")) + "\n")
            f.flush()


@contextmanager
def _locked(f):
    """An exclusive lock on the open file, held while the last hash is read and the line written."""
    if fcntl is None:
        yield
        return
    fcntl.flock(f.fileno(), fcntl.LOCK_EX)
    try:
        yield
    finally:
        fcntl.flock(f.fileno(), fcntl.LOCK_UN)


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
    """The hash of the file's last line, however long that line is: the tail read grows until it holds a whole line."""
    if not path.exists() or path.stat().st_size == 0:
        return FIRST
    with path.open("rb") as f:
        f.seek(0, 2)
        size = f.tell()
        window = 65536
        while True:
            f.seek(max(0, size - window))
            tail = f.read().rstrip(b"\n")
            if window >= size or b"\n" in tail:
                break
            window *= 4
        last = tail.rsplit(b"\n", 1)[-1]
    return json.loads(last)["hash"] if last else FIRST
