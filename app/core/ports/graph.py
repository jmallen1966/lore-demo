"""The GraphStore port: the approved state of the organisation graph, by behaviour (architecture.md, section 6).

Every node carries the scope it belongs to, client and domain, and every operation is bound to one scope: a
store never answers across scopes. Entities are identified by the core's own ids; the ids a database keeps for
itself never cross this port. An entity also carries the source keys it was loaded from, as "<source>:<key>", which
is how a later load finds it again.

An entity's fields are shared between its sources under one rule, merge_fields below, and every store applies it:
a source overwrites a field it gave before, fills one nobody gave, withdraws one it gave and no longer gives, and
leaves alone one another source gave. Which source gave each field is kept as field_sources, "<field>:<source>".
Every entity with a name also carries name_key, the name folded by fold_name, which match rules on the name use.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Protocol

SYSTEM_FIELDS = ("status", "last_seen_run", "source_keys", "source_names", "field_sources", "name_key")


def fold_name(name: Any) -> str:
    """A name reduced to what two sources are likely to agree on: lower case, letters and digits only."""
    return re.sub(r"[^a-z0-9]", "", str(name or "").lower())


def merge_fields(old: dict[str, Any] | None, fields: dict[str, Any], source: str) -> tuple[dict[str, Any], list[str]]:
    """The entity's fields after this source's record, and the field_sources list that says who gave each."""
    gave: dict[str, str] = {}
    if old:
        for entry in old.get("field_sources", []):
            f, _, s = entry.rpartition(":")
            gave[f] = s
    kept = {k: v for k, v in (old or {}).items() if k not in SYSTEM_FIELDS and k in gave and gave[k] != source}
    out = dict(kept)
    for k, v in fields.items():
        if k in kept:
            continue                                  # another source gave it; theirs stands
        out[k] = v
        gave[k] = source
    for k in [k for k, s in gave.items() if s == source and k not in fields]:
        del gave[k]                                   # withdrawn by the source that gave it
    return out, [f"{k}:{gave[k]}" for k in out if k in gave]


@dataclass(frozen=True)
class Scope:
    client_id: str
    domain: str


@dataclass(frozen=True)
class EntityRecord:
    id: str
    type: str
    fields: dict[str, Any]          # the schema fields, kind included, plus status, last_seen_run, and the paired
                                    # source_keys and source_names


@dataclass(frozen=True)
class Link:
    type: str
    direction: str                  # "out": the entity is the from end; "in": it is the to end
    other: EntityRecord             # the entity at the far end
    properties: dict[str, Any]      # the relationship's properties, last_seen_run included


class GraphStore(Protocol):
    def find_by_source_key(self, scope: Scope, source: str, key: str) -> str | None:
        """The core id of the entity loaded from this source record, or None."""
        ...

    def upsert_entity(self, scope: Scope, id: str, type: str, fields: dict[str, Any], source: str, key: str,
                      run_id: str) -> str:
        """Create or update the entity: its fields become exactly `fields`, it is active, it was last seen in
        `run_id`, and "<source>:<key>" is among its source keys, paired with the name this source gives it (the
        name field, or "" when the fields have none). The fields are merged under merge_fields, so `fields` is
        what this source gives, not necessarily what the entity ends up with. Returns "created" or "updated"."""
        ...

    def find_by_fields(self, scope: Scope, type: str, fields: dict[str, Any], without_source: str = "") -> list[str]:
        """The ids of the active entities of the type whose fields equal every given value (name_key included),
        leaving out those already loaded from `without_source`. Raises ValueError for a field the type lacks."""
        ...

    def link(self, scope: Scope, type: str, from_id: str, to_id: str, properties: dict[str, Any], run_id: str) -> None:
        """One relationship of this type between the two entities, with exactly these properties, last seen in
        `run_id`. A second call for the same ends and type updates it rather than adding another."""
        ...

    def retire(self, scope: Scope, source: str, run_id: str) -> int:
        """Retire every active entity loaded from the source that the run did not see. Returns how many."""
        ...

    def get_entity(self, scope: Scope, id: str) -> EntityRecord | None: ...

    def neighbours(self, scope: Scope, id: str) -> list[Link]:
        """Every relationship of the entity, in both directions, with the entity at the far end; by type,
        direction (out first) and the far end's name. Empty when the entity does not exist."""
        ...

    def search(self, scope: Scope, text: str, type: str = "", source: str = "", include_retired: bool = False,
               limit: int = 20) -> tuple[int, list[EntityRecord]]:
        """Entities whose name or a source name contains the text, case folded, or whose source key ends in it as
        ":<text>"; of the type when given; loaded by the source when given; active only unless retired are included.
        Returns how many matched and the first `limit` of them, most recently seen first, then by name."""
        ...

    def count(self, scope: Scope) -> dict[str, int]:
        """Active entities by type."""
        ...

    def clear(self, scope: Scope) -> int:
        """Delete every entity and relationship in the scope, retired ones too. Returns how many entities."""
        ...
