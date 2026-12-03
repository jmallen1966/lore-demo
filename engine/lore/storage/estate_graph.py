"""The estate in FalkorDB, its own graph beside the runbooks: one node per thing (labelled with its type), the links
between them. Written by difference (engine/estate_build.py): new things added, changed things updated, things gone
from every source marked gone, never deleted, so what experts hang on a thing stays. The links the sources give are
rewritten each time; links anyone else adds are left alone. FalkorDB, and an in-memory stand-in for tests
(LORE_GRAPH_FAKE=1)."""
from __future__ import annotations

import json
import threading

from .. import config
from . import graph
from .runbook_graph import _flat

ORIGIN = "sources"   # the links the sources give; rewritten on every write


def name() -> str:
    return config.env("LORE_ESTATE_GRAPH_NAME", f"{graph.name()}_estate")


def _props(n: dict) -> dict:
    p = _flat({k: v for k, v in n.items() if k != "type"})
    p["state"] = "live"
    return p


def _same(a: dict, b: dict) -> bool:
    return json.dumps(a, sort_keys=True, default=str) == json.dumps(b, sort_keys=True, default=str)


class FalkorEstate:
    def __init__(self):
        from falkordb import FalkorDB
        db = FalkorDB(host=config.env("LORE_FALKORDB_HOST", "127.0.0.1"), port=int(config.env("LORE_FALKORDB_PORT", "6380")))
        self.g = db.select_graph(name())

    def _nodes(self) -> dict[str, tuple[str, dict]]:
        try:
            rows = self.g.query("MATCH (n) WHERE n.estate = true RETURN labels(n)[0], properties(n)").result_set
        except Exception as e:   # an empty graph doesn't exist yet
            if "empty" in str(e).lower() or "not exist" in str(e).lower():
                return {}
            raise
        return {p["id"]: (t, p) for t, p in rows}

    def write(self, estate: dict) -> dict:
        have = self._nodes()
        added = changed = gone = 0
        seen = set()
        for n in estate["nodes"]:
            p = {**_props(n), "estate": True}
            seen.add(n["id"])
            old = have.get(n["id"])
            if old is None:
                self.g.query(f"CREATE (n:{n['type']}) SET n = $p", {"p": p})
                added += 1
            elif old[0] != n["type"] or not _same({k: v for k, v in old[1].items()}, p):
                if old[0] != n["type"]:
                    self.g.query(f"MATCH (n {{id:$id}}) WHERE n.estate = true REMOVE n:{old[0]} SET n:{n['type']}", {"id": n["id"]})
                self.g.query("MATCH (n {id:$id}) WHERE n.estate = true SET n = $p", {"id": n["id"], "p": p})
                changed += 1
        for i, (_, p) in have.items():
            if i not in seen and p.get("state") != "gone":
                self.g.query("MATCH (n {id:$id}) WHERE n.estate = true SET n.state = 'gone'", {"id": i})
                gone += 1
        self.g.query("MATCH ()-[r]->() WHERE r.origin = $o DELETE r", {"o": ORIGIN})
        by_type: dict[str, list] = {}
        for e in estate["edges"]:
            by_type.setdefault(e["type"], []).append({"f": e["from"], "t": e["to"],
                                                      "p": {**_flat(e.get("properties") or {}), "sources": e["sources"],
                                                            "state": e.get("state", "check"), "origin": ORIGIN}})
        for t, rows in by_type.items():
            self.g.query(f"UNWIND $rows AS r MATCH (a {{id:r.f}}), (b {{id:r.t}}) WHERE a.estate = true AND b.estate = true "
                         f"CREATE (a)-[e:{t}]->(b) SET e = r.p", {"rows": rows})
        return {"added": added, "changed": changed, "gone": gone, "links": len(estate["edges"])}

    def read(self) -> dict:
        nodes = [{**p, "type": t} for t, p in self._nodes().values()]
        try:
            rows = self.g.query("MATCH (a)-[e]->(b) WHERE a.estate = true AND b.estate = true "
                                "RETURN type(e), a.id, b.id, properties(e)").result_set
        except Exception:
            rows = []
        return {"nodes": nodes, "edges": [{**(p or {}), "type": t, "from": a, "to": b} for t, a, b, p in rows]}


class MemoryEstate:
    """The same interface in memory, for tests."""

    def __init__(self):
        self.nodes: dict[str, dict] = {}
        self.edges: list[dict] = []

    def write(self, estate: dict) -> dict:
        added = changed = gone = 0
        seen = set()
        for n in estate["nodes"]:
            p = {**_props(n), "type": n["type"], "estate": True}
            seen.add(n["id"])
            if n["id"] not in self.nodes:
                added += 1
            elif not _same(self.nodes[n["id"]], p):
                changed += 1
            self.nodes[n["id"]] = p
        for i, p in self.nodes.items():
            if i not in seen and p.get("state") != "gone":
                p["state"] = "gone"
                gone += 1
        self.edges = [e for e in self.edges if e.get("origin") != ORIGIN] + [
            {**_flat(e.get("properties") or {}), "type": e["type"], "from": e["from"], "to": e["to"],
             "sources": e["sources"], "state": e.get("state", "check"), "origin": ORIGIN} for e in estate["edges"]]
        return {"added": added, "changed": changed, "gone": gone, "links": len(estate["edges"])}

    def read(self) -> dict:
        return {"nodes": [dict(p) for p in self.nodes.values()], "edges": [dict(e) for e in self.edges]}


_store = None
_lock = threading.Lock()


def get():
    global _store
    with _lock:
        if _store is None:
            _store = MemoryEstate() if config.env("LORE_GRAPH_FAKE") else FalkorEstate()
        return _store


def set_store(s) -> None:
    global _store
    _store = s
