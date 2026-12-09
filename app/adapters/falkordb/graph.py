"""The FalkorDB GraphStore. Labels are the standard schema's entity types and relationship types, nothing else:
a type the schema does not have is refused before any query is built. Every node carries client_id and domain, and
every query is bound to them. Values from sources travel only as query parameters, never in query text."""
from __future__ import annotations

import json
import threading
from typing import Any

from app.core.ports.graph import EntityRecord, Link, Scope, fold_name, merge_fields
from app.core.schema import Schema

SYSTEM = ("id", "client_id", "domain", "status", "last_seen_run", "source_keys", "source_names", "field_sources",
          "name_key")


def _flat(props: dict[str, Any]) -> dict[str, Any]:
    """Properties as FalkorDB holds them: text, numbers, booleans and lists of those; anything else as JSON text."""
    out: dict[str, Any] = {}
    for k, v in props.items():
        if v is None:
            continue
        if isinstance(v, (str, int, float, bool)) or (isinstance(v, list)
                                                       and all(isinstance(x, (str, int, float, bool)) for x in v)):
            out[k] = v
        else:
            out[k] = json.dumps(v)
    return out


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
                      run_id: str) -> str:
        label = self._label(type)
        self._ensure_indexes()
        old = self.get_entity(scope, id)
        keys, names = _sources(old.fields if old else None, source, key, fields.get("name"))
        merged, gave = merge_fields(old.fields if old else None, fields, source)
        props = {**_flat(merged), "id": id, "client_id": scope.client_id, "domain": scope.domain, "status": "active",
                 "last_seen_run": run_id, "source_keys": keys, "source_names": names, "field_sources": gave,
                 "name_key": fold_name(merged.get("name"))}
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

    def find_by_fields(self, scope: Scope, type: str, fields: dict[str, Any], without_source: str = "") -> list[str]:
        label = self._label(type)
        allowed = set(self._schema.entity_types[type].field_names()) | {"name_key"}
        for f in fields:
            if f not in allowed:
                raise ValueError(f"{type} has no field {f}")         # only schema names reach the query text
        names = list(fields)
        where = " AND ".join(f"n.{f} = $v{i}" for i, f in enumerate(names))
        params: dict[str, Any] = {"c": scope.client_id, "d": scope.domain, "s": without_source + ":",
                                  **{f"v{i}": fields[f] for i, f in enumerate(names)}}
        rows = self._query(f"MATCH (n:{label}) WHERE n.client_id = $c AND n.domain = $d AND n.status = 'active'"
                           + (f" AND {where}" if where else "")
                           + (" AND NOT any(k IN n.source_keys WHERE k STARTS WITH $s)" if without_source else "")
                           + " RETURN n.id ORDER BY n.id", params)
        return [r[0] for r in rows]

    def link(self, scope: Scope, type: str, from_id: str, to_id: str, properties: dict[str, Any], run_id: str) -> None:
        rel = self._rel(type)
        rows = self._query(f"MATCH (a {{id: $f, client_id: $c, domain: $d}}), (b {{id: $t, client_id: $c, domain: $d}}) "
                           f"MERGE (a)-[r:{rel}]->(b) SET r = $p RETURN count(r)",
                           {"f": from_id, "t": to_id, "c": scope.client_id, "d": scope.domain,
                            "p": {**_flat(properties), "last_seen_run": run_id}})
        if not rows or not rows[0][0]:
            raise KeyError(f"link {type}: both ends must exist in the scope")

    def retire(self, scope: Scope, source: str, run_id: str) -> int:
        rows = self._query("MATCH (n) WHERE n.client_id = $c AND n.domain = $d AND n.status = 'active' "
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
        return EntityRecord(id=id, type=type, fields={k: v for k, v in props.items()
                                                      if k not in ("id", "client_id", "domain")})

    def neighbours(self, scope: Scope, id: str) -> list[Link]:
        params = {"id": id, "c": scope.client_id, "d": scope.domain}
        out = []
        for direction, pattern in (("out", "(n)-[r]->(m)"), ("in", "(n)<-[r]-(m)")):
            rows = self._query(f"MATCH (n {{id: $id, client_id: $c, domain: $d}}) MATCH {pattern} "
                               "WHERE m.client_id = $c AND m.domain = $d "
                               "RETURN type(r), labels(m)[0], properties(m), properties(r)", params)
            for rel, t, props, rprops in rows:
                other = EntityRecord(id=props["id"], type=t, fields={k: v for k, v in props.items()
                                                                     if k not in ("id", "client_id", "domain")})
                out.append(Link(type=rel, direction=direction, other=other, properties=dict(rprops)))
        return sorted(out, key=lambda l: (l.type, l.direction != "out", str(l.other.fields.get("name", ""))))

    def search(self, scope: Scope, text: str, type: str = "", source: str = "", include_retired: bool = False,
               limit: int = 20) -> tuple[int, list[EntityRecord]]:
        label = f":{self._label(type)}" if type else ""
        q = text.lower()
        where = ("n.client_id = $c AND n.domain = $d AND (toLower(n.name) CONTAINS $q "
                 "OR any(s IN n.source_names WHERE toLower(s) CONTAINS $q) "
                 "OR any(k IN n.source_keys WHERE toLower(k) ENDS WITH $kq))"
                 + ("" if include_retired else " AND n.status = 'active'")
                 + (" AND any(k IN n.source_keys WHERE k STARTS WITH $s)" if source else ""))
        params = {"c": scope.client_id, "d": scope.domain, "q": q, "kq": ":" + q, "s": source + ":", "l": limit}
        total = self._query(f"MATCH (n{label}) WHERE {where} RETURN count(n)", params)
        rows = self._query(f"MATCH (n{label}) WHERE {where} RETURN labels(n)[0], properties(n) "
                           "ORDER BY n.last_seen_run DESC, n.name LIMIT $l", params)
        return (int(total[0][0]) if total else 0,
                [EntityRecord(id=props["id"], type=t, fields={k: v for k, v in props.items()
                                                              if k not in ("id", "client_id", "domain")})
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
