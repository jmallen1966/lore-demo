"""Which incidents are in use. The held-back incidents are a plain list (data/holdout.yaml) saying which
incidents are not used yet, nothing about their content (DESIGN.md, "No answer key")."""
from __future__ import annotations

from functools import lru_cache

import yaml

from . import config
from .store import get_store


@lru_cache(maxsize=1)
def held_back() -> frozenset[str]:
    p = config.ROOT / "data" / "holdout.yaml"
    return frozenset((yaml.safe_load(p.read_text()) or {}).get("held_back", [])) if p.exists() else frozenset()


def is_working(incident_id: str) -> bool:
    return incident_id not in held_back()


def working_incidents() -> list[str]:
    """The incidents in use, oldest first."""
    store = get_store()
    ids = [i for i in store.list_incidents() if is_working(i)]
    return sorted(ids, key=lambda i: store.read_json(i, "meta.json")["start"])
