"""Running a mapping over source rows: rows in, entities and relationships out, rejects with reasons. Deterministic
code, the same for a dry run during onboarding and for a real load later.

A row that a `where` filters out, a blank key, a blank value in a route or type column, or a blank relationship end
is skipped silently: there was nothing to map (an owner column left empty is not an owner). A row is rejected, with
a reason, when it has a routed value with no target listed, a value that cannot be cast, a required field left
empty, or a relationship whose ends the schema does not connect. An entity is produced once per (type, key); a later row with the same key is folded into
the first by filling fields it left empty.
"""
from __future__ import annotations

import re

from typing import Any

from pydantic import BaseModel

from ..ingest.profile import ISO_DATE, MAX_DEPTH, flatten, read_rows
from ..schema import Schema
from . import is_join, join_columns, PARENT, EntityMap, Mapping, RelationshipMap, split_target, SKIP


class Entity(BaseModel):
    target: str                 # Type/kind
    key: str                    # the source record key
    fields: dict[str, Any]


class Relationship(BaseModel):
    type: str
    from_key: str
    to_key: str
    properties: dict[str, str] = {}
    from_target: str | None = None      # the entity at each end when the key matched one produced here
    to_target: str | None = None


class Reject(BaseModel):
    table: str
    key: str                    # the row's key value when it had one
    reason: str
    cause: str = ""             # what the reason points at: mapping, source, or either (the values decide)
    values: dict[str, str] = {} # the row's values of the columns the reason names, so the row can be researched


class Result(BaseModel):
    rows_in: dict[str, int]
    entities: list[Entity]
    relationships: list[Relationship]
    rejects: list[Reject]
    unmapped: dict[str, list[str]]      # columns no entry of the mapping reads, by table
    left_out: dict[str, dict[str, int]] = {}    # rows of an entity table dropped with nothing to map, by table and
                                                # by rule: where (the filter), skip (a route value), blank (no key or
                                                # no route value)


def tables_from_files(files: list[tuple[str, bytes]], depth: int = MAX_DEPTH) -> dict[str, list[dict[str, Any]]]:
    """Each file as a table of flattened rows, plus one nested table per column holding lists of records, whose
    rows carry the enclosing row's scalar columns as parent.<column>. Names match the profile's."""
    tables: dict[str, list[dict[str, Any]]] = {}

    def add(name: str, rows: list[dict[str, Any]], depth: int) -> None:
        flat = [flatten(r) for r in rows]
        tables.setdefault(name, []).extend(flat)
        if depth == 0:
            return
        nested: dict[str, list[dict[str, Any]]] = {}
        for r in flat:
            scalars = {f"{PARENT}{k}": v for k, v in r.items() if not isinstance(v, (list, dict))}
            for k, v in r.items():
                if isinstance(v, list) and v and all(isinstance(x, dict) for x in v):
                    nested.setdefault(k, []).extend({**item, **scalars} for item in v)
        for k, items in nested.items():
            add(f"{name}.{k}", items, depth - 1)

    for name, body in files:
        add(name.rsplit(".", 1)[0], read_rows(name, body), depth)
    return tables


def _text(v: Any) -> str:
    return "" if v is None else str(v)


def _join(fmt: str, row: dict[str, Any]) -> str:
    """The format with each {column} replaced by the row's value, {column|lower} lower-cased; blank when every
    column is blank."""
    values = {c: _text(row.get(c)).strip() for c in join_columns(fmt)}
    if not any(values.values()):
        return ""

    def part(m: re.Match) -> str:
        v = values.get(m.group(1), "")
        return v.lower() if m.group(2) == "lower" else v
    return re.sub(r"\{([^{}|]+)(?:\|([^{}|]+))?\}", part, fmt).strip()


def _key(expr: str, row: dict[str, Any]) -> str:
    """A record's key: one column's value, or the text a join makes."""
    return _join(expr, row) if is_join(expr) else _text(row.get(expr)).strip()


def _ends(expr: str, row: dict[str, Any]) -> list[str]:
    """The keys at one end of a relationship: one, or one per item when the column holds a list."""
    if is_join(expr):
        return [k for k in [_join(expr, row)] if k]
    v = row.get(expr)
    items = v if isinstance(v, list) else [v]
    return [k for k in (_text(x).strip() for x in items) if k]


def _pick(v: Any, pick: dict[str, str]) -> list[dict[str, Any]]:
    """The list of records reduced to the picked columns; a record with none of them is dropped."""
    if not isinstance(v, list):
        return []
    out = []
    for item in v:
        if not isinstance(item, dict):
            continue
        flat = flatten(item)
        entry = {name: flat.get(col) for name, col in pick.items() if not _blank(flat.get(col))}
        if entry:
            out.append(entry)
    return out


def _blank(v: Any) -> bool:
    return v is None or v == "" or v == []


def _cast(v: Any, cast: str) -> Any:
    """The value as the cast asks, or raises ValueError."""
    if cast == "number":
        if isinstance(v, bool):
            raise ValueError
        if isinstance(v, (int, float)):
            return v
        n = float(str(v).strip())
        return int(n) if n.is_integer() and "." not in str(v) else n
    if cast == "boolean":
        if isinstance(v, bool):
            return v
        s = str(v).strip().lower()
        if s in ("true", "yes", "1"):
            return True
        if s in ("false", "no", "0"):
            return False
        raise ValueError
    if cast == "date":
        s = str(v).strip()
        if not ISO_DATE.match(s):
            raise ValueError
        return s
    raise ValueError


def _required(schema: Schema, target: str) -> list[str]:
    tname, kind = split_target(target)
    t = schema.entity_types[tname]
    names = [f for f, d in t.fields.items() if d.required and f != "kind"]
    if kind and kind in t.kinds:
        names += [f for f, d in t.kinds[kind].fields.items() if d.required and f not in names]
    return names


def _fits(schema: Schema, rtype: str, from_target: str, to_target: str) -> bool:
    ft, fk = split_target(from_target)
    tt, tk = split_target(to_target)
    for c in schema.relationship_types[rtype].connects:
        if (c.from_type, c.to) == (ft, tt) and c.from_kind in (None, fk) and c.to_kind in (None, tk):
            return True
    return False


def _entities(m: EntityMap, rows: list[dict[str, Any]], schema: Schema, out: dict[tuple[str, str], Entity],
              rejects: list[Reject], left: dict[str, int]) -> None:
    def leave(rule: str) -> None:
        left[rule] = left.get(rule, 0) + 1

    for row in rows:
        if m.where and not m.where.keeps(_text(row.get(m.where.column))):
            leave("where")
            continue
        key = _key(m.key, row)
        if not key:
            leave("blank")
            continue
        if m.route:
            value = _text(row.get(m.route.column)).strip()
            if not value:
                leave("blank")
                continue
            target = m.route.values.get(value)
            if target is None:
                rejects.append(Reject(table=m.table, key=key, reason=f"{m.route.column} = {value} is not routed",
                                      cause="mapping", values={m.route.column: value}))
                continue
            if target == SKIP:
                leave("skip")
                continue                    # dropped on purpose: the mapping says these rows are not things the graph holds
        else:
            target = m.target or ""
        fields: dict[str, Any] = {}
        _, kind = split_target(target)
        if kind:
            fields["kind"] = kind
        failed = False
        for f in m.fields:
            if f.only and f.only != target:
                continue
            if f.source == SKIP:
                continue                    # this instance has no column for the field
            if f.join is not None:
                v: Any = _join(f.join, row)
            else:
                v = f.value if f.source is None else row.get(f.source)
            if _blank(v):
                continue
            if f.pick is not None:
                v = _pick(v, f.pick)
                if not v:
                    continue
            elif f.lookup is not None:
                v = f.lookup.get(_text(v).strip())
                if v is None:
                    continue
            elif f.split is not None:
                v = [p.strip() for p in _text(v).split(f.split) if p.strip()]
            elif f.cast is not None:
                try:
                    v = _cast(v, f.cast)
                except ValueError:
                    rejects.append(Reject(table=m.table, key=key,
                                          reason=f"{target}: {f.source} = {_text(v)} is not a {f.cast}",
                                          cause="either", values={str(f.source): _text(v)}))
                    failed = True
                    break
            fields[f.target] = v
        if failed:
            continue
        missing = [n for n in _required(schema, target) if _blank(fields.get(n))]
        if missing:
            gives = {f.source: f.target for f in m.fields if f.source and f.target in missing}
            rejects.append(Reject(table=m.table, key=key, reason=f"{target}: {', '.join(missing)} required and empty",
                                  cause="either", values={c: _text(row.get(c)) for c in gives}))
            continue
        existing = out.get((target, key))
        if existing is None:
            out[(target, key)] = Entity(target=target, key=key, fields=fields)
        else:
            for n, v in fields.items():
                if _blank(existing.fields.get(n)):
                    existing.fields[n] = v


def _relationships(m: RelationshipMap, rows: list[dict[str, Any]], schema: Schema, by_key: dict[str, str],
                   out: list[Relationship], rejects: list[Reject]) -> None:
    for row in rows:
        if m.where and not m.where.keeps(_text(row.get(m.where.column))):
            continue
        if m.type:
            rtype: str | None = m.type
        else:
            value = _text(row.get(m.type_column or "")).strip()
            if not value:
                continue
            rtype = (m.type_lookup or {}).get(value)
            if rtype is None:
                continue                                    # unlisted values are dropped
        for from_key in _ends(m.from_key, row):
            for to_key in _ends(m.to_key, row):
                from_target, to_target = by_key.get(from_key), by_key.get(to_key)
                if from_target and to_target and not _fits(schema, rtype, from_target, to_target):
                    rejects.append(Reject(table=m.table, key=from_key,
                                          reason=f"{rtype} does not connect {from_target} -> {to_target}",
                                          cause="mapping", values={m.from_key: from_key, m.to_key: to_key}))
                    continue
                out.append(Relationship(type=rtype, from_key=from_key, to_key=to_key, properties=dict(m.properties),
                                        from_target=from_target, to_target=to_target))


def _reads(mapping: Mapping) -> dict[str, set[str]]:
    """The columns each table is read from, parent.<column> credited to the parent table."""
    used: dict[str, set[str]] = {}

    def use(table: str, column: str) -> None:
        if column.startswith(PARENT):
            table, column = table.rsplit(".", 1)[0], column[len(PARENT):]
        used.setdefault(table, set()).add(column)

    def use_key(table: str, expr: str) -> None:
        for c in (join_columns(expr) or [expr]):
            use(table, c)

    for e in mapping.entities:
        use_key(e.table, e.key)
        if e.route:
            use(e.table, e.route.column)
        if e.where:
            use(e.table, e.where.column)
        for f in e.fields:
            if f.source and f.source != SKIP:
                use(e.table, f.source)
            if f.join:
                for c in join_columns(f.join):
                    use(e.table, c)
            if f.pick and f.source:
                for c in f.pick.values():
                    use(f"{e.table}.{f.source}", c)          # the list's records are the nested table
    for r in mapping.relationships:
        use_key(r.table, r.from_key)
        use_key(r.table, r.to_key)
        if r.type_column:
            use(r.table, r.type_column)
        if r.where:
            use(r.table, r.where.column)
    return used


def apply(mapping: Mapping, schema: Schema, tables: dict[str, list[dict[str, Any]]],
          columns: dict[str, list[str]] | None = None) -> Result:
    """Run the mapping over the tables. `columns` (table -> its columns with values, from the profile) is only
    used to report what the mapping leaves unread; a column that is itself a nested table is not listed."""
    entities: dict[tuple[str, str], Entity] = {}
    relationships: list[Relationship] = []
    rejects: list[Reject] = []
    left_out: dict[str, dict[str, int]] = {}
    for m in mapping.entities:
        _entities(m, tables.get(m.table, []), schema, entities, rejects, left_out.setdefault(m.table, {}))
    by_key = {e.key: e.target for e in entities.values()}
    for m in mapping.relationships:
        _relationships(m, tables.get(m.table, []), schema, by_key, relationships, rejects)
    unmapped: dict[str, list[str]] = {}
    if columns:
        used = _reads(mapping)
        for table, names in columns.items():
            left = [n for n in names if n not in used.get(table, set()) and f"{table}.{n}" not in columns]
            if left:
                unmapped[table] = left
    return Result(rows_in={t: len(r) for t, r in tables.items()}, entities=list(entities.values()),
                  relationships=relationships, rejects=rejects, unmapped=unmapped,
                  left_out={t: n for t, n in left_out.items() if n})
