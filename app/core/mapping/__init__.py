"""A mapping: how one source dataset becomes entities and relationships of the standard schema (docs/architecture.md,
"Mapping operations, first version"). Every entry is a flat object with a fixed set of keys.

The closed set of operations and where each lives:
  route               EntityMap.route: entity type and kind from one column's value; unlisted values are dropped
  rename              FieldMap.target <- FieldMap.source
  cast                FieldMap.cast
  value lookup        FieldMap.lookup, RelationshipMap.type_lookup
  split               FieldMap.split
  row filter          EntityMap.where, RelationshipMap.where
  match identifier    EntityMap.key (the source record key, kept in the cross-reference) plus the schema's match rules
  reference to relationship, with direction      RelationshipMap.from / .to
  drop                anything not listed

`validate()` checks a mapping against the standard schema and, when given, a profile of the source, and returns every
problem it finds so the author can fix them in one go.
"""
from __future__ import annotations

from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..ingest.profile import Profile
from ..schema import Schema

FLAT = ConfigDict(extra="forbid", validate_by_name=True, validate_by_alias=True, serialize_by_alias=True)

PARENT = "parent."       # in a nested table, parent.<column> reaches the enclosing row


class Route(BaseModel):
    model_config = FLAT
    column: str
    values: dict[str, str]          # source value -> "Type/kind", or "Type" for a type without kinds


class Where(BaseModel):
    model_config = FLAT
    column: str
    equals: str | None = None
    one_of: list[str] | None = Field(default=None, alias="in")

    @model_validator(mode="after")
    def _one_condition(self):
        if (self.equals is None) == (self.one_of is None):
            raise ValueError("a where needs exactly one of equals, in")
        return self

    def keeps(self, value: str) -> bool:
        return value == self.equals if self.equals is not None else value in (self.one_of or [])


class FieldMap(BaseModel):
    model_config = FLAT
    target: str
    source: str | None = None       # a column of the table, or a constant value
    value: str | None = None
    cast: Literal["number", "boolean", "date"] | None = None
    lookup: dict[str, str] | None = None    # source value -> stored value; unlisted values are left blank
    split: str | None = None                # a delimiter: the column holds several values
    only: str | None = None                 # "Type/kind": the field applies to rows routed there only

    @model_validator(mode="after")
    def _one_source_one_transform(self):
        if (self.source is None) == (self.value is None):
            raise ValueError(f"field {self.target}: exactly one of source, value")
        if sum(x is not None for x in (self.cast, self.lookup, self.split)) > 1:
            raise ValueError(f"field {self.target}: at most one of cast, lookup, split")
        return self


class EntityMap(BaseModel):
    model_config = FLAT
    table: str
    key: str                        # the column holding the source record key
    route: Route | None = None      # the type and kind from a column, or ...
    target: str | None = None       # ... one "Type/kind" for every row
    where: Where | None = None
    fields: list[FieldMap]

    @model_validator(mode="after")
    def _one_target(self):
        if (self.route is None) == (self.target is None):
            raise ValueError(f"entities on {self.table}: exactly one of route, target")
        return self

    def targets(self) -> list[str]:
        return [self.target] if self.target else list(dict.fromkeys(self.route.values.values()))  # type: ignore[union-attr]


class RelationshipMap(BaseModel):
    model_config = FLAT
    table: str
    type: str | None = None         # one relationship type for every row, or ...
    type_column: str | None = None  # ... the type from a column through type_lookup; unlisted values are dropped
    type_lookup: dict[str, str] | None = None
    from_key: str = Field(alias="from")     # columns holding source record keys, resolved through the cross-reference
    to_key: str = Field(alias="to")
    where: Where | None = None
    properties: dict[str, str] = {}         # constant link properties

    @model_validator(mode="after")
    def _one_type(self):
        if (self.type is None) == (self.type_column is None):
            raise ValueError(f"relationships on {self.table}: exactly one of type, type_column")
        if (self.type_column is None) != (self.type_lookup is None):
            raise ValueError(f"relationships on {self.table}: type_column and type_lookup go together")
        return self

    def types(self) -> list[str]:
        return [self.type] if self.type else list(dict.fromkeys((self.type_lookup or {}).values()))


class Mapping(BaseModel):
    model_config = FLAT
    source: str
    dataset: str
    schema_version: int
    entities: list[EntityMap]
    relationships: list[RelationshipMap] = []


def parse(text: str) -> Mapping:
    return Mapping.model_validate(yaml.safe_load(text))


def split_target(target: str) -> tuple[str, str | None]:
    t, _, kind = target.partition("/")
    return t, kind or None


def validate(mapping: Mapping, schema: Schema, profile: Profile | None = None) -> list[str]:
    """Every problem found, as messages the author can act on. Empty means the mapping is consistent."""
    problems: list[str] = []
    bad = problems.append

    if mapping.schema_version != schema.version:
        bad(f"targets schema version {mapping.schema_version}; the schema is version {schema.version}")

    # a type and kind that the schema has; returns None and records a problem otherwise
    def target_ok(target: str, where: str) -> tuple[str, str | None] | None:
        tname, kind = split_target(target)
        t = schema.entity_types.get(tname)
        if t is None:
            bad(f"{where}: {tname} is not an entity type")
            return None
        if t.kind_values() and kind is None:
            bad(f"{where}: {tname} needs a kind, one of {', '.join(t.kind_values())}")
            return None
        if kind is not None and kind not in t.kind_values():
            bad(f"{where}: {tname} has no kind {kind}" + (f"; kinds are {', '.join(t.kind_values())}"
                                                           if t.kind_values() else ""))
            return None
        return tname, kind

    tables = {t.name: t for t in profile.tables} if profile else {}

    def column_ok(table: str, column: str, where: str) -> None:
        if not profile:
            return
        t = tables.get(table)
        if t is None:
            return
        if column.startswith(PARENT):
            if t.parent is None:
                bad(f"{where}: {column} reaches a parent row, but {table} is not nested")
                return
            table, column, t = t.parent, column[len(PARENT):], tables[t.parent]
        if column in t.empty_columns:
            bad(f"{where}: column {column} of {table} is empty in every row")
        elif column not in {c.name for c in t.columns}:
            bad(f"{where}: {table} has no column {column}")

    # which entity types a column's values name, when the column is some entity map's key on that table
    keyed: dict[tuple[str, str], set[str]] = {}

    for e in mapping.entities:
        where = f"entities on {e.table}"
        if profile and e.table not in tables:
            bad(f"{where}: the profile has no table {e.table}")
        column_ok(e.table, e.key, where)
        if e.route:
            column_ok(e.table, e.route.column, where)
        if e.where:
            column_ok(e.table, e.where.column, where)
        targets = [tk for tk in (target_ok(x, where) for x in e.targets()) if tk]
        keyed.setdefault((e.table, e.key), set()).update(t for t, _ in targets)
        for f in e.fields:
            fwhere = f"{where}, field {f.target}"
            if f.source is not None:
                column_ok(e.table, f.source, fwhere)
            if f.target in schema.system_fields:
                bad(f"{fwhere}: {f.target} is a system field, set by Lore")
                continue
            if f.target == "kind":
                bad(f"{fwhere}: kind is set by the route or target, not by a field")
                continue
            applies = targets
            if f.only:
                if f.only not in e.targets():
                    bad(f"{fwhere}: only={f.only} is not one of this entry's targets")
                    continue
                applies = [tk for tk in targets if tk == split_target(f.only)]
            for tname, kind in applies:
                t = schema.entity_types[tname]
                if f.target not in t.field_names(kind):
                    bad(f"{fwhere}: {tname}" + (f" ({kind})" if kind else "") + f" has no field {f.target}"
                        + ("; add only: to limit the field to the kinds that have it" if not f.only else ""))
                    continue
                fd = t.fields.get(f.target) or t.kinds[kind].fields[f.target]  # type: ignore[index]
                if fd.values:
                    given = set((f.lookup or {}).values()) if f.lookup else ({f.value} if f.value else set())
                    wrong = sorted(given - set(fd.values))
                    if wrong:
                        bad(f"{fwhere}: {', '.join(wrong)} not allowed; {f.target} is one of {', '.join(fd.values)}")
                    elif not given:
                        bad(f"{fwhere}: {f.target} is one of {', '.join(fd.values)}; map it through a lookup")
        for tname, kind in targets:
            t = schema.entity_types[tname]
            mapped = {f.target for f in e.fields if not f.only or f.only == (f"{tname}/{kind}" if kind else tname)}
            for name, fd in t.fields.items():
                if fd.required and name != "kind" and name not in mapped:
                    bad(f"{where}: {tname} requires {name}, which no field maps")

    for r in mapping.relationships:
        where = f"relationships on {r.table}"
        if profile and r.table not in tables:
            bad(f"{where}: the profile has no table {r.table}")
        for col in (r.from_key, r.to_key, r.type_column, r.where.column if r.where else None):
            if col:
                column_ok(r.table, col, where)
        types = [x for x in r.types() if x in schema.relationship_types
                 or bad(f"{where}: {x} is not a relationship type")]
        # the ends: a key column on this table, or parent.<key> on the enclosing one, names known entity types
        parent = tables[r.table].parent if r.table in tables else None

        def types_at(column: str) -> set[str] | None:
            if column.startswith(PARENT) and parent:
                return keyed.get((parent, column[len(PARENT):]))
            return keyed.get((r.table, column))

        from_types, to_types = types_at(r.from_key), types_at(r.to_key)
        for rtype in types:
            rules = schema.relationship_types[rtype].connects
            fits = [c for c in rules if (from_types is None or c.from_type in from_types)
                    and (to_types is None or c.to in to_types)]
            if not fits:
                bad(f"{where}: {rtype} does not connect "
                    + (", ".join(sorted(from_types)) if from_types else "?") + " -> "
                    + (", ".join(sorted(to_types)) if to_types else "?")
                    + "; it connects " + "; ".join(f"{c.from_type} -> {c.to}" for c in rules))
            allowed = schema.relationship_types[rtype].properties
            for p, v in r.properties.items():
                if p not in allowed:
                    bad(f"{where}: {rtype} carries no property {p}"
                        + (f"; it carries {', '.join(allowed)}" if allowed else ""))
                elif allowed[p].values and v not in allowed[p].values:
                    bad(f"{where}: {rtype}.{p} is one of {', '.join(allowed[p].values)}, not {v}")
    return problems
