"""The standard schema file loads, is consistent, and the loader rejects a file that contradicts itself."""
import pytest

from app.core.schema import SchemaError, load, parse

GOOD = """
version: 1
system_fields: {id: The id.}
entity_types:
  Thing:
    description: A thing.
    fields:
      name: {description: Its name., required: true}
      kind: {description: Its kind., required: true, values: [a, b]}
    kinds:
      a: {description: Kind a., fields: {size: {description: How big.}}}
      b: {description: Kind b.}
    match:
      - {fields: [name]}
  Owner:
    description: Who has it.
    fields:
      name: {description: Its name., required: true}
    match:
      - {fields: [name]}
relationship_types:
  OWNED_BY:
    description: Who has it.
    connects:
      - {from: Thing, from_kind: a, to: Owner}
"""


def test_the_standard_schema_loads_and_is_consistent():
    s = load()
    assert s.version == 1 and "client_id" in s.system_fields
    assert set(s.entity_types) == {"Service", "Contact", "Role", "Rule", "Agreement", "LineOfBusiness", "Signal",
                                   "Action"}
    svc = s.entity_types["Service"]
    assert svc.fields["kind"].values == list(svc.kinds) == ["business", "technical", "platform", "infrastructure",
                                                           "api"]
    assert svc.fields["name"].required and "resource_id" in svc.field_names("infrastructure")
    assert "resource_id" not in svc.field_names("api") and svc.match[0].fields == ["resource_id"]
    owned = s.relationship_types["OWNED_BY"]
    assert owned.properties["role"].values == ["accountable", "support", "manager"]
    assert {(c.from_type, c.to) for c in owned.connects} >= {("Service", "Contact"), ("Agreement", "Contact")}
    assert all(t.description and all(f.description for f in t.fields.values()) for t in s.entity_types.values())


def test_parse_accepts_a_consistent_schema():
    s = parse(GOOD)
    assert s.entity_types["Thing"].field_names("a") == ["name", "kind", "size"]
    assert s.relationship_types["OWNED_BY"].connects[0].from_kind == "a"


@pytest.mark.parametrize("bad, message", [
    (GOOD.replace("to: Owner", "to: Nobody"), "not an entity type"),
    (GOOD.replace("from_kind: a", "from_kind: z"), "names kind z"),
    (GOOD.replace("values: [a, b]", "values: [a]"), "exactly its kinds"),
    (GOOD.replace("fields: [name]}\n  Owner", "fields: [colour]}\n  Owner"), "match identifier colour"),
    (GOOD.replace("name: {description: Its name., required: true}\n      kind",
                  "id: {description: Mine.}\n      kind"), "system field"),
])
def test_parse_rejects_a_schema_that_contradicts_itself(bad, message):
    with pytest.raises(SchemaError, match=message):
        parse(bad)
