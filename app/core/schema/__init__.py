"""The standard schema (docs/architecture.md, "Standard schema"), loaded from schema.yaml beside this file.

`load()` reads and checks the file once: every relationship rule names an entity type and kind that exist, every
match identifier names a field of its type, and a `kind` field's allowed values are exactly the type's kinds.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field

SCHEMA_FILE = Path(__file__).with_name("schema.yaml")


class SchemaError(ValueError):
    """The schema file contradicts itself."""


class FieldDef(BaseModel):
    model_config = ConfigDict(extra="forbid")
    description: str
    required: bool = False
    values: list[str] | None = None     # allowed values, when the field is a closed set: code dispatches on it
    examples: list[str] | None = None   # the usual values, when the field is open: a source's own word is kept as it comes


class KindDef(BaseModel):
    model_config = ConfigDict(extra="forbid")
    description: str
    fields: dict[str, FieldDef] = {}


class MatchRule(BaseModel):
    model_config = ConfigDict(extra="forbid")
    fields: list[str] = []              # together they identify a record; rules are listed strongest first
    similar: float | None = None        # or: entities whose texts the vector index scores at or above this, 0 to 1
    description: str = ""


class EntityType(BaseModel):
    model_config = ConfigDict(extra="forbid")
    description: str
    fields: dict[str, FieldDef]
    kinds: dict[str, KindDef] = {}
    match: list[MatchRule]

    def kind_values(self) -> list[str]:
        kind = self.fields.get("kind")
        return kind.values or [] if kind else []

    def field_names(self, kind: str | None = None) -> list[str]:
        names = list(self.fields)
        for k, kd in self.kinds.items():
            if kind is None or kind == k:
                names += [f for f in kd.fields if f not in names]
        return names


class Connects(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)
    from_type: str = Field(alias="from")        # `from` is a Python keyword, so the model calls it from_type
    to: str
    from_kind: str | None = None
    to_kind: str | None = None
    description: str = ""


class RelationshipType(BaseModel):
    model_config = ConfigDict(extra="forbid")
    description: str
    connects: list[Connects]
    properties: dict[str, FieldDef] = {}


class Schema(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int
    system_fields: dict[str, str]       # name -> description; set by the core, never a mapping target
    entity_types: dict[str, EntityType]
    relationship_types: dict[str, RelationshipType]


def check(schema: Schema) -> None:
    """Raise SchemaError on the first inconsistency."""
    for tname, t in schema.entity_types.items():
        for sys_name in schema.system_fields:
            if sys_name in t.field_names():
                raise SchemaError(f"{tname}.{sys_name} is a system field; a type cannot declare it")
        fields = list(t.fields.items()) + [(f"{k}.{n}", fd) for k, kd in t.kinds.items() for n, fd in kd.fields.items()]
        for fname, fd in fields:
            if fd.values and fd.examples:
                raise SchemaError(f"{tname}.{fname}: a field has allowed values or examples, one of the two")
        kind = t.fields.get("kind")
        # a type with kind-specific fields lists them under kinds; a kind that adds no fields (Agreement's sla,
        # slo, ...) is just an allowed value
        if t.kinds and (kind is None or kind.values != list(t.kinds)):
            raise SchemaError(f"{tname}: the kind field's values must be exactly its kinds {list(t.kinds)}")
        for rule in t.match:
            if bool(rule.fields) == (rule.similar is not None):
                raise SchemaError(f"{tname}: a match rule names fields or a similarity threshold, one of the two")
            if rule.similar is not None and not 0 < rule.similar <= 1:
                raise SchemaError(f"{tname}: a similarity threshold is above 0 and at most 1")
            for f in rule.fields:
                if f not in t.field_names():
                    raise SchemaError(f"{tname}: match identifier {f} is not a field of the type")
    for rname, r in schema.relationship_types.items():
        for c in r.connects:
            for end, kind in ((c.from_type, c.from_kind), (c.to, c.to_kind)):
                t = schema.entity_types.get(end)
                if t is None:
                    raise SchemaError(f"{rname} connects {end}, which is not an entity type")
                if kind is not None and kind not in t.kind_values():
                    raise SchemaError(f"{rname} names kind {kind} of {end}, which has kinds {t.kind_values()}")


def parse(text: str) -> Schema:
    schema = Schema.model_validate(yaml.safe_load(text))
    check(schema)
    return schema


@lru_cache(maxsize=1)
def load() -> Schema:
    return parse(SCHEMA_FILE.read_text())
