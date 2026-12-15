"""The in-memory GraphStore: the behaviour the conformance suite pins, with nothing persisted."""
from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING, Any

from app.core.ports.graph import (by_count, EntityRecord, fold_name, Link, merge_fields, merge_props, RemovedLink, Scope, split_props, Tally)

if TYPE_CHECKING:
    from app.core.schema import Schema


def _sources(old: dict[str, Any] | None, source: str, key: str, name: Any) -> tuple[list[str], list[str]]:
    """The node's source keys and the names those sources give it, paired by position, with this source's pair
    added or its name brought up to date."""
    keys = list(old.get("source_keys", [])) if old else []
    names = list(old.get("source_names", [])) if old else []
    names += [""] * (len(keys) - len(names))
    k, n = f"{source}:{key}", str(name) if name is not None else ""
    if k in keys:
        names[keys.index(k)] = n
    else:
        keys.append(k)
        names.append(n)
    return keys, names


class InMemoryGraphStore:
    def __init__(self, schema: "Schema | None" = None) -> None:
        """With a schema, a type it does not have is refused, as the real adapters refuse it."""
        self._schema = schema
        self._nodes: dict[tuple[Scope, str], tuple[str, dict[str, Any]]] = {}
        self._links: dict[tuple[Scope, str, str, str], dict[str, Any]] = {}

    def _known(self, kind: str, type: str) -> None:
        if self._schema is None:
            return
        have = self._schema.entity_types if kind == "entity" else self._schema.relationship_types
        if type not in have:
            raise ValueError(f"{type} is not {'an entity' if kind == 'entity' else 'a relationship'} type of the schema")

    def find_by_source_key(self, scope: Scope, source: str, key: str) -> str | None:
        wanted = f"{source}:{key}"
        for (s, id), (_, props) in self._nodes.items():
            if s == scope and wanted in props.get("source_keys", []):
                return id
        return None

    def upsert_entity(self, scope: Scope, id: str, type: str, fields: dict[str, Any], source: str, key: str,
                      run_id: str, trust: Sequence[str] = ()) -> str:
        self._known("entity", type)
        old = self._nodes.get((scope, id))
        keys, names = _sources(old[1] if old else None, source, key, fields.get("name"))
        merged, gave = merge_fields(old[1] if old else None, fields, source, trust)
        held = {"status": old[1]["status"], "status_by": "human"} if old and old[1].get("status_by") == "human" else {}
        self._nodes[(scope, id)] = (type, {**merged, "status": "active", "last_seen_run": run_id, "source_keys": keys,
                                           "source_names": names, "field_sources": gave,
                                           "name_key": fold_name(merged.get("name")),
                                           "not_this": list(old[1].get("not_this", [])) if old else [], **held})
        return "updated" if old else "created"

    def set_status(self, scope: Scope, id: str, status: str) -> None:
        node = self._nodes.get((scope, id))
        if node is None:
            raise KeyError(f"no entity {id} in the scope")
        node[1]["status"] = status
        if status == "retired":
            node[1]["status_by"] = "human"
        else:
            node[1].pop("status_by", None)

    def _fields(self, type: str, fields: list[str]) -> list[str]:
        if self._schema is not None:
            allowed = set(self._schema.entity_types[type].field_names()) | {"name_key"}
            for f in fields:
                if f not in allowed:
                    raise ValueError(f"{type} has no field {f}")
        return ["name_key" if f == "name" else f for f in fields]

    def duplicates(self, scope: Scope, type: str, fields: list[str]) -> list[list[str]]:
        self._known("entity", type)
        keys = self._fields(type, fields)
        groups: dict[tuple, list[str]] = {}
        for (s, id), (t, props) in self._nodes.items():
            if s == scope and t == type and props.get("status") == "active":
                values = tuple(props.get(k) for k in keys)
                if all(v not in (None, "") for v in values):
                    groups.setdefault(values, []).append(id)
        return sorted(sorted(ids) for ids in groups.values() if len(ids) > 1)

    def mark_not_this(self, scope: Scope, a_id: str, b_id: str) -> None:
        for me, other in ((a_id, b_id), (b_id, a_id)):
            props = self._nodes[(scope, me)][1]
            if other not in props.get("not_this", []):
                props["not_this"] = props.get("not_this", []) + [other]

    def merge(self, scope: Scope, into_id: str, from_id: str, trust: Sequence[str] = ()) -> None:
        type, into = self._nodes[(scope, into_id)]
        gone = self._nodes[(scope, from_id)][1]
        self._nodes[(scope, into_id)] = (type, merge_props(into, gone, into_id, from_id, trust))
        for (s, t, f, to), props in list(self._links.items()):
            if s != scope or from_id not in (f, to):
                continue
            del self._links[(s, t, f, to)]
            nf, nt = (into_id if f == from_id else f), (into_id if to == from_id else to)
            if nf == nt:
                continue
            have = self._links.get((s, t, nf, nt))
            if have is None:
                self._links[(s, t, nf, nt)] = props
            else:
                have["sources"] = list(dict.fromkeys(have.get("sources", []) + props.get("sources", [])))
        del self._nodes[(scope, from_id)]

    def split(self, scope: Scope, id: str, source: str, new_id: str) -> None:
        type, props = self._nodes[(scope, id)]
        old, new = split_props(props, source, new_id)
        old["not_this"] = old["not_this"]
        new["not_this"] = new["not_this"] + [id]
        self._nodes[(scope, id)], self._nodes[(scope, new_id)] = (type, old), (type, new)
        for (s, t, f, to), lp in list(self._links.items()):
            if s != scope or id not in (f, to) or source not in lp.get("sources", []):
                continue
            nf, nt = (new_id if f == id else f), (new_id if to == id else to)
            if len(lp.get("sources", [])) == 1:
                del self._links[(s, t, f, to)]
                self._links[(s, t, nf, nt)] = lp
            else:
                lp["sources"] = [x for x in lp["sources"] if x != source]
                self._links[(s, t, nf, nt)] = {**lp, "sources": [source]}

    def find_by_fields(self, scope: Scope, type: str, fields: dict[str, Any], without_source: str = "") -> list[str]:
        self._known("entity", type)
        self._fields(type, list(fields))
        out = []
        for (s, id), (t, props) in self._nodes.items():
            if (s == scope and t == type and props.get("status") == "active"
                    and all(props.get(f) == v for f, v in fields.items())
                    and not (without_source and any(k.startswith(without_source + ":") for k in props.get("source_keys", [])))):
                out.append(id)
        return sorted(out)

    def link(self, scope: Scope, type: str, from_id: str, to_id: str, properties: dict[str, Any], run_id: str,
             source: str = "") -> None:
        self._known("relationship", type)
        if (scope, from_id) not in self._nodes or (scope, to_id) not in self._nodes:
            raise KeyError(f"link {type}: both ends must exist in the scope")
        old = self._links.get((scope, type, from_id, to_id), {})
        sources = list(dict.fromkeys(old.get("sources", []) + ([source] if source else [])))
        held = {"status": "removed", "status_by": "human"} if old.get("status_by") == "human" else {}
        self._links[(scope, type, from_id, to_id)] = {**properties, "last_seen_run": run_id, "sources": sources, **held}

    def decided_entities(self, scope: Scope) -> list[EntityRecord]:
        out = [EntityRecord(id=id, type=t, fields=dict(props)) for (s, id), (t, props) in self._nodes.items()
               if s == scope and (props.get("status_by") == "human"
                                  or any(str(f).endswith(":human") for f in props.get("field_sources", [])))]
        return sorted(out, key=lambda e: str(e.fields.get("name", "")))

    def removed_links(self, scope: Scope, ids: Sequence[str] = ()) -> list[RemovedLink]:
        out = []
        for (s, t, f, to), props in self._links.items():
            if s == scope and props.get("status") == "removed" and (not ids or f in ids or to in ids):
                a, b = self.get_entity(scope, f), self.get_entity(scope, to)
                if a is not None and b is not None:
                    out.append(RemovedLink(type=t, a=a, b=b, properties=dict(props)))
        return sorted(out, key=lambda l: (l.type, str(l.a.fields.get("name", ""))))

    def remove_link(self, scope: Scope, type: str, from_id: str, to_id: str) -> None:
        props = self._links.get((scope, type, from_id, to_id))
        if props is None:
            raise KeyError(f"no {type} relationship from {from_id} to {to_id} in the scope")
        props.update(status="removed", status_by="human")

    def retire(self, scope: Scope, source: str, run_id: str) -> int:
        n = 0
        for (s, _), (_, props) in self._nodes.items():
            if (s == scope and props.get("status") == "active" and props.get("status_by") != "human"
                    and props.get("last_seen_run") != run_id
                    and any(k.startswith(source + ":") for k in props.get("source_keys", []))):
                props["status"] = "retired"
                n += 1
        return n

    def get_entity(self, scope: Scope, id: str) -> EntityRecord | None:
        node = self._nodes.get((scope, id))
        return EntityRecord(id=id, type=node[0], fields=dict(node[1])) if node else None

    def neighbours(self, scope: Scope, id: str) -> list[Link]:
        out = []
        for (s, t, f, to), props in self._links.items():
            if s != scope or id not in (f, to) or props.get("status") == "removed":
                continue
            direction, other_id = ("out", to) if f == id else ("in", f)
            other = self._active(scope, other_id)
            if other is not None:
                out.append(Link(type=t, direction=direction, other=other, properties=dict(props)))
        return sorted(out, key=lambda l: (l.type, l.direction != "out", str(l.other.fields.get("name", ""))))

    def links(self, scope: Scope, ids: list[str], types: Sequence[str] = ()) -> dict[str, list[Link]]:
        out: dict[str, list[Link]] = {id: [] for id in ids if (scope, id) in self._nodes}
        for (s, t, f, to), props in self._links.items():
            if s != scope or (types and t not in types) or props.get("status") == "removed":
                continue
            for id, direction, other_id in ((f, "out", to), (to, "in", f)):
                other = self._active(scope, other_id) if id in out else None
                if other is not None:
                    out[id].append(Link(type=t, direction=direction, other=other, properties=dict(props)))
        for id in out:
            out[id].sort(key=lambda l: (l.type, l.direction != "out", str(l.other.fields.get("name", ""))))
        return out

    def link_counts(self, scope: Scope, ids: list[str]) -> dict[str, int]:
        out = {id: 0 for id in ids if (scope, id) in self._nodes}
        for (s, _, f, to), props in self._links.items():
            if s == scope and props.get("status") != "removed":
                for end, far in ((f, to), (to, f)):
                    if end in out and self._active(scope, far) is not None:
                        out[end] += 1
        return out

    def _active(self, scope: Scope, id: str) -> EntityRecord | None:
        e = self.get_entity(scope, id)
        return e if e is not None and e.fields.get("status") == "active" else None

    def get_entities(self, scope: Scope, ids: Sequence[str]) -> dict[str, EntityRecord]:
        out = {}
        for id in ids:
            hit = self._nodes.get((scope, str(id)))
            if hit is not None:
                out[str(id)] = EntityRecord(id=str(id), type=hit[0], fields=dict(hit[1]))
        return out

    def list_entities(self, scope: Scope, type: str = "", kind: str = "", status: str = "active", offset: int = 0,
                      limit: int = 100) -> tuple[int, list[EntityRecord]]:
        if type:
            self._known("entity", type)
        hits = [EntityRecord(id=id, type=t, fields=dict(props)) for (s, id), (t, props) in self._nodes.items()
                if s == scope and (not type or t == type) and (not kind or str(props.get("kind", "")) == kind)
                and (not status or props.get("status") == status)]
        hits.sort(key=lambda e: (str(e.fields.get("name", "")), e.id))
        return len(hits), hits[offset:offset + limit]

    def tally(self, scope: Scope) -> dict[str, Tally]:
        kinds: dict[str, dict[str, int]] = {}
        sources: dict[str, dict[str, int]] = {}
        for (s, _), (t, props) in self._nodes.items():
            if s != scope or props.get("status") != "active":
                continue
            k = str(props.get("kind", ""))
            kinds.setdefault(t, {})[k] = kinds.setdefault(t, {}).get(k, 0) + 1
            for src in {key.split(":")[0] for key in props.get("source_keys", [])}:
                sources.setdefault(t, {})[src] = sources.setdefault(t, {}).get(src, 0) + 1
        return {t: Tally(kinds=by_count(kinds[t]), sources=by_count(sources.get(t, {}))) for t in sorted(kinds)}

    def search(self, scope: Scope, text: str, type: str = "", source: str = "", include_retired: bool = False,
               limit: int = 20, offset: int = 0) -> tuple[int, list[EntityRecord]]:
        if type:
            self._known("entity", type)
        q, fq = text.lower(), fold_name(text)
        hits = []
        for (s, id), (t, props) in self._nodes.items():
            if s != scope or (type and t != type) or (not include_retired and props.get("status") != "active"):
                continue
            keys = props.get("source_keys", [])
            if source and not any(k.startswith(source + ":") for k in keys):
                continue
            if (q in str(props.get("name", "")).lower() or any(q in n.lower() for n in props.get("source_names", []))
                    or (fq and fq in str(props.get("name_key", ""))) or any(k.lower().endswith(":" + q) for k in keys)):
                hits.append(EntityRecord(id=id, type=t, fields=dict(props)))
        hits.sort(key=lambda e: str(e.fields.get("name", "")))
        hits.sort(key=lambda e: e.fields.get("last_seen_run", ""), reverse=True)
        return len(hits), hits[offset:offset + limit]

    def count(self, scope: Scope) -> dict[str, int]:
        out: dict[str, int] = {}
        for (s, _), (type, props) in self._nodes.items():
            if s == scope and props.get("status") == "active":
                out[type] = out.get(type, 0) + 1
        return dict(sorted(out.items()))

    def clear(self, scope: Scope) -> int:
        gone = [k for k in self._nodes if k[0] == scope]
        for k in gone:
            del self._nodes[k]
        for k in [k for k in self._links if k[0] == scope]:
            del self._links[k]
        return len(gone)

    # for tests
    def all_links(self, scope: Scope) -> list[tuple[str, str, str, dict[str, Any]]]:      # for tests only
        return [(t, f, to, dict(p)) for (s, t, f, to), p in self._links.items() if s == scope]
