"""A mapping: how one source dataset becomes entities and relationships of the standard schema (docs/architecture.md,
"Mapping operations, first version"). Every entry is a flat object with a fixed set of keys.

The closed set of operations and where each lives:
  route               EntityMap.route: entity type and kind from one column's value; unlisted values are dropped
  rename              FieldMap.target <- FieldMap.source
  cast                FieldMap.cast
  value lookup        FieldMap.lookup, RelationshipMap.type_lookup
  split               FieldMap.split
  join                FieldMap.join: text from several columns of the row
  pick                FieldMap.pick: a column holding a list of records becomes a list field of picked columns
  row filter          EntityMap.where, RelationshipMap.where
  match identifier    EntityMap.key (the source record key, kept in the cross-reference) plus the schema's match rules;
                      a column, or text made from several columns in braces when the id is built from them
  reference to relationship, with direction      RelationshipMap.from / .to, each a column or text made from columns;
                      an end column holding a list links each item
  drop                anything not listed

`validate()` checks a mapping against the standard schema and, when given, a profile of the source, and returns every
problem it finds so the author can fix them in one go.
"""
from __future__ import annotations

import re

from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..ingest.profile import Profile
from ..schema import Schema

FLAT = ConfigDict(extra="forbid", validate_by_name=True, validate_by_alias=True, serialize_by_alias=True)

PARENT = "parent."       # in a nested table, parent.<column> reaches the enclosing row
SKIP = "skip"            # a route value whose rows are dropped on purpose; a field's source when this instance has no column for it


JOIN_MODIFIERS = ("lower",)      # {column|lower}: the value lower-cased, as a Backstage reference lower-cases the kind


def join_parts(fmt: str) -> list[tuple[str, str | None]]:
    """Each {column} or {column|modifier} a join names, in order, as (column, modifier)."""
    return [(m.group(1), m.group(2)) for m in re.finditer(r"\{([^{}|]+)(?:\|([^{}|]+))?\}", fmt)]


def join_columns(fmt: str) -> list[str]:
    """The columns a join names in braces, in order, once each."""
    return list(dict.fromkeys(c for c, _ in join_parts(fmt)))


def is_join(expr: str) -> bool:
    """Whether a key or an end is text made from columns rather than one column."""
    return bool(join_columns(expr))


def check_join(fmt: str, where: str) -> None:
    """Raises ValueError when the join names no column or a modifier that does not exist."""
    parts = join_parts(fmt)
    if not parts:
        raise ValueError(f"{where}: join names no column in braces")
    for column, modifier in parts:
        if modifier is not None and modifier not in JOIN_MODIFIERS:
            raise ValueError(f"{where}: {{{column}|{modifier}}} is not a modifier; the modifiers are {', '.join(JOIN_MODIFIERS)}")


KEY_HOW = ("a column, or text made from several columns, each in braces, when the id is built from them: "
           '"{kind|lower}:{metadata.namespace}/{metadata.name}"; |lower lower-cases a column')

TARGET_HOW = ('the entity type and kind written "Type/kind", for example Service/technical or Contact/team; a type '
              'without kinds is written on its own, for example Role')


class Route(BaseModel):
    model_config = FLAT
    column: str = Field(description="The column whose value decides the entity type and kind of the row.")
    values: dict[str, str] = Field(description=f"Source value -> {TARGET_HOW}, or skip to drop the value's rows on "
                                               "purpose. Rows with a value not listed are rejected.")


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
    source: str | None = None       # a column of the table (or skip: this instance has none for the field), or a constant value, or text joined from columns
    value: str | None = None
    join: str | None = Field(default=None, description='Text made from several columns of the row, each named '
                                                       'in braces: "{aggregate_statop} of {threshold_field} every '
                                                       '{alert_period} min". A blank column reads as blank; when '
                                                       'every column is blank the field is left out.')
    cast: Literal["number", "boolean", "date"] | None = None
    lookup: dict[str, str] | None = None    # source value -> stored value; unlisted values are left blank
    split: str | None = None                # a delimiter: the column holds several values
    pick: dict[str, str] | None = Field(default=None, description="For a source column that holds a list of "
                                                                  "records: the field becomes a list with one entry "
                                                                  "per record, each reduced to these names, written "
                                                                  "stored name -> record column; {level: "
                                                                  "severityLabel, from: thresholdValue}. Records "
                                                                  "with none of the columns are dropped.")
    only: str | None = Field(default=None, description=f"Limits the field to rows routed to one target: {TARGET_HOW}.")

    @model_validator(mode="after")
    def _one_source_one_transform(self):
        if sum(x is not None for x in (self.source, self.value, self.join)) != 1:
            raise ValueError(f"field {self.target}: exactly one of source, value, join")
        if sum(x is not None for x in (self.cast, self.lookup, self.split, self.pick)) > 1:
            raise ValueError(f"field {self.target}: at most one of cast, lookup, split, pick")
        if self.pick is not None and self.source is None:
            raise ValueError(f"field {self.target}: pick needs a source column holding a list of records")
        if self.join is not None and any(x is not None for x in (self.cast, self.lookup, self.split, self.pick)):
            raise ValueError(f"field {self.target}: join takes no transform")
        if self.join is not None:
            check_join(self.join, f"field {self.target}")
        return self


class EntityMap(BaseModel):
    model_config = FLAT
    table: str
    key: str = Field(description=f"The source record key: {KEY_HOW}.")
    route: Route | None = None      # the type and kind from a column, or ...
    target: str | None = Field(default=None, description=f"One target for every row: {TARGET_HOW}. Use route "
                                                         "instead when the type depends on a column's value.")
    where: Where | None = None
    fields: list[FieldMap]

    @model_validator(mode="after")
    def _one_target(self):
        if (self.route is None) == (self.target is None):
            raise ValueError(f"entities on {self.table}: exactly one of route, target")
        if is_join(self.key):
            check_join(self.key, f"entities on {self.table}, key")
        return self

    def targets(self) -> list[str]:
        if self.target:
            return [self.target]
        return [t for t in dict.fromkeys(self.route.values.values()) if t != SKIP]  # type: ignore[union-attr]


class RelationshipMap(BaseModel):
    model_config = FLAT
    table: str
    type: str | None = None         # one relationship type for every row, or ...
    type_column: str | None = None  # ... the type from a column through type_lookup; unlisted values are dropped
    type_lookup: dict[str, str] | None = None
    from_key: str = Field(alias="from", description=f"The source record key of the from end: {KEY_HOW}. In a nested "
                                                    "table, parent.<column> reaches the enclosing row, for example "
                                                    "parent.sys_id. A column holding a list links each item.")
    to_key: str = Field(alias="to", description=f"The source record key of the to end: {KEY_HOW}; parent.<column> "
                                                "reaches the enclosing row in a nested table. A column holding a list "
                                                "links each item.")
    where: Where | None = None
    properties: dict[str, str] = {}         # constant link properties

    @model_validator(mode="after")
    def _one_type(self):
        if (self.type is None) == (self.type_column is None):
            raise ValueError(f"relationships on {self.table}: exactly one of type, type_column")
        if (self.type_column is None) != (self.type_lookup is None):
            raise ValueError(f"relationships on {self.table}: type_column and type_lookup go together")
        for end, expr in (("from", self.from_key), ("to", self.to_key)):
            if is_join(expr):
                check_join(expr, f"relationships on {self.table}, {end}")
        return self

    def types(self) -> list[str]:
        return [self.type] if self.type else list(dict.fromkeys((self.type_lookup or {}).values()))


class Mapping(BaseModel):
    model_config = FLAT
    source: str = Field(description="The source the mapping is for, as listed by explore_list_inventory.")
    dataset: str = Field(description="The dataset within the source.")
    schema_version: int = Field(description="The standard schema's version, as explore_get_schema reports it; the "
                                            "draft is checked against it.")
    entities: list[EntityMap] = Field(description="One entry per source table that becomes entities: the table as the "
                                                  "profile names it, the key column, one target or a route from a "
                                                  "column's values, an optional where, and the fields, each a schema "
                                                  "field filled from a column, a constant or a join.")
    relationships: list[RelationshipMap] = Field(default=[], description="One entry per table that links entities: the "
                                                 "table, one type or a type column with its lookup, the from and to key "
                                                 "columns (parent.<column> reaches the enclosing row of a nested table), "
                                                 "an optional where and constant properties. Empty when the dataset "
                                                 "gives no links.")


def parse(text: str) -> Mapping:
    return Mapping.model_validate(yaml.safe_load(text))


def split_target(target: str) -> tuple[str, str | None]:
    t, _, kind = target.partition("/")
    return t, kind or None


class Gap(BaseModel):
    """One place where a mapping and a pull disagree, in a shape a mapping job can close: a route value with rows and
    no target, a column a field names that the pull lacks, or a lookup value the field's lookup does not cover. The
    same finding is also in the report's problems or notes as a message."""
    gap: Literal["route_value", "missing_column", "lookup_value"]
    table: str
    column: str = ""        # route_value: the route column; missing_column: the column named
    field: str = ""         # missing_column, lookup_value: the field
    value: str = ""         # route_value, lookup_value: the value
    rows: int = 0           # route_value, lookup_value: how many rows carry the value


class Report(BaseModel):
    problems: list[str]     # what must change; empty means the mapping is consistent
    notes: list[str]        # worth knowing, not wrong: values the mapping lists that this snapshot does not show
    gaps: list[Gap] = []    # the problems and notes a job can close, structured


def validate(mapping: Mapping, schema: Schema, profile: Profile | None = None) -> list[str]:
    """Every problem found, as messages the author can act on. Empty means the mapping is consistent."""
    return check(mapping, schema, profile).problems


def check(mapping: Mapping, schema: Schema, profile: Profile | None = None) -> Report:
    """Every problem and note found. A mapping may cover more than one snapshot shows, as a source template does,
    so a listed value absent from the data is a note; a data value the mapping drops is a problem."""
    problems: list[str] = []
    notes: list[str] = []
    gaps: list[Gap] = []
    bad = problems.append
    note = notes.append

    if mapping.schema_version != schema.version:
        bad(f"targets schema version {mapping.schema_version}; the schema is version {schema.version}")

    # a type and kind that the schema has; returns None and records a problem otherwise
    def target_ok(target: str, where: str) -> tuple[str, str | None] | None:
        tname, kind = split_target(target)
        t = schema.entity_types.get(tname)
        if t is None:
            bad(f"{where}: {tname} is not an entity type; write {TARGET_HOW}. The entity types are "
                f"{', '.join(schema.entity_types)}")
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

    def key_ok(table: str, expr: str, where: str) -> None:
        """A key or an end: one column, or every column a join names."""
        for column in (join_columns(expr) or [expr]):
            column_ok(table, column, where)

    def column_ok(table: str, column: str, where: str, field: str = "") -> None:
        if not profile or column == SKIP:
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
            note(f"{where}: column {column} of {table} is empty in every row of this snapshot")
        elif column not in {c.name for c in t.columns}:
            hint = ""
            if t.parent and column.split(".")[-1] in {c.name for c in tables[t.parent].columns}:
                hint = f"; parent.{column.split('.')[-1]} reaches the enclosing {t.parent} row's {column.split('.')[-1]}"
            note(f"{where}: {table} has no column {column} in this snapshot{hint}")
            if field:
                gaps.append(Gap(gap="missing_column", table=table, column=column, field=field))

    def data_values(table: str, column: str) -> dict[str, int] | None:
        """The values the profile kept for a column, or None when it kept none (or there is no profile)."""
        t = tables.get(table)
        if t is None:
            return None
        if column.startswith(PARENT) and t.parent:
            table, column, t = t.parent, column[len(PARENT):], tables[t.parent]
        col = next((c for c in t.columns if c.name == column), None)
        return col.values if col else None

    def values_ok(table: str, column: str, used: list[str], where: str, what: str, covering: bool, field: str = "") -> None:
        """Every value a mapping uses occurs in the data; and when `covering`, every value in the data is used,
        since an unlisted value drops the row or leaves the field blank. An unused value is a gap: a route value
        when `field` is empty, a lookup value of that field otherwise."""
        have = data_values(table, column)
        if have is None:
            return
        absent = [v for v in used if v not in have]
        if absent:
            note(f"{where}: no row in this snapshot has {column} = {', '.join(absent)}; the values are "
                 f"{', '.join(have)}")
        if covering:
            unused = [v for v in have if v not in used]
            if unused:
                bad(f"{where}: {what} leaves {column} = {', '.join(unused)} unmapped ({sum(have[v] for v in unused)} "
                    f"rows); list every value, or filter those rows out with where")
                for v in unused:
                    gaps.append(Gap(gap="lookup_value" if field else "route_value", table=table, column=column,
                                    field=field, value=v, rows=have[v]))

    # which entity types a column's values name, when the column is some entity map's key on that table
    keyed: dict[tuple[str, str], set[str]] = {}

    for e in mapping.entities:
        where = f"entities on {e.table}"
        if profile and e.table not in tables:
            note(f"{where}: this snapshot has no table {e.table}")
        key_ok(e.table, e.key, where)
        if e.route:
            column_ok(e.table, e.route.column, where)
            values_ok(e.table, e.route.column, list(e.route.values), where, "the route",
                      covering=not (e.where and e.where.column == e.route.column))
        if e.where:
            column_ok(e.table, e.where.column, where)
            values_ok(e.table, e.where.column, [e.where.equals] if e.where.equals is not None else e.where.one_of or [],
                      where, "where", covering=False)
        targets = [tk for tk in (target_ok(x, where) for x in e.targets()) if tk]
        keyed.setdefault((e.table, e.key), set()).update(t for t, _ in targets)
        for f in e.fields:
            fwhere = f"{where}, field {f.target}"
            if f.source is not None:
                column_ok(e.table, f.source, fwhere, field=f.target)
                if f.lookup and not f.only:
                    values_ok(e.table, f.source, list(f.lookup), fwhere, "the lookup", covering=True, field=f.target)
                elif f.lookup and e.route and f.source == e.route.column:
                    # the field applies to one target only, so the lookup must cover the values routed there
                    routed = [v for v, tgt in e.route.values.items() if tgt == f.only]
                    missing = [v for v in routed if v not in f.lookup]
                    if missing:
                        bad(f"{fwhere}: the lookup leaves {f.source} = {', '.join(missing)} unmapped, which the "
                            f"route sends to {f.only}")
                        rows = data_values(e.table, f.source) or {}
                        gaps.extend(Gap(gap="lookup_value", table=e.table, column=f.source, field=f.target, value=v,
                                        rows=rows.get(v, 0)) for v in missing)
                elif f.lookup:
                    values_ok(e.table, f.source, list(f.lookup), fwhere, "the lookup", covering=False)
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
            mapped = {f.target for f in e.fields if f.source != SKIP
                      and (not f.only or f.only == (f"{tname}/{kind}" if kind else tname))}
            for name, fd in t.fields.items():
                if fd.required and name != "kind" and name not in mapped:
                    bad(f"{where}: {tname} requires {name}, which no field maps")

    for r in mapping.relationships:
        where = f"relationships on {r.table}"
        if profile and r.table not in tables:
            note(f"{where}: this snapshot has no table {r.table}")
        key_ok(r.table, r.from_key, where)
        key_ok(r.table, r.to_key, where)
        for col in (r.type_column, r.where.column if r.where else None):
            if col:
                column_ok(r.table, col, where)
        if r.type_column and r.type_lookup:
            values_ok(r.table, r.type_column, list(r.type_lookup), where, "the type lookup", covering=False)
        if r.where:
            values_ok(r.table, r.where.column, [r.where.equals] if r.where.equals is not None else r.where.one_of or [],
                      where, "where", covering=False)
        types = [x for x in r.types() if x in schema.relationship_types
                 or bad(f"{where}: {x} is not a relationship type")]
        # the ends: a key column on this table, or parent.<key> on the enclosing one, names known entity types
        parent = tables[r.table].parent if r.table in tables else None

        def types_at(expr: str) -> set[str] | None:
            """The entity types a key names; None when unknown, including when its targets were wrong. An end that
            reaches the enclosing row, parent.<column> or a join of such columns, names the parent table's key."""
            columns = join_columns(expr) or [expr]
            if parent and all(c.startswith(PARENT) for c in columns):
                return keyed.get((parent, expr.replace(PARENT, ""))) or None
            return keyed.get((r.table, expr)) or None

        from_types, to_types = types_at(r.from_key), types_at(r.to_key)
        for rtype in types:
            rules = schema.relationship_types[rtype].connects
            fits = [c for c in rules if (from_types is None or c.from_type in from_types)
                    and (to_types is None or c.to in to_types)]
            if not fits and (from_types or to_types):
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
    return Report(problems=problems, notes=notes, gaps=list({g.model_dump_json(): g for g in gaps}.values()))   # once each
