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
                                   "Action", "Trigger", "Knowledge"}
    assert s.entity_types["Signal"].fields["kind"].values == ["kpi", "state", "change", "report"]
    about = s.relationship_types["ABOUT"]
    assert {(c.from_type, c.from_kind, c.to) for c in about.connects} == {("Knowledge", None, "Trigger"),
                                                                           ("Knowledge", "lesson", "Action")}
    assert s.relationship_types["NEXT"].properties["when"].description
    assert s.entity_types["Knowledge"].field_names("link") == ["about", "kind", "runbooks", "replays"]
    svc = s.entity_types["Service"]
    assert svc.fields["kind"].values == list(svc.kinds) == ["business", "offering", "technical", "platform", "infrastructure",
                                                           "network", "api"]
    assert svc.fields["name"].required and "resource_id" in svc.field_names("infrastructure")
    network = svc.kinds["network"].fields["category"]
    assert network.examples == ["vpc", "subnet", "security_group"] and network.values is None and "cidr" in svc.field_names("network")
    assert svc.kinds["platform"].fields["provider"].values is None     # open: a source's own word is kept as it comes
    assert any(c.from_type == "Contact" and c.from_kind == "team" and c.to == "Contact" and c.to_kind == "team"
               for c in s.relationship_types["BELONGS_TO"].connects)     # a team to the group above it (2026-12-17)
    assert all(f.values for n, f in svc.fields.items() if n == "kind")  # closed: code dispatches on the kind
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
    (GOOD.replace("size: {description: How big.}", "size: {description: How big., values: [s, l], examples: [m]}"), "one of the two"),
    (GOOD.replace("fields: [name]}\n  Owner", "fields: [colour]}\n  Owner"), "match identifier colour"),
    (GOOD.replace("name: {description: Its name., required: true}\n      kind",
                  "id: {description: Mine.}\n      kind"), "system field"),
])
def test_parse_rejects_a_schema_that_contradicts_itself(bad, message):
    with pytest.raises(SchemaError, match=message):
        parse(bad)


def test_explore_get_schema_is_a_read_every_role_may_run_and_names_no_values():
    from app.adapters.fakes.audit import InMemoryAuditSink
    from app.adapters.fakes.objectstore import InMemoryObjectStore
    from app.core.dispatcher import Dispatcher
    from app.shared.context import RequestContext
    from app.wiring import build_registry

    d = Dispatcher(build_registry(InMemoryObjectStore(read_only=True), InMemoryObjectStore()), InMemoryAuditSink())
    for role in ("viewer", "editor", "reviewer", "administrator"):
        ctx = RequestContext(user_id=f"dev-{role}", roles=(role,), client_id="c1", channel="test")
        out = d.run(ctx, "explore_get_schema", {})
        assert out["version"] == 1 and "Service" in out["entity_types"]
    assert out["relationship_types"]["OWNED_BY"]["connects"][0] == {
        "from_type": "Service", "to": "Contact", "from_kind": None, "to_kind": None, "description": "A team or a person."}
