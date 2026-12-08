"""FalkorDB, which holds the estate graph: one connection per process, and properties as FalkorDB holds them."""
from __future__ import annotations

import json
import threading

from .. import config

_db = None
_lock = threading.Lock()


def graph(name: str):
    """The graph by name, on the one connection."""
    global _db
    with _lock:
        if _db is None:
            from falkordb import FalkorDB
            _db = FalkorDB(*config.falkordb())
    return _db.select_graph(name)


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
