"""The FalkorDB GraphStore. Labels are the standard schema's entity types and relationship types, nothing else:
a type the schema does not have is refused before any query is built. Every node carries client_id and domain, and
every query is bound to them. Values from sources travel only as query parameters, never in query text."""
from __future__ import annotations

import json
import threading
from collections.abc import Sequence
from typing import Any

from app.core.ports.graph import (by_count, EntityRecord, fold_name, Link, merge_fields, merge_props, RemovedLink, Scope, split_props, Tally)
from app.core.schema import Schema

SYSTEM = ("id", "client_id", "domain", "status", "status_by", "last_seen_run", "source_keys", "source_names",
          "field_sources", "name_key", "not_this")


JSON_MARK = "json_fields"       # names the properties held as JSON text, so a read gives back what was written


def _flat(props: dict[str, Any]) -> dict[str, Any]:
    """Properties as FalkorDB holds them: text, numbers, booleans and lists of those; anything else as JSON text,
    named in json_fields so _fields() decodes it on the way back."""
    out: dict[str, Any] = {}
    encoded: list[str] = []
    for k, v in props.items():
        if v is None or k == JSON_MARK:
            continue
        if isinstance(v, (str, int, float, bool)) or (isinstance(v, list)
                                                       and all(isinstance(x, (str, int, float, bool)) for x in v)):
            out[k] = v
        else:
            out[k] = json.dumps(v)
            encoded.append(k)
    if encoded:
        out[JSON_MARK] = encoded
    return out


def _fields(props: dict[str, Any], drop: tuple[str, ...] = ("id", "client_id", "domain")) -> dict[str, Any]:
    """Properties as the core gave them: JSON text back to its value, the ids and the marker left out."""
    encoded = set(props.get(JSON_MARK) or [])
    return {k: (json.loads(v) if k in encoded and isinstance(v, str) else v)
            for k, v in props.items() if k not in drop and k != JSON_MARK}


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


class FalkorGraphStore:
    def __init__(self, *, host: str, port: int, graph: str, schema: Schema) -> None:
        from falkordb import FalkorDB
        self._schema = schema
        self._db = FalkorDB(host=host, port=port)
        self._g = self._db.select_graph(graph)
        self._lock = threading.Lock()
        self._indexed = False

    # labels come from the schema, so query text never carries a value from outside the code
    def _label(self, type: str) -> str:
        if type not in self._schema.entity_types:
            raise ValueError(f"{type} is not an entity type of the schema")
        return type

    def _rel(self, type: str) -> str:
        if type not in self._schema.relationship_types:
            raise ValueError(f"{type} is not a relationship type of the schema")
        return type

    def _query(self, text: str, params: dict[str, Any] | None = None):
        with self._lock:
            try:
                return self._g.query(text, params or {}).result_set
            except Exception as e:                       # a graph that has never been written does not exist yet
                if "empty" in str(e).lower() or "not exist" in str(e).lower():
                    return []
                raise

    def _ensure_indexes(self) -> None:
        if self._indexed:
            return
        for t in self._schema.entity_types:
            try:
                with self._lock:
                    self._g.query(f"CREATE INDEX FOR (n:{t}) ON (n.id)")
            except Exception as e:
                if "already indexed" not in str(e).lower():
                    raise
        self._indexed = True

    def find_by_source_key(self, scope: Scope, source: str, key: str) -> str | None:
        rows = self._query("MATCH (n) WHERE n.client_id = $c AND n.domain = $d AND $k IN n.source_keys "
                           "RETURN n.id LIMIT 1", {"c": scope.client_id, "d": scope.domain, "k": f"{source}:{key}"})
        return rows[0][0] if rows else None

    def upsert_entity(self, scope: Scope, id: str, type: str, fields: dict[str, Any], source: str, key: str,
                      run_id: str, trust: Sequence[str] = ()) -> str:
        label = self._label(type)
        self._ensure_indexes()
        old = self.get_entity(scope, id)
        keys, names = _sources(old.fields if old else None, source, key, fields.get("name"))
        merged, gave = merge_fields(old.fields if old else None, fields, source, trust)
        props = {**_flat(merged), "id": id, "client_id": scope.client_id, "domain": scope.domain, "status": "active",
                 "last_seen_run": run_id, "source_keys": keys, "source_names": names, "field_sources": gave,
                 "name_key": fold_name(merged.get("name")), "not_this": list(old.fields.get("not_this", [])) if old else []}
        if old is not None and old.fields.get("status_by") == "human":
            props.update(status=old.fields["status"], status_by="human")
        if old is None:
            self._query(f"CREATE (n:{label}) SET n = $p", {"p": props})
            return "created"
        if old.type != type:
            self._query(f"MATCH (n:{self._label(old.type)} {{id: $id, client_id: $c, domain: $d}}) "
                        f"REMOVE n:{self._label(old.type)} SET n:{label}",
                        {"id": id, "c": scope.client_id, "d": scope.domain})
        self._query(f"MATCH (n:{label} {{id: $id, client_id: $c, domain: $d}}) SET n = $p",
                    {"id": id, "c": scope.client_id, "d": scope.domain, "p": props})
        return "updated"

    def _fields(self, type: str, fields: list[str]) -> list[str]:
        """Field names checked against the schema, since they go into query text; "name" becomes name_key."""
        allowed = set(self._schema.entity_types[type].field_names()) | {"name_key"}
        for f in fields:
            if f not in allowed:
                raise ValueError(f"{type} has no field {f}")
        return ["name_key" if f == "name" else f for f in fields]

    def duplicates(self, scope: Scope, type: str, fields: list[str]) -> list[list[str]]:
        label, keys = self._label(type), self._fields(type, fields)
        where = " AND ".join(f"n.{k} IS NOT NULL AND n.{k} <> ''" for k in keys)
        by = ", ".join(f"n.{k} AS v{i}" for i, k in enumerate(keys))
        rows = self._query(f"MATCH (n:{label}) WHERE n.client_id = $c AND n.domain = $d AND n.status = 'active' "
                           f"AND {where} WITH {by}, collect(n.id) AS ids WHERE size(ids) > 1 RETURN ids",
                           {"c": scope.client_id, "d": scope.domain})
        return sorted(sorted(ids) for (ids,) in rows)

    def _props(self, scope: Scope, id: str) -> tuple[str, dict[str, Any]]:
        e = self.get_entity(scope, id)
        if e is None:
            raise KeyError(f"no entity {id} in the scope")
        return e.type, e.fields

    def _set(self, scope: Scope, label: str, id: str, props: dict[str, Any]) -> None:
        self._query(f"MATCH (n:{label} {{id: $id, client_id: $c, domain: $d}}) SET n = $p",
                    {"id": id, "c": scope.client_id, "d": scope.domain,
                     "p": {**_flat(props), "id": id, "client_id": scope.client_id, "domain": scope.domain}})

    def mark_not_this(self, scope: Scope, a_id: str, b_id: str) -> None:
        for me, other in ((a_id, b_id), (b_id, a_id)):
            type, props = self._props(scope, me)
            props["not_this"] = list(dict.fromkeys(props.get("not_this", []) + [other]))
            self._set(scope, self._label(type), me, props)

    def _unlink(self, scope: Scope, type: str, from_id: str, to_id: str) -> None:
        self._query(f"MATCH (a {{id: $f, client_id: $c, domain: $d}})-[r:{self._rel(type)}]->(b {{id: $t, client_id: $c, domain: $d}}) "
                    "DELETE r", {"f": from_id, "t": to_id, "c": scope.client_id, "d": scope.domain})

    def _relink(self, scope: Scope, l: Link, me: str, to_id: str, props: dict[str, Any]) -> None:
        a, b = (to_id, l.other.id) if l.direction == "out" else (l.other.id, to_id)
        self._query(f"MATCH (a {{id: $f, client_id: $c, domain: $d}}), (b {{id: $t, client_id: $c, domain: $d}}) "
                    f"MERGE (a)-[r:{self._rel(l.type)}]->(b) SET r = $p",
                    {"f": a, "t": b, "c": scope.client_id, "d": scope.domain, "p": _flat(props)})

    def merge(self, scope: Scope, into_id: str, from_id: str, trust: Sequence[str] = ()) -> None:
        type, into = self._props(scope, into_id)
        _, gone = self._props(scope, from_id)
        self._set(scope, self._label(type), into_id, merge_props(into, gone, into_id, from_id, trust))
        have = {(l.type, l.direction, l.other.id): l.properties for l in self.neighbours(scope, into_id)}
        for l in self.neighbours(scope, from_id):
            if l.other.id == into_id:
                continue
            kept = have.get((l.type, l.direction, l.other.id))
            props = l.properties if kept is None else {**kept, "sources": list(dict.fromkeys(
                kept.get("sources", []) + l.properties.get("sources", [])))}
            self._relink(scope, l, from_id, into_id, props)
        self._query("MATCH (n {id: $id, client_id: $c, domain: $d}) DETACH DELETE n",
                    {"id": from_id, "c": scope.client_id, "d": scope.domain})

    def split(self, scope: Scope, id: str, source: str, new_id: str) -> None:
        type, props = self._props(scope, id)
        old, new = split_props(props, source, new_id)
        new["not_this"] = new["not_this"] + [id]
        label = self._label(type)
        self._set(scope, label, id, old)
        self._query(f"CREATE (n:{label}) SET n = $p", {"p": {**_flat(new), "id": new_id, "client_id": scope.client_id,
                                                              "domain": scope.domain}})
        for l in self.neighbours(scope, id):
            sources = list(l.properties.get("sources", []))
            if source not in sources:
                continue
            a, b = (id, l.other.id) if l.direction == "out" else (l.other.id, id)
            if len(sources) == 1:
                self._unlink(scope, l.type, a, b)
                self._relink(scope, l, id, new_id, l.properties)
            else:
                self._relink(scope, l, id, id, {**l.properties, "sources": [x for x in sources if x != source]})
                self._relink(scope, l, id, new_id, {**l.properties, "sources": [source]})

    def find_by_fields(self, scope: Scope, type: str, fields: dict[str, Any], without_source: str = "") -> list[str]:
        label = self._label(type)
        self._fields(type, list(fields))
        names = list(fields)
        where = " AND ".join(f"n.{f} = $v{i}" for i, f in enumerate(names))
        params: dict[str, Any] = {"c": scope.client_id, "d": scope.domain, "s": without_source + ":",
                                  **{f"v{i}": fields[f] for i, f in enumerate(names)}}
        rows = self._query(f"MATCH (n:{label}) WHERE n.client_id = $c AND n.domain = $d AND n.status = 'active'"
                           + (f" AND {where}" if where else "")
                           + (" AND NOT any(k IN n.source_keys WHERE k STARTS WITH $s)" if without_source else "")
                           + " RETURN n.id ORDER BY n.id", params)
        return [r[0] for r in rows]

    def link(self, scope: Scope, type: str, from_id: str, to_id: str, properties: dict[str, Any], run_id: str,
             source: str = "") -> None:
        rel = self._rel(type)
        where = {"f": from_id, "t": to_id, "c": scope.client_id, "d": scope.domain}
        had = self._query(f"MATCH (a {{id: $f, client_id: $c, domain: $d}})-[r:{rel}]->(b {{id: $t, client_id: $c, domain: $d}}) "
                          "RETURN r.sources, r.status_by", where)
        sources = list(dict.fromkeys(list(had[0][0] or []) + ([source] if source else []))) if had else ([source] if source else [])
        held = {"status": "removed", "status_by": "human"} if had and had[0][1] == "human" else {}
        rows = self._query(f"MATCH (a {{id: $f, client_id: $c, domain: $d}}), (b {{id: $t, client_id: $c, domain: $d}}) "
                           f"MERGE (a)-[r:{rel}]->(b) SET r = $p RETURN count(r)",
                           {**where, "p": {**_flat(properties), "last_seen_run": run_id, "sources": sources, **held}})
        if not rows or not rows[0][0]:
            raise KeyError(f"link {type}: both ends must exist in the scope")

    def decided_entities(self, scope: Scope) -> list[EntityRecord]:
        rows = self._query("MATCH (n) WHERE n.client_id = $c AND n.domain = $d AND (n.status_by = 'human' "
                           "OR any(f IN n.field_sources WHERE f ENDS WITH ':human')) "
                           "RETURN labels(n)[0], properties(n) ORDER BY n.name",
                           {"c": scope.client_id, "d": scope.domain})
        return [EntityRecord(id=props["id"], type=t, fields=_fields(props)) for t, props in rows]

    def removed_links(self, scope: Scope, ids: Sequence[str] = ()) -> list[RemovedLink]:
        touching = "AND (a.id IN $ids OR b.id IN $ids) " if ids else ""
        rows = self._query("MATCH (a)-[r]->(b) WHERE a.client_id = $c AND a.domain = $d AND b.client_id = $c "
                           f"AND b.domain = $d AND r.status = 'removed' {touching}"
                           "RETURN type(r), labels(a)[0], properties(a), labels(b)[0], properties(b), properties(r) "
                           "ORDER BY type(r), a.name", {"c": scope.client_id, "d": scope.domain, "ids": list(ids)})
        return [RemovedLink(type=rel, a=EntityRecord(id=pa["id"], type=ta, fields=_fields(pa)),
                            b=EntityRecord(id=pb["id"], type=tb, fields=_fields(pb)), properties=_fields(pr, drop=()))
                for rel, ta, pa, tb, pb, pr in rows]

    def remove_link(self, scope: Scope, type: str, from_id: str, to_id: str) -> None:
        rel = self._rel(type)
        rows = self._query(f"MATCH (a {{id: $f, client_id: $c, domain: $d}})-[r:{rel}]->(b {{id: $t, client_id: $c, domain: $d}}) "
                           "SET r.status = 'removed', r.status_by = 'human' RETURN count(r)",
                           {"f": from_id, "t": to_id, "c": scope.client_id, "d": scope.domain})
        if not rows or not rows[0][0]:
            raise KeyError(f"no {type} relationship from {from_id} to {to_id} in the scope")

    def set_status(self, scope: Scope, id: str, status: str) -> None:
        where = {"id": id, "c": scope.client_id, "d": scope.domain, "s": status}
        mark = "SET n.status = $s, n.status_by = " + ("'human'" if status == "retired" else "NULL")
        rows = self._query(f"MATCH (n {{id: $id, client_id: $c, domain: $d}}) {mark} RETURN count(n)", where)
        if not rows or not rows[0][0]:
            raise KeyError(f"no entity {id} in the scope")

    def retire(self, scope: Scope, source: str, run_id: str) -> int:
        rows = self._query("MATCH (n) WHERE n.client_id = $c AND n.domain = $d AND n.status = 'active' "
                           "AND n.status_by IS NULL "
                           "AND n.last_seen_run <> $r AND any(k IN n.source_keys WHERE k STARTS WITH $s) "
                           "SET n.status = 'retired' RETURN count(n)",
                           {"c": scope.client_id, "d": scope.domain, "r": run_id, "s": source + ":"})
        return int(rows[0][0]) if rows else 0

    def get_entity(self, scope: Scope, id: str) -> EntityRecord | None:
        rows = self._query("MATCH (n {id: $id, client_id: $c, domain: $d}) RETURN labels(n)[0], properties(n)",
                           {"id": id, "c": scope.client_id, "d": scope.domain})
        if not rows:
            return None
        type, props = rows[0]
        return EntityRecord(id=id, type=type, fields=_fields(props))

    def neighbours(self, scope: Scope, id: str) -> list[Link]:
        params = {"id": id, "c": scope.client_id, "d": scope.domain}
        out = []
        for direction, pattern in (("out", "(n)-[r]->(m)"), ("in", "(n)<-[r]-(m)")):
            rows = self._query(f"MATCH (n {{id: $id, client_id: $c, domain: $d}}) MATCH {pattern} "
                               "WHERE m.client_id = $c AND m.domain = $d AND m.status = 'active' AND r.status IS NULL "
                               "RETURN type(r), labels(m)[0], properties(m), properties(r)", params)
            for rel, t, props, rprops in rows:
                other = EntityRecord(id=props["id"], type=t, fields=_fields(props))
                out.append(Link(type=rel, direction=direction, other=other, properties=_fields(rprops, drop=())))
        return sorted(out, key=lambda l: (l.type, l.direction != "out", str(l.other.fields.get("name", ""))))

    def links(self, scope: Scope, ids: list[str], types: Sequence[str] = ()) -> dict[str, list[Link]]:
        params = {"ids": list(ids), "c": scope.client_id, "d": scope.domain, "types": list(types)}
        known = self._query("MATCH (n) WHERE n.client_id = $c AND n.domain = $d AND n.id IN $ids RETURN n.id", params)
        out: dict[str, list[Link]] = {row[0]: [] for row in known}
        typed = "AND type(r) IN $types " if types else ""
        for direction, pattern in (("out", "(n)-[r]->(m)"), ("in", "(n)<-[r]-(m)")):
            rows = self._query(f"MATCH (n) WHERE n.client_id = $c AND n.domain = $d AND n.id IN $ids "
                               f"MATCH {pattern} WHERE m.client_id = $c AND m.domain = $d AND m.status = 'active' AND r.status IS NULL {typed}"
                               "RETURN n.id, type(r), labels(m)[0], properties(m), properties(r)", params)
            for id, rel, t, props, rprops in rows:
                other = EntityRecord(id=props["id"], type=t, fields=_fields(props))
                out[id].append(Link(type=rel, direction=direction, other=other, properties=_fields(rprops, drop=())))
        for id in out:
            out[id].sort(key=lambda l: (l.type, l.direction != "out", str(l.other.fields.get("name", ""))))
        return out

    def link_counts(self, scope: Scope, ids: list[str]) -> dict[str, int]:
        rows = self._query("MATCH (n) WHERE n.client_id = $c AND n.domain = $d AND n.id IN $ids "
                           "OPTIONAL MATCH (n)-[r]-(m) WHERE m.status = 'active' AND r.status IS NULL RETURN n.id, count(r)",
                           {"c": scope.client_id, "d": scope.domain, "ids": list(ids)})
        return {id: int(n) for id, n in rows}

    def get_entities(self, scope: Scope, ids: Sequence[str]) -> dict[str, EntityRecord]:
        if not ids:
            return {}
        rows = self._query("MATCH (n) WHERE n.client_id = $c AND n.domain = $d AND n.id IN $ids "
                           "RETURN n.id, labels(n)[0], properties(n)",
                           {"c": scope.client_id, "d": scope.domain, "ids": [str(i) for i in ids]})
        return {id: EntityRecord(id=id, type=t, fields=_fields(props)) for id, t, props in rows}

    def list_entities(self, scope: Scope, type: str = "", kind: str = "", status: str = "active", offset: int = 0,
                      limit: int = 100) -> tuple[int, list[EntityRecord]]:
        label = f":{self._label(type)}" if type else ""
        where = ("n.client_id = $c AND n.domain = $d" + (" AND n.kind = $k" if kind else "")
                 + (" AND n.status = $st" if status else ""))
        params = {"c": scope.client_id, "d": scope.domain, "k": kind, "st": status, "o": offset, "l": limit}
        total = self._query(f"MATCH (n{label}) WHERE {where} RETURN count(n)", params)
        rows = self._query(f"MATCH (n{label}) WHERE {where} RETURN labels(n)[0], properties(n) "
                           "ORDER BY n.name, n.id SKIP $o LIMIT $l", params)
        return (int(total[0][0]) if total else 0,
                [EntityRecord(id=props["id"], type=t, fields=_fields(props)) for t, props in rows])

    def tally(self, scope: Scope) -> dict[str, Tally]:
        where = {"c": scope.client_id, "d": scope.domain}
        kinds: dict[str, dict[str, int]] = {}
        sources: dict[str, dict[str, int]] = {}
        for t, k, n in self._query("MATCH (n) WHERE n.client_id = $c AND n.domain = $d AND n.status = 'active' "
                                   "RETURN labels(n)[0], coalesce(n.kind, ''), count(n)", where):
            kinds.setdefault(t, {})[str(k)] = int(n)
        for t, s, n in self._query("MATCH (n) WHERE n.client_id = $c AND n.domain = $d AND n.status = 'active' "
                                   "UNWIND n.source_keys AS key WITH labels(n)[0] AS t, n, split(key, ':')[0] AS s "
                                   "RETURN t, s, count(DISTINCT n)", where):
            sources.setdefault(t, {})[str(s)] = int(n)
        return {t: Tally(kinds=by_count(kinds[t]), sources=by_count(sources.get(t, {}))) for t in sorted(kinds)}

    def search(self, scope: Scope, text: str, type: str = "", source: str = "", include_retired: bool = False,
               limit: int = 20, offset: int = 0) -> tuple[int, list[EntityRecord]]:
        label = f":{self._label(type)}" if type else ""
        q, fq = text.lower(), fold_name(text)
        where = ("n.client_id = $c AND n.domain = $d AND (toLower(n.name) CONTAINS $q "
                 "OR any(s IN n.source_names WHERE toLower(s) CONTAINS $q) "
                 + ("OR n.name_key CONTAINS $fq " if fq else "")
                 + "OR any(k IN n.source_keys WHERE toLower(k) ENDS WITH $kq))"
                 + ("" if include_retired else " AND n.status = 'active'")
                 + (" AND any(k IN n.source_keys WHERE k STARTS WITH $s)" if source else ""))
        params = {"c": scope.client_id, "d": scope.domain, "q": q, "fq": fq, "kq": ":" + q, "s": source + ":",
                  "l": limit, "o": offset}
        total = self._query(f"MATCH (n{label}) WHERE {where} RETURN count(n)", params)
        rows = self._query(f"MATCH (n{label}) WHERE {where} RETURN labels(n)[0], properties(n) "
                           "ORDER BY n.last_seen_run DESC, n.name SKIP $o LIMIT $l", params)
        return (int(total[0][0]) if total else 0,
                [EntityRecord(id=props["id"], type=t, fields=_fields(props))
                 for t, props in rows])

    def count(self, scope: Scope) -> dict[str, int]:
        rows = self._query("MATCH (n) WHERE n.client_id = $c AND n.domain = $d AND n.status = 'active' "
                           "RETURN labels(n)[0], count(n)", {"c": scope.client_id, "d": scope.domain})
        return dict(sorted((t, int(n)) for t, n in rows))

    def clear(self, scope: Scope) -> int:
        where = {"c": scope.client_id, "d": scope.domain}
        rows = self._query("MATCH (n) WHERE n.client_id = $c AND n.domain = $d RETURN count(n)", where)
        self._query("MATCH (n) WHERE n.client_id = $c AND n.domain = $d DETACH DELETE n", where)
        return int(rows[0][0]) if rows else 0

    # for tests: throw the whole graph away
    def delete_graph(self) -> None:
        with self._lock:
            try:
                self._g.delete()
            except Exception as e:
                if "empty" not in str(e).lower() and "not exist" not in str(e).lower():
                    raise
