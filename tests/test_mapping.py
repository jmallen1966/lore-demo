"""The mapping model: the hand-written CMDB mapping is consistent with the schema and a profile of the nested CMDB
shape, and every kind of mistake is reported with a message the author can act on."""
from pathlib import Path

import pytest
import yaml

from app.core.ingest.profile import profile_files
from app.core.mapping import Mapping, parse, validate
from app.core.schema import load

FIXTURE = Path(__file__).with_name("fixtures") / "servicenow_cmdb_mapping.yaml"

# synthetic, shaped like the nested CMDB pull: an envelope, items with attributes, relations and commitments
SAMPLE_FILE = Path(__file__).with_name("fixtures") / "servicenow_cmdb_sample.json"


@pytest.fixture(scope="module")
def profile():
    return profile_files("servicenow", "cmdb", "snap", [("cmdb.json", SAMPLE_FILE.read_bytes())])


@pytest.fixture(scope="module")
def mapping():
    return parse(FIXTURE.read_text())


def test_the_cmdb_mapping_is_consistent_with_the_schema_and_the_profile(mapping, profile):
    assert validate(mapping, load(), profile) == []
    assert validate(mapping, load()) == []                   # and without a profile
    assert mapping.entities[0].targets()[:3] == ["Service/business", "Service/offering", "Service/technical"]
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


def test_an_open_field_takes_a_sources_own_word_and_a_closed_one_refuses_it(profile):
    """Category and provider list their usual values as examples (2026-12-17): a value outside them is no problem,
    since nothing in the code dispatches on it and a person tidies it on the card; a relationship's role stays closed."""
    assert validate(edited(entities__0__fields__3__lookup={"cmdb_ci_db_postgresql_instance": "database", "cmdb_ci_kubernetes_cluster": "mainframe"}), load(), profile) == []
    assert validate(edited(entities__0__fields__6__value="ibm"), load(), profile) == []
    assert any("role is one of" in p for p in validate(edited(relationships__0__properties={"role": "boss"}), load(), profile))


@pytest.mark.parametrize("changes, message", [
    ({"schema_version": 2}, "targets schema version 2"),
    ({"entities__0__route__values__cmdb_ci_appl": "Gadget/technical"},
     "Gadget is not an entity type; write the entity type and kind written \"Type/kind\""),
    ({"entities__0__route__values__cmdb_ci_appl": "Service.technical"}, "Service.technical is not an entity type"),
    ({"entities__0__route__values__cmdb_ci_appl": "Service"}, "Service needs a kind"),
    ({"entities__0__route__values__cmdb_ci_appl": "Service/widget"}, "Service has no kind widget"),
    ({"entities__0__fields__0__target": "label"}, "has no field label"),
    ({"entities__0__fields__4__only": None}, "Service (business) has no field version; add only:"),
    ({"entities__0__fields__0__target": "id"}, "id is a system field"),
    ({"entities__0__fields__0__target": "kind"}, "kind is set by the route"),
    ({"entities__2__fields__0__target": "description"}, "Agreement requires name, which no field maps"),
    ({"relationships__0__type": "BLAMES"}, "BLAMES is not a relationship type"),
    ({"relationships__0__type": "DEPENDS_ON"}, "DEPENDS_ON does not connect Service -> Contact"),
    ({"relationships__3__from": "sys_id", "relationships__3__to": "parent.sys_id"},
     "GOVERNED_BY does not connect Agreement -> Service; it connects Service -> Agreement"),
    ({"relationships__0__properties": {"role": "boss"}}, "OWNED_BY.role is one of accountable, support, manager"),
    ({"relationships__0__properties": {"since": "2020"}}, "OWNED_BY carries no property since"),
    ({"relationships__0__from": "parent.sys_id"}, "reaches a parent row, but cmdb is not nested"),
    ({"entities__0__route__values__cmdb_ci_linux_server": None},
     "the route leaves sys_class_name = cmdb_ci_linux_server unmapped (2 rows)"),
    ({"entities__0__fields__2__lookup": {"1": "operational"}},
     "the lookup leaves attributes.operational_status = 6 unmapped (1 rows)"),
    ({"entities__0__fields__3__lookup": {"cmdb_ci_db_postgresql_instance": "database"}},
     "the lookup leaves sys_class_name = cmdb_ci_kubernetes_cluster unmapped, which the route sends to Service/platform"),
])
def test_each_mistake_is_reported(profile, changes, message):
    problems = validate(edited(**changes), load(), profile)
    assert any(message in p for p in problems), problems


@pytest.mark.parametrize("changes, message", [
    ({"entities__0__route__values__cmdb_ci_service_auto": "Service/technical"},
     "no row in this snapshot has sys_class_name = cmdb_ci_service_auto; the values are cmdb_ci_service_business"),
    ({"relationships__1__type_lookup": {"Hosted on": "DEPENDS_ON", "Runs on": "DEPENDS_ON", "Depends on": "DEPENDS_ON",
                                        "Consumes": "DEPENDS_ON"}}, "no row in this snapshot has type = Hosted on"),
    ({"entities__0__where": {"column": "attributes.install_status", "in": ["1", "9"]}},
     "no row in this snapshot has attributes.install_status = 9"),
    ({"entities__0__fields__0__source": "title"}, "cmdb has no column title in this snapshot"),
    ({"entities__0__fields__1__source": "attributes.serial_number"}, "empty in every row of this snapshot"),
    ({"entities__2__table": "cmdb.promises"}, "this snapshot has no table cmdb.promises"),
    ({"relationships__1__from": "cmdb.sys_id"},
     "cmdb.outbound_relations has no column cmdb.sys_id in this snapshot; parent.sys_id reaches the enclosing cmdb row's sys_id"),
])
def test_a_listed_value_the_snapshot_lacks_is_a_note_not_a_problem(profile, changes, message):
    from app.core.mapping import check
    report = check(edited(**changes), load(), profile)
    assert report.problems == [] and any(message in n for n in report.notes), report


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


def test_a_relationship_end_whose_target_was_wrong_is_not_also_reported_as_a_wrong_direction(profile):
    problems = validate(edited(entities__2__target="Agreement"), load(), profile)
    assert len(problems) == 1 and "Agreement needs a kind" in problems[0]


def test_a_key_made_from_columns_is_checked_column_by_column_and_a_bad_modifier_is_refused():
    from pydantic import ValidationError
    base = {"source": "s", "dataset": "d", "schema_version": 1}
    joined = {"table": "cmdb", "key": "{sys_class_name|lower}:{sys_id}", "target": "Role", "fields": [{"target": "name", "source": "name"}]}
    assert validate(Mapping.model_validate({**base, "entities": [joined]}), load()) == []
    with pytest.raises(ValidationError, match="not a modifier"):
        Mapping.model_validate({**base, "entities": [{**joined, "key": "{sys_class_name|upper}:{sys_id}"}]})
    with pytest.raises(ValidationError, match="not a modifier"):
        Mapping.model_validate({**base, "entities": [], "relationships": [
            {"table": "t", "type": "DEPENDS_ON", "from": "{a|shout}", "to": "b"}]})


def test_a_joined_key_naming_a_column_the_snapshot_lacks_is_a_note(profile):
    from app.core.mapping import check
    m = Mapping.model_validate({"source": "s", "dataset": "d", "schema_version": 1, "entities": [
        {"table": "cmdb", "key": "{sys_class_name}:{nope}", "target": "Role", "fields": [{"target": "name", "source": "name"}]}]})
    report = check(m, load(), profile)
    assert report.problems == [] and any("cmdb has no column nope" in n for n in report.notes)


def test_an_end_joined_over_the_enclosing_row_names_the_parent_tables_key(profile):
    """A relationship whose from is a join of parent.<column>s resolves to the entity the parent table's key makes, so a
    wrong direction is caught exactly as for a plain parent.<column>."""
    m = Mapping.model_validate({"source": "s", "dataset": "d", "schema_version": 1, "entities": [
        {"table": "cmdb", "key": "{sys_class_name}:{sys_id}", "target": "Service/technical", "fields": [{"target": "name", "source": "name"}]},
        {"table": "cmdb.commitments", "key": "sys_id", "target": "Agreement/sla", "fields": [{"target": "name", "source": "name"}]},
    ], "relationships": [
        {"table": "cmdb.commitments", "type": "GOVERNED_BY", "from": "sys_id", "to": "{parent.sys_class_name}:{parent.sys_id}"}]})
    problems = validate(m, load(), profile)
    assert len(problems) == 1 and "GOVERNED_BY does not connect Agreement -> Service" in problems[0]
