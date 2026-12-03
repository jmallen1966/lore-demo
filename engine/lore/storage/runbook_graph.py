"""The runbooks in FalkorDB: a mirror of each runbook kept in the lake (`runbooks/<id>/runbook.json`), in its own
graph, apart from the incident index. Each node carries its runbook's id; writing a runbook replaces its nodes and
edges. A small interface with two implementations: FalkorDB, and an in-memory stand-in for tests (LORE_GRAPH_FAKE=1).
"""
from __future__ import annotations

import json
import threading

from .. import config
from . import embed, graph

NODE_TYPES = {"Trigger", "Service", "Signal", "Team", "Action", "Rule"}
EDGE_TYPES = {"ON", "CHECK", "HAS", "OWNS", "DOES", "IF", "LIMITS", "APPROVED_BY"}


def name() -> str:
    return config.env("LORE_RUNBOOK_GRAPH_NAME", f"{graph.name()}_runbooks")


def _flat(props: dict) -> dict:
    """Properties as FalkorDB holds them: text, numbers, booleans and lists of them; anything else as JSON text."""
    out = {}
    for k, v in props.items():
        if v is None:
            continue
        if isinstance(v, (str, int, float, bool)) or (isinstance(v, list) and all(isinstance(x, (str, int, float, bool)) for x in v)):
            out[k] = v
        else:
            out[k] = json.dumps(v)
    return out


class FalkorRunbooks:
    def __init__(self):
        from falkordb import FalkorDB
        db = FalkorDB(host=config.env("LORE_FALKORDB_HOST", "127.0.0.1"), port=int(config.env("LORE_FALKORDB_PORT", "6380")))
        self.g = db.select_graph(name())
        try:   # each runbook's vector, on its Trigger, for matching incidents to runbooks
            self.g.query(f"CREATE VECTOR INDEX FOR (n:Trigger) ON (n.vector) "
                         f"OPTIONS {{dimension:{embed.DIMENSION}, similarityFunction:'cosine'}}")
        except Exception as e:
            if "already" not in str(e).lower():
                raise

    def write(self, rb: dict) -> None:
        rid = rb["id"]
        self.g.query("MATCH (n {runbook:$rb}) DETACH DELETE n", {"rb": rid})
        for n in rb["nodes"]:
            if n["type"] not in NODE_TYPES:
                continue
            props = _flat({k: v for k, v in n.items() if k not in ("type", "counts")} | dict(n.get("counts") or {}))
            self.g.query(f"CREATE (n:{n['type']}) SET n = $p, n.runbook = $rb", {"p": props, "rb": rid})
        for e in rb["edges"]:
            if e["type"] not in EDGE_TYPES:
                continue
            props = _flat({k: v for k, v in e.items() if k not in ("type", "from", "to")})
            self.g.query(f"MATCH (a {{runbook:$rb, id:$f}}), (b {{runbook:$rb, id:$t}}) CREATE (a)-[r:{e['type']}]->(b) SET r = $p",
                         {"rb": rid, "f": e["from"], "t": e["to"], "p": props})
        if rb.get("vector"):
            self.g.query("MATCH (n:Trigger {runbook:$rb}) SET n.statement = $t, n.vector = vecf32($v)",
                         {"rb": rid, "t": (rb.get("statement") or {}).get("text", ""), "v": [float(x) for x in rb["vector"]]})

    def delete(self, rid: str) -> None:
        self.g.query("MATCH (n {runbook:$rb}) DETACH DELETE n", {"rb": rid})


class MemoryRunbooks:
    """The same interface in memory, for tests."""

    def __init__(self):
        self.books: dict[str, dict] = {}

    def write(self, rb: dict) -> None:
        self.books[rb["id"]] = json.loads(json.dumps(rb))

    def delete(self, rid: str) -> None:
        self.books.pop(rid, None)


_store = None
_lock = threading.Lock()


def get():
    global _store
    with _lock:
        if _store is None:
            _store = MemoryRunbooks() if config.env("LORE_GRAPH_FAKE") else FalkorRunbooks()
        return _store


def set_store(s) -> None:
    global _store
    _store = s
