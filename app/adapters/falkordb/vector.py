"""The FalkorDB VectorStore: a graph of its own beside the app's graph, "<graph>-vectors", one Entry node per entity
with a vector index on its vector. A second store to the core even though the same server holds the graph: nothing
here reads an entity node, and nothing in the graph adapter reads an Entry. Every node carries client_id and domain
and every query is bound to them; text and vectors travel only as query parameters. FalkorDB's index answers with
cosine distance, 0 for the same; the port's score is 1 minus that."""
from __future__ import annotations

import threading
from collections.abc import Sequence
from typing import Any

from falkordb import FalkorDB

from app.core.ports.vector import Alike, Hit, Scope, VectorEntry

LABEL = "Entry"


class FalkorVectorStore:
    def __init__(self, host: str, port: int, graph: str, dimension: int):
        self._db = FalkorDB(host=host, port=port)
        self._name = f"{graph}-vectors"
        self._g = self._db.select_graph(self._name)
        self._dimension = dimension
        self._lock = threading.Lock()
        self._indexed = False

    def _query(self, text: str, params: dict[str, Any] | None = None):
        with self._lock:
            self._ensure_index()
            return self._g.query(text, params or {}).result_set

    def _ensure_index(self) -> None:
        """The two indexes, made once; FalkorDB refuses a second creation and that refusal is the sign they exist."""
        if self._indexed:
            return
        for text in (f"CREATE VECTOR INDEX FOR (e:{LABEL}) ON (e.vector) "
                     f"OPTIONS {{dimension: {int(self._dimension)}, similarityFunction: 'cosine'}}",
                     f"CREATE INDEX FOR (e:{LABEL}) ON (e.id)"):
            try:
                self._g.query(text)
            except Exception as e:                       # noqa: BLE001 - the client raises its base error for "already indexed"
                if "already" not in str(e).lower():
                    raise
        self._indexed = True

    @staticmethod
    def _bind(scope: Scope) -> dict[str, Any]:
        return {"c": scope.client_id, "d": scope.domain}

    def upsert(self, scope: Scope, entries: Sequence[VectorEntry]) -> None:
        # the vector index follows a vector set on a node that had one only when the property is cleared first
        # (FalkorDB 8.6, seen on a probe of 2026-12-17), so the write is two statements
        for e in entries:
            self._query(f"MERGE (e:{LABEL} {{id: $id, client_id: $c, domain: $d}}) "
                        f"SET e.type = $t, e.kind = $k, e.text = $x, e.embedder = $m, e.vector = NULL",
                        {**self._bind(scope), "id": e.id, "t": e.type, "k": e.kind, "x": e.text, "m": e.embedder})
            self._query(f"MATCH (e:{LABEL} {{id: $id, client_id: $c, domain: $d}}) SET e.vector = vecf32($v)",
                        {**self._bind(scope), "id": e.id, "v": list(e.vector)})

    def delete(self, scope: Scope, ids: Sequence[str]) -> None:
        if ids:
            self._query(f"MATCH (e:{LABEL}) WHERE e.client_id = $c AND e.domain = $d AND e.id IN $ids DELETE e",
                        {**self._bind(scope), "ids": list(ids)})

    def get(self, scope: Scope, ids: Sequence[str]) -> dict[str, VectorEntry]:
        if not ids:
            return {}
        rows = self._query(f"MATCH (e:{LABEL}) WHERE e.client_id = $c AND e.domain = $d AND e.id IN $ids "
                           f"RETURN e.id, e.type, e.kind, e.text, e.embedder, e.vector", {**self._bind(scope), "ids": list(ids)})
        return {r[0]: VectorEntry(id=r[0], type=r[1], kind=r[2], text=r[3], vector=tuple(r[5]), embedder=r[4]) for r in rows}

    def _embedders(self, scope: Scope, type: str) -> set[str]:
        rows = self._query(f"MATCH (e:{LABEL}) WHERE e.client_id = $c AND e.domain = $d AND ($t = '' OR e.type = $t) "
                           f"RETURN DISTINCT e.embedder", {**self._bind(scope), "t": type})
        return {r[0] for r in rows}

    def search(self, scope: Scope, vector: Sequence[float], embedder: str, k: int, type: str = "") -> list[Hit]:
        held = self._embedders(scope, type)
        if held - {embedder}:
            raise ValueError(f"the index holds {', '.join(sorted(held))} vectors, not {embedder}: rebuild it")
        rows = self._query(f"CALL db.idx.vector.queryNodes('{LABEL}', 'vector', $k, vecf32($v)) YIELD node, score "
                           f"WHERE node.client_id = $c AND node.domain = $d AND ($t = '' OR node.type = $t) "
                           f"RETURN node.id, score ORDER BY score, node.id LIMIT $n",
                           {**self._bind(scope), "v": list(vector), "k": k * 8, "t": type, "n": k})
        return [Hit(id=r[0], score=1.0 - float(r[1])) for r in rows]

    def alike(self, scope: Scope, type: str, threshold: float, k: int = 10) -> list[Alike]:
        rows = self._query(f"MATCH (e:{LABEL}) WHERE e.client_id = $c AND e.domain = $d AND e.type = $t "
                           f"RETURN e.id, e.vector", {**self._bind(scope), "t": type})
        out = []
        for id, vector in rows:
            near = self._query(f"CALL db.idx.vector.queryNodes('{LABEL}', 'vector', $k, vecf32($v)) YIELD node, score "
                               f"WHERE node.client_id = $c AND node.domain = $d AND node.type = $t AND node.id > $id "
                               f"RETURN node.id, score ORDER BY score, node.id LIMIT $n",
                               {**self._bind(scope), "v": list(vector), "k": (k + 1) * 8, "t": type, "id": id, "n": k})
            out.extend(Alike(a_id=id, b_id=r[0], score=1.0 - float(r[1])) for r in near if 1.0 - float(r[1]) >= threshold)
        return sorted(out, key=lambda p: (-p.score, p.a_id, p.b_id))

    def clear(self, scope: Scope) -> int:
        n = self.count(scope)
        self._query(f"MATCH (e:{LABEL}) WHERE e.client_id = $c AND e.domain = $d DELETE e", self._bind(scope))
        return n

    def count(self, scope: Scope) -> int:
        rows = self._query(f"MATCH (e:{LABEL}) WHERE e.client_id = $c AND e.domain = $d RETURN count(e)", self._bind(scope))
        return int(rows[0][0]) if rows else 0

    def delete_graph(self) -> None:
        """For a throwaway store in a conformance run."""
        with self._lock:
            self._g.delete()
