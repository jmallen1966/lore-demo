"""The graph index (DESIGN.md, "The graph index (FalkorDB)").

FalkorDB (lore-coldstart's graph and vector store, port 6380), graph `lore_demo`. The lake is the record of
truth; this is an index built from it. An `Incident` node per ingested incident, keyed by ticket number, with its
lake location, opened time, short description, trigger statement and vector on a cosine vector index (384
dimensions). Each saved group adds an `IncidentType` node, keyed by its group id, with its lake location and its
vector (the centroid of its members, on a second cosine index in the same space), `MEMBER_OF` links from its
members and `SIMILAR_TO` links between them.

A small interface with two implementations: FalkorDB, and an in-memory stand-in for tests (LORE_GRAPH_FAKE=1).
"""
from __future__ import annotations

import math
import threading

from .. import config
from . import embed

LABEL = "Incident"
GROUP = "IncidentType"


def name() -> str:
    return config.env("LORE_GRAPH_NAME", "lore_demo")


class FalkorGraph:
    def __init__(self):
        from falkordb import FalkorDB
        self.db = FalkorDB(host=config.env("LORE_FALKORDB_HOST", "127.0.0.1"),
                           port=int(config.env("LORE_FALKORDB_PORT", "6380")))
        self.g = self.db.select_graph(name())
        self._ready = False
        self._lock = threading.Lock()

    def _q(self, cypher: str, params: dict | None = None):
        with self._lock:
            if not self._ready:
                for lab in (LABEL, GROUP):
                    try:
                        self.g.query(f"CREATE VECTOR INDEX FOR (n:{lab}) ON (n.vector) "
                                     f"OPTIONS {{dimension:{embed.DIMENSION}, similarityFunction:'cosine'}}")
                    except Exception as e:   # already there
                        if "already" not in str(e).lower():
                            raise
                self._ready = True
        return self.g.query(cypher, params or {})

    def upsert(self, n: dict) -> None:
        self._q(f"MERGE (i:{LABEL} {{number:$number}}) SET i.folder=$folder, i.opened_at=$opened_at, "
                "i.short_description=$short_description, i.statement=$statement, i.signature=$signature, "
                "i.runbook=$runbook, i.vector=vecf32($vector)", {"runbook": "", **n})

    def delete(self, number: str) -> None:
        self._q(f"MATCH (i:{LABEL} {{number:$n}}) DETACH DELETE i", {"n": number})

    def numbers(self) -> list[str]:
        return sorted(r[0] for r in self._q(f"MATCH (i:{LABEL}) RETURN i.number").result_set)

    def neighbours(self, number: str, k: int) -> list[tuple[str, float]]:
        """The k incidents most alike to this one (itself excluded), with their cosine similarity."""
        v = self._q(f"MATCH (i:{LABEL} {{number:$n}}) RETURN i.vector", {"n": number}).result_set
        if not v:
            return []
        rows = self._q(f"CALL db.idx.vector.queryNodes('{LABEL}', 'vector', $k, vecf32($v)) YIELD node, score "
                       "RETURN node.number, score", {"k": k + 1, "v": [float(x) for x in v[0][0]]}).result_set
        return [(num, round(1 - float(dist), 6)) for num, dist in rows if num != number][:k]

    def vectors(self, numbers: list[str] | None = None) -> dict[str, list[float]]:
        """Each indexed incident's vector (those named, or all)."""
        rows = self._q(f"MATCH (i:{LABEL}) WHERE $all OR i.number IN $ns RETURN i.number, i.vector",
                       {"all": numbers is None, "ns": list(numbers or [])}).result_set
        return {n: [float(x) for x in v] for n, v in rows if v}

    def nodes(self) -> list[dict]:
        rows = self._q(f"MATCH (i:{LABEL}) RETURN i.number, i.folder, i.opened_at, i.short_description, i.statement, "
                       "i.signature")
        return [dict(zip(("number", "folder", "opened_at", "short_description", "statement", "signature"), r))
                for r in rows.result_set]

    def clear_incidents(self) -> None:
        """Delete every incident node and drop the incident vector index, so a rebuild starts with a clean index
        (deleted nodes otherwise leave entries in it). The index is recreated on the next query."""
        self._q(f"MATCH (i:{LABEL}) DETACH DELETE i")
        with self._lock:
            try:
                self.g.query(f"DROP VECTOR INDEX FOR (i:{LABEL}) ON (i.vector)")
            except Exception as e:   # not there
                if "not" not in str(e).lower() and "unable" not in str(e).lower():
                    raise
            self._ready = False

    def write_group(self, t: dict, links: list[tuple[str, str, float]]) -> None:
        """Create or update one saved group's node, its vector and its links; other groups are left alone."""
        self._q(f"MERGE (t:{GROUP} {{id:$id}}) SET t.name=$name, t.count=$count, t.folder=$folder",
                {"id": t["id"], "name": t["name"], "count": len(t["members"]), "folder": t["folder"]})
        if t.get("vector"):
            self._q(f"MATCH (t:{GROUP} {{id:$id}}) SET t.vector=vecf32($v)",
                    {"id": t["id"], "v": [float(x) for x in t["vector"]]})
        self._q(f"MATCH (:{LABEL})-[r:MEMBER_OF]->(:{GROUP} {{id:$id}}) DELETE r", {"id": t["id"]})
        for m in t["members"]:
            self._q(f"MATCH (i:{LABEL} {{number:$m}}), (t:{GROUP} {{id:$id}}) CREATE (i)-[:MEMBER_OF]->(t)",
                    {"m": m, "id": t["id"]})
        self._q(f"MATCH (a:{LABEL})-[s:SIMILAR_TO]-(b:{LABEL}) WHERE a.number IN $ms AND b.number IN $ms DELETE s",
                {"ms": t["members"]})
        for a, b, score in links:
            self._q(f"MATCH (a:{LABEL} {{number:$a}}), (b:{LABEL} {{number:$b}}) CREATE (a)-[:SIMILAR_TO {{score:$s}}]->(b)",
                    {"a": a, "b": b, "s": score})

    def link_types(self, a: str, rel: str, b: str) -> None:
        """Record that one type was merged into or split from another (MERGED_INTO, SPLIT_FROM)."""
        if rel not in ("MERGED_INTO", "SPLIT_FROM"):
            raise ValueError(rel)
        self._q(f"MATCH (a:{GROUP} {{id:$a}}), (b:{GROUP} {{id:$b}}) MERGE (a)-[:{rel}]->(b)", {"a": a, "b": b})

    def groups(self) -> list[dict]:
        rows = self._q(f"MATCH (t:{GROUP}) OPTIONAL MATCH (i:{LABEL})-[:MEMBER_OF]->(t) "
                       "RETURN t.id, t.name, t.folder, t.vector IS NOT NULL, collect(i.number)")
        return [dict(zip(("id", "name", "folder", "has_vector", "members"), r)) for r in rows.result_set]


class MemoryGraph:
    """The same interface in memory, for tests."""

    def __init__(self):
        self.inc: dict[str, dict] = {}
        self.types: dict[str, dict] = {}
        self.links: list[tuple[str, str, float]] = []
        self.type_links: list[tuple[str, str, str]] = []

    def upsert(self, n: dict) -> None:
        self.inc[n["number"]] = dict(n)

    def delete(self, number: str) -> None:
        self.inc.pop(number, None)
        self.links = [x for x in self.links if number not in x[:2]]

    def numbers(self) -> list[str]:
        return sorted(self.inc)

    def neighbours(self, number: str, k: int) -> list[tuple[str, float]]:
        v = self.inc.get(number, {}).get("vector")
        if not v:
            return []
        sims = [(n, round(sum(a * b for a, b in zip(v, o["vector"])) / (
            math.sqrt(sum(a * a for a in v)) * math.sqrt(sum(b * b for b in o["vector"]))), 6))
                for n, o in self.inc.items() if n != number]
        return sorted(sims, key=lambda x: (-x[1], x[0]))[:k]

    def vectors(self, numbers: list[str] | None = None) -> dict[str, list[float]]:
        return {n: list(o["vector"]) for n, o in self.inc.items()
                if o.get("vector") and (numbers is None or n in numbers)}

    def nodes(self) -> list[dict]:
        return [{k: v for k, v in n.items() if k != "vector"} for n in self.inc.values()]

    def clear_incidents(self) -> None:
        self.inc.clear()
        self.links = []

    def write_group(self, t: dict, links: list[tuple[str, str, float]]) -> None:
        ms = set(t["members"])
        self.types[t["id"]] = dict(t)
        self.links = [x for x in self.links if not (x[0] in ms and x[1] in ms)] + list(links)

    def link_types(self, a: str, rel: str, b: str) -> None:
        self.type_links.append((a, rel, b))

    def groups(self) -> list[dict]:
        return [{"id": t["id"], "name": t["name"], "folder": t["folder"], "has_vector": bool(t.get("vector")),
                 "members": [m for m in t["members"] if m in self.inc]} for t in self.types.values()]


_graph = None
_glock = threading.Lock()


def get():
    global _graph
    with _glock:
        if _graph is None:
            _graph = MemoryGraph() if config.env("LORE_GRAPH_FAKE") else FalkorGraph()
        return _graph


def set_graph(g) -> None:
    global _graph
    _graph = g
