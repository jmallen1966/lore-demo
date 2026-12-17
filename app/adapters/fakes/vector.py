"""The in-memory VectorStore: the reference every adapter is measured against, and what the tests run on."""
from __future__ import annotations

from collections.abc import Sequence

from app.core.ports.vector import Alike, Hit, Scope, VectorEntry


def dot(a: Sequence[float], b: Sequence[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


class InMemoryVectorStore:
    def __init__(self):
        self._by_scope: dict[Scope, dict[str, VectorEntry]] = {}

    def _in(self, scope: Scope) -> dict[str, VectorEntry]:
        return self._by_scope.setdefault(scope, {})

    def upsert(self, scope: Scope, entries: Sequence[VectorEntry]) -> None:
        held = self._in(scope)
        for e in entries:
            held[e.id] = e

    def delete(self, scope: Scope, ids: Sequence[str]) -> None:
        held = self._in(scope)
        for id in ids:
            held.pop(id, None)

    def get(self, scope: Scope, ids: Sequence[str]) -> dict[str, VectorEntry]:
        held = self._in(scope)
        return {id: held[id] for id in ids if id in held}

    def search(self, scope: Scope, vector: Sequence[float], embedder: str, k: int, type: str = "") -> list[Hit]:
        hits = []
        for e in self._in(scope).values():
            if type and e.type != type:
                continue
            if e.embedder != embedder:
                raise ValueError(f"the index holds {e.embedder} vectors, not {embedder}: rebuild it")
            hits.append(Hit(id=e.id, score=dot(vector, e.vector)))
        return sorted(hits, key=lambda h: (-h.score, h.id))[:k]

    def alike(self, scope: Scope, type: str, threshold: float, k: int = 10) -> list[Alike]:
        entries = sorted((e for e in self._in(scope).values() if e.type == type), key=lambda e: e.id)
        out = []
        for i, a in enumerate(entries):
            near = sorted(((dot(a.vector, b.vector), b.id) for b in entries if b.id != a.id), reverse=True)[:k]
            for score, b_id in near:
                if score >= threshold and a.id < b_id:
                    out.append(Alike(a_id=a.id, b_id=b_id, score=score))
        return sorted(out, key=lambda p: (-p.score, p.a_id, p.b_id))

    def clear(self, scope: Scope) -> int:
        n = len(self._in(scope))
        self._by_scope[scope] = {}
        return n

    def count(self, scope: Scope) -> int:
        return len(self._in(scope))
