"""The mapping model: the hand-written CMDB mapping is consistent with the schema and a profile of the nested CMDB
shape, and every kind of mistake is reported with a message the author can act on."""
import json
from pathlib import Path

import pytest
import yaml

from app.core.ingest.profile import profile_files
from app.core.mapping import Mapping, parse, validate
from app.core.schema import load

FIXTURE = Path(__file__).with_name("fixtures") / "servicenow_cmdb_mapping.yaml"

# synthetic, shaped like the nested CMDB pull: an envelope, items with attributes, relations and commitments
SAMPLE = {"instance": "x", "pulled": "2026-01-01T00:00:00Z", "result": [
    {"sys_id": "s1", "sys_class_name": "cmdb_ci_service_business", "name": "Payments",
     "attributes": {"short_description": "Takes money", "install_status": "1", "operational_status": "1",
                    "version": "", "serial_number": "", "assignment_group": {"sys_id": "g1", "table": "sys_user_group", "name": "Pay"}},
     "outbound_relations": [{"type": "Contains", "target": {"sys_id": "a1", "name": "pay-api",
                                                            "sys_class_name": "cmdb_ci_appl"},
                             "connection_strength": "Always"}],
     "inbound_relations": [],
     "commitments": [{"sys_id": "c1", "name": "Payments availability", "type": "Availability",
                      "sla_percent": "99.9", "active": "true"}]},
    {"sys_id": "a1", "sys_class_name": "cmdb_ci_appl", "name": "pay-api",
     "attributes": {"short_description": "", "install_status": "1", "operational_status": "1", "version": "2.1",
                    "serial_number": "", "assignment_group": ""},
     "outbound_relations": [{"type": "Runs on", "target": {"sys_id": "h1", "name": "host1",
                                                           "sys_class_name": "cmdb_ci_linux_server"},
                             "connection_strength": "Always"}],
     "inbound_relations": [{"type": "Contained by", "source": {"sys_id": "s1", "name": "Payments",
                                                              "sys_class_name": "cmdb_ci_service_business"},
                            "connection_strength": "Always"}],
     "commitments": []},
]}


@pytest.fixture(scope="module")
def profile():
    return profile_files("servicenow", "cmdb", "snap", [("cmdb.json", json.dumps(SAMPLE).encode())])


@pytest.fixture(scope="module")
def mapping():
    return parse(FIXTURE.read_text())


def test_the_cmdb_mapping_is_consistent_with_the_schema_and_the_profile(mapping, profile):
    assert validate(mapping, load(), profile) == []
    assert validate(mapping, load()) == []                   # and without a profile
    assert mapping.entities[0].targets()[:2] == ["Service/business", "Service/technical"]
    assert mapping.relationships[1].types() == ["DEPENDS_ON"] and mapping.relationships[1].from_key == "parent.sys_id"
    assert mapping.model_dump()["relationships"][0]["from"] == "sys_id"      # the file's words come back out


def edited(**changes) -> Mapping:
    doc = yaml.safe_load(FIXTURE.read_text())
    for path, value in changes.items():
        node = doc
        *parts, last = path.split("__")
        for p in parts:
            node = node[int(p)] if p.isdigit() else node[p]
        if value is None:
            del node[last]
        else:
            node[int(last) if last.isdigit() else last] = value
    return Mapping.model_validate(doc)


@pytest.mark.parametrize("changes, message", [
    ({"schema_version": 2}, "targets schema version 2"),
    ({"entities__0__route__values__cmdb_ci_appl": "Gadget/technical"}, "Gadget is not an entity type"),
    ({"entities__0__route__values__cmdb_ci_appl": "Service"}, "Service needs a kind"),
    ({"entities__0__route__values__cmdb_ci_appl": "Service/widget"}, "Service has no kind widget"),
    ({"entities__0__fields__0__target": "label"}, "has no field label"),
    ({"entities__0__fields__4__only": None}, "Service (business) has no field version; add only:"),
    ({"entities__0__fields__3__lookup": {"cmdb_ci_kubernetes_cluster": "mainframe"}},
     "mainframe not allowed; category is one of database"),
    ({"entities__0__fields__6__value": "ibm"}, "ibm not allowed; provider is one of aws"),
    ({"entities__0__fields__0__target": "id"}, "id is a system field"),
    ({"entities__0__fields__0__target": "kind"}, "kind is set by the route"),
    ({"entities__2__fields__0__target": "description"}, "Agreement requires name, which no field maps"),
    ({"entities__0__fields__0__source": "title"}, "cmdb has no column title"),
    ({"entities__0__fields__1__source": "attributes.serial_number"}, "empty in every row"),
    ({"entities__2__table": "cmdb.promises"}, "the profile has no table cmdb.promises"),
    ({"relationships__0__type": "BLAMES"}, "BLAMES is not a relationship type"),
    ({"relationships__0__type": "DEPENDS_ON"}, "DEPENDS_ON does not connect Service -> Contact"),
    ({"relationships__3__from": "sys_id", "relationships__3__to": "parent.sys_id"},
     "GOVERNED_BY does not connect Agreement -> Service; it connects Service -> Agreement"),
    ({"relationships__0__properties": {"role": "boss"}}, "OWNED_BY.role is one of accountable, support, manager"),
    ({"relationships__0__properties": {"since": "2020"}}, "OWNED_BY carries no property since"),
    ({"relationships__0__from": "parent.sys_id"}, "reaches a parent row, but cmdb is not nested"),
])
def test_each_mistake_is_reported(profile, changes, message):
    problems = validate(edited(**changes), load(), profile)
    assert any(message in p for p in problems), problems


@pytest.mark.parametrize("doc, message", [
    ({"table": "t", "key": "k", "fields": []}, "exactly one of route, target"),
    ({"table": "t", "key": "k", "target": "Role", "fields": [{"target": "name"}]}, "exactly one of source, value"),
    ({"table": "t", "key": "k", "target": "Role", "fields": [{"target": "name", "source": "n", "cast": "date",
                                                               "split": ","}]}, "at most one of cast, lookup, split"),
    ({"table": "t", "key": "k", "target": "Role", "where": {"column": "c"}, "fields": []}, "exactly one of equals, in"),
])
def test_an_entry_with_the_wrong_keys_is_refused_on_parse(doc, message):
    from pydantic import ValidationError
    with pytest.raises(ValidationError, match=message):
        Mapping.model_validate({"source": "s", "dataset": "d", "schema_version": 1, "entities": [doc]})


def test_a_relationship_needs_one_way_to_name_its_type():
    from pydantic import ValidationError
    base = {"source": "s", "dataset": "d", "schema_version": 1, "entities": []}
    with pytest.raises(ValidationError, match="exactly one of type, type_column"):
        Mapping.model_validate({**base, "relationships": [{"table": "t", "from": "a", "to": "b"}]})
    with pytest.raises(ValidationError, match="go together"):
        Mapping.model_validate({**base, "relationships": [{"table": "t", "from": "a", "to": "b",
                                                            "type_column": "c"}]})
