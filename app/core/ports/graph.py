"""The GraphStore port: the approved state of the organisation graph, by behaviour (architecture.md, section 6).

Every node carries the scope it belongs to, client and domain, and every operation is bound to one scope: a
store never answers across scopes. Entities are identified by the core's own ids; the ids a database keeps for
itself never cross this port. An entity also carries the source keys it was loaded from, as "<source>:<key>", which
is how a later load finds it again.

An entity's fields are shared between its sources under one rule, merge_fields below, and every store applies it:
a source overwrites a field it gave before, fills one nobody gave, withdraws one it gave and no longer gives, and
leaves alone one another source gave. Which source gave each field is kept as field_sources, "<field>:<source>".
Every entity with a name also carries name_key, the name folded by fold_name, which match rules on the name use.
Matching across sources is never done here: the store finds duplicates by equal fields, and merges or splits
entities only when told to; the decisions and who made them belong to the core. A rejected match is kept on both
entities as not_this, so it is not asked again.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from collections.abc import Sequence
from typing import Any, Protocol

SYSTEM_FIELDS = ("status", "status_by", "last_seen_run", "source_keys", "source_names", "field_sources", "name_key",
                 "not_this")


def fold_name(name: Any) -> str:
    """A name reduced to what two sources are likely to agree on: lower case, letters and digits only."""
    return re.sub(r"[^a-z0-9]", "", str(name or "").lower())


def rank(trust: Sequence[str], source: str) -> int:
    """A source's place in a type's trust order; sources the order does not name come after all it does, equal."""
    return trust.index(source) if source in trust else len(trust)


def merge_fields(old: dict[str, Any] | None, fields: dict[str, Any], source: str,
                 trust: Sequence[str] = ()) -> tuple[dict[str, Any], list[str]]:
    """The entity's fields after this source's record, and the field_sources list that says who gave each. A field
    another source gave stands unless this source is more trusted for the type; without a trust order the first
    giver wins."""
    gave: dict[str, str] = {}
    if old:
        for entry in old.get("field_sources", []):
            f, _, s = entry.rpartition(":")
            gave[f] = s
    kept = {k: v for k, v in (old or {}).items() if k not in SYSTEM_FIELDS and k in gave and gave[k] != source
            and not (k in fields and rank(trust, source) < rank(trust, gave[k]))}
    out = dict(kept)
    for k, v in fields.items():
        if k in kept:
            continue                                  # another source gave it; theirs stands
        out[k] = v
        gave[k] = source
    for k in [k for k, s in gave.items() if s == source and k not in fields]:
        del gave[k]                                   # withdrawn by the source that gave it
    return out, [f"{k}:{gave[k]}" for k in out if k in gave]


def field_sources(props: dict[str, Any]) -> dict[str, str]:
    """Which source gave each field, field -> source, from the record's field_sources entries."""
    return dict(e.rpartition(":")[::2] for e in props.get("field_sources", []))


def merge_props(into: dict[str, Any], gone: dict[str, Any], into_id: str, from_id: str,
                trust: Sequence[str] = ()) -> dict[str, Any]:
    """`into`'s properties after `gone` joins it: each field, the name included, comes from the most trusted source
    that gave it, `into`'s standing on a tie; gone's source pairs and not_this marks are added, the source pairs are
    put in trust order, and the two ids drop out of not_this."""
    out = dict(into)
    gave = field_sources(into)
    for f, src in field_sources(gone).items():
        if f in gone and (f not in out or rank(trust, src) < rank(trust, gave.get(f, ""))):
            out[f], gave[f] = gone[f], src
    out["field_sources"] = [f"{f}:{src}" for f, src in gave.items() if f in out]
    keys, names = list(into.get("source_keys", [])), list(into.get("source_names", []))
    for k, n in zip(gone.get("source_keys", []), gone.get("source_names", [])):
        if k not in keys:
            keys.append(k)
            names.append(n)
    pairs = sorted(zip(keys, names), key=lambda kn: rank(trust, kn[0].split(":")[0]))
    out["source_keys"], out["source_names"] = [k for k, _ in pairs], [n for _, n in pairs]
    out["not_this"] = [x for x in dict.fromkeys(into.get("not_this", []) + gone.get("not_this", []))
                       if x not in (into_id, from_id)]
    out["name_key"] = fold_name(out.get("name"))
    return out


def split_props(props: dict[str, Any], source: str, new_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """(the entity's properties without the source, the new entity's properties) for a split. Raises KeyError when
    the source is not on the entity or is its only source. `props` carries id-free properties."""
    keys, names = list(props.get("source_keys", [])), list(props.get("source_names", []))
    mine = [i for i, k in enumerate(keys) if k.startswith(source + ":")]
    if not mine or len(mine) == len(keys):
        raise KeyError(f"split: {source} is not one of several sources of the entity")
    gave = field_sources(props)
    fields = {f: props[f] for f, src in gave.items() if src == source and f in props}
    if "kind" in props:
        fields.setdefault("kind", props["kind"])
    fields["name"] = names[mine[0]] or fields.get("name") or props.get("name", "")
    old = {k: v for k, v in props.items() if gave.get(k) != source}
    old["field_sources"] = [f"{f}:{src}" for f, src in gave.items() if src != source and f in old]
    old["source_keys"] = [k for i, k in enumerate(keys) if i not in mine]
    old["source_names"] = [n for i, n in enumerate(names) if i not in mine]
    old["not_this"] = list(dict.fromkeys(props.get("not_this", []) + [new_id]))
    old["name_key"] = fold_name(old.get("name"))
    new = {**fields, "status": "active", "last_seen_run": props.get("last_seen_run", ""),
           "source_keys": [keys[i] for i in mine], "source_names": [names[i] for i in mine],
           "field_sources": [f"{f}:{source}" for f in fields], "name_key": fold_name(fields["name"]),
           "not_this": [x for x in props.get("not_this", [])] }
    return old, new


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
class Tally:
    """The active entities of one type, counted by kind and by the source that loaded them; most numerous first."""
    kinds: dict[str, int]           # an entity without a kind counts under ""
    sources: dict[str, int]         # an entity loaded from two sources counts once for each


def by_count(counts: dict[str, int]) -> dict[str, int]:
    """Counts ordered most numerous first, then by name, so every store answers in the same order."""
    return dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))


def all_entities(store: "GraphStore", scope: "Scope", page: int = 1000, **narrow: Any) -> list[EntityRecord]:
    """Every entity list_entities would give for the narrowing, read a page at a time: for an aggregate over a whole
    type, never for a list a person or a model reads, which pages with offset and limit."""
    out: list[EntityRecord] = []
    while True:
        total, batch = store.list_entities(scope, offset=len(out), limit=page, **narrow)
        out.extend(batch)
        if not batch or len(out) >= total:
            return out


@dataclass(frozen=True)
class Link:
    type: str
    direction: str                  # "out": the entity is the from end; "in": it is the to end
    other: EntityRecord             # the entity at the far end
    properties: dict[str, Any]      # the relationship's properties, last_seen_run included


@dataclass(frozen=True)
class RemovedLink:
    """A relationship a person removed: kept with both ends, so what people decided can be listed and undone."""
    type: str
    a: EntityRecord                 # the from end
    b: EntityRecord                 # the to end
    properties: dict[str, Any]


class GraphStore(Protocol):
    def find_by_source_key(self, scope: Scope, source: str, key: str) -> str | None:
        """The core id of the entity loaded from this source record, or None."""
        ...

    def upsert_entity(self, scope: Scope, id: str, type: str, fields: dict[str, Any], source: str, key: str,
                      run_id: str, trust: Sequence[str] = ()) -> str:
        """Create or update the entity: its fields become exactly `fields`, it is active unless a person retired it
        (set_status), it was last seen in `run_id`, and "<source>:<key>" is among its source keys, paired with the name this source gives it (the
        name field, or "" when the fields have none). The fields are merged under merge_fields, so `fields` is
        what this source gives, not necessarily what the entity ends up with. Returns "created" or "updated"."""
        ...

    def find_by_fields(self, scope: Scope, type: str, fields: dict[str, Any], without_source: str = "") -> list[str]:
        """The ids of the active entities of the type whose fields equal every given value (name_key included),
        leaving out those already loaded from `without_source`. Raises ValueError for a field the type lacks."""
        ...

    def link(self, scope: Scope, type: str, from_id: str, to_id: str, properties: dict[str, Any], run_id: str,
             source: str = "") -> None:
        """One relationship of this type between the two entities, with exactly these properties, last seen in
        `run_id`, and `source` among its sources. A second call for the same ends and type updates it rather than
        adding another; a relationship a person removed (remove_link) stays removed through it."""
        ...

    def decided_entities(self, scope: Scope) -> list[EntityRecord]:
        """Every entity a person has set by hand: retired by a person (status_by = "human"), or carrying a field a
        person corrected (a field_sources entry under "human"). Retired ones included. By name."""
        ...

    def removed_links(self, scope: Scope, ids: Sequence[str] = ()) -> list[RemovedLink]:
        """The relationships a person removed, all of them or those touching the ids given, with both ends;
        by type, then the from end's name."""
        ...

    def remove_link(self, scope: Scope, type: str, from_id: str, to_id: str) -> None:
        """A person's word that the relationship is wrong: it stays, marked status = "removed" and status_by =
        "human", so the sources' word is kept and a load that still reports it leaves it removed; every reader
        leaves it out. KeyError when there is no such relationship in the scope."""
        ...

    def duplicates(self, scope: Scope, type: str, fields: list[str]) -> list[list[str]]:
        """Groups of active entities of the type that hold equal, non-empty values for every field ("name" is
        compared as name_key), each group with more than one member, ids sorted within and across groups.
        Raises ValueError for a field the type lacks."""
        ...

    def mark_not_this(self, scope: Scope, a_id: str, b_id: str) -> None:
        """Each entity lists the other in not_this, so no store or core step pairs them again."""
        ...

    def merge(self, scope: Scope, into_id: str, from_id: str, trust: Sequence[str] = ()) -> None:
        """One entity out of two: `from`'s source pairs join `into`'s, its fields fill the gaps in `into` keeping
        their givers, its relationships move to `into` (one that `into` already has keeps `into`'s properties and
        gains the sources), its not_this marks carry over, and `from` is gone. Raises KeyError when either is missing."""
        ...

    def split(self, scope: Scope, id: str, source: str, new_id: str) -> None:
        """The source's record out of the entity into a new one, `new_id`: its pair, the fields it gave (with the
        kind, and its own name), and the relationships it gave; a relationship other sources also gave stays on the
        old entity without this source. The two then list each other in not_this. Raises KeyError when the source
        is not on the entity, or is its only source."""
        ...

    def retire(self, scope: Scope, source: str, run_id: str) -> int:
        """Retire every active entity loaded from the source that the run did not see. Returns how many."""
        ...

    def set_status(self, scope: Scope, id: str, status: str) -> None:
        """A person's word on whether the entity exists: "retired" stands through later loads (upsert_entity keeps
        it, retire leaves it alone) until a person sets "active" again, which also lets the sources decide once
        more. The entity carries status_by = "human" while a person's retirement stands. KeyError when the entity
        is not in the scope."""
        ...

    def get_entity(self, scope: Scope, id: str) -> EntityRecord | None: ...

    def get_entities(self, scope: Scope, ids: Sequence[str]) -> dict[str, EntityRecord]:
        """Many entities in one read, by id, retired ones included; an id that is not in the scope is left out."""
        ...

    def list_entities(self, scope: Scope, type: str = "", kind: str = "", status: str = "active", offset: int = 0,
                      limit: int = 100) -> tuple[int, list[EntityRecord]]:
        """The entities of the type when given, of the kind when given, with the status when given ("" for any):
        how many there are, and `limit` of them from `offset` on, by name then id. Raises ValueError for a type the
        schema lacks."""
        ...

    def tally(self, scope: Scope) -> dict[str, Tally]:
        """The active entities by type, each counted by kind and by source; types with nothing are left out."""
        ...

    def neighbours(self, scope: Scope, id: str) -> list[Link]:
        """Every relationship of the entity, in both directions, with the entity at the far end; by type,
        direction (out first) and the far end's name. A retired entity at the far end is left out, with its
        relationship, and so is a relationship a person removed: what is retired or removed is absent from every
        picture. Empty when the entity does not exist."""
        ...

    def links(self, scope: Scope, ids: list[str], types: Sequence[str] = ()) -> dict[str, list[Link]]:
        """The relationships of many entities in one read: for each id, what neighbours() would give, only of the
        relationship types when given. An id that is not in the scope is left out. A graph view walks a level at a
        time with this, never an entity at a time."""
        ...

    def link_counts(self, scope: Scope, ids: list[str]) -> dict[str, int]:
        """How many relationships each entity has, both directions, to active entities, removed ones left out; an
        id that is not in the scope is left out."""
        ...

    def search(self, scope: Scope, text: str, type: str = "", source: str = "", include_retired: bool = False,
               limit: int = 20, offset: int = 0) -> tuple[int, list[EntityRecord]]:
        """Entities whose name or a source name contains the text, case folded, whose name_key contains the text
        folded by fold_name (so "payments api" meets "payments-api"), or whose source key ends in it as ":<text>";
        of the type when given; loaded by the source when given; active only unless retired are included.
        Returns how many matched and `limit` of them from `offset` on, most recently seen first, then by name."""
        ...

    def count(self, scope: Scope) -> dict[str, int]:
        """Active entities by type."""
        ...

    def clear(self, scope: Scope) -> int:
        """Delete every entity and relationship in the scope, retired ones too. Returns how many entities."""
        ...
