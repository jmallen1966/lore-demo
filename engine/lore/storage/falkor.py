"""FalkorDB, which holds the three graphs (the incident index, the estate, the runbooks): one connection per process,
a graph by its kind, and properties as FalkorDB holds them."""
from __future__ import annotations

import json
import threading

from .. import config

_db = None
_lock = threading.Lock()


def graph(kind: str):
    """The graph of that kind (config.graph_name), on the one connection."""
    global _db
    with _lock:
        if _db is None:
            from falkordb import FalkorDB
            _db = FalkorDB(*config.falkordb())
    return _db.select_graph(config.graph_name(kind))


def vector_index(g, label: str, dimension: int) -> None:
    """A cosine vector index on `vector` for the label, made once."""
    try:
        g.query(f"CREATE VECTOR INDEX FOR (n:{label}) ON (n.vector) "
                f"OPTIONS {{dimension:{dimension}, similarityFunction:'cosine'}}")
    except Exception as e:   # already there
        if "already" not in str(e).lower():
            raise


def flat(props: dict) -> dict:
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
