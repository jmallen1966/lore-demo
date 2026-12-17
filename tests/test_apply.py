"""The mapping executor over the synthetic nested CMDB sample with its hand-written mapping. Expected numbers are
derived from the sample's records: 20 items, ci19 retired (install_status 7), groups g0..g2, two commitments."""
from collections import Counter
from pathlib import Path

import pytest
import yaml

from app.core.ingest.profile import profile_files
from app.core.mapping import Mapping
from app.core.mapping.apply import apply, tables_from_files
from app.core.schema import load

FIXTURES = Path(__file__).with_name("fixtures")


def mapping() -> Mapping:
    return Mapping.model_validate(yaml.safe_load((FIXTURES / "servicenow_cmdb_mapping.yaml").read_text()))


def files():
    return [("cmdb.json", (FIXTURES / "servicenow_cmdb_sample.json").read_bytes())]


def run(m: Mapping | None = None, fs=None):
    fs = fs or files()
    profile = profile_files("servicenow", "cmdb", "s", fs)
    columns = {t.name: [c.name for c in t.columns] for t in profile.tables}
    return apply(m or mapping(), load(), tables_from_files(fs), columns)


def test_nested_tables_carry_the_parent_row_and_match_the_profile_names():
    tables = tables_from_files(files())
    assert {t: len(r) for t, r in tables.items()} == {"cmdb": 20, "cmdb.outbound_relations": 16,
                                                      "cmdb.inbound_relations": 4, "cmdb.commitments": 2}
    first = tables["cmdb.outbound_relations"][0]
    assert first["type"] == "Runs on" and first["target.sys_id"] == "ci02" and first["parent.sys_id"] == "ci01"
    assert "parent.outbound_relations" not in first           # lists are not carried down


def test_entities_are_routed_filtered_keyed_and_folded():
    r = run()
    assert Counter(e.target for e in r.entities) == {"Service/technical": 10, "Service/business": 2,
                                                     "Service/offering": 2, "Service/platform": 4, "Contact/team": 3,
                                                     "Agreement/sla": 2, "Service/infrastructure": 1}
    assert "ci19" not in {e.key for e in r.entities}         # retired: filtered by where, not rejected
    by_key = {e.key: e for e in r.entities}
    assert by_key["ci07"].fields == {"kind": "platform", "name": "thing-07", "description": "Synthetic item 7",
                                     "lifecycle_state": "operational", "category": "database", "version": "2.1"}
    assert by_key["ci09"].fields["provider"] == "on-prem" and "version" not in by_key["ci08"].fields
    assert by_key["g1"].fields == {"kind": "team", "name": "Team 1"}  # one team for the many rows naming it
    assert by_key["c1"].fields["target"] == 99.9 and by_key["c1"].fields["unit"] == "%"
    assert r.rows_in["cmdb"] == 20


def test_relationships_resolve_their_ends_and_the_schema_rejects_what_it_does_not_connect():
    r = run()
    assert Counter(x.type for x in r.relationships) == {"OWNED_BY": 15, "DEPENDS_ON": 12, "GOVERNED_BY": 2,
                                                        "BELONGS_TO": 4}
    unresolved = [(x.type, x.from_key) for x in r.relationships if x.from_target is None or x.to_target is None]
    assert unresolved == [("OWNED_BY", "ci19"), ("DEPENDS_ON", "ci19"), ("BELONGS_TO", "ci19")]
    assert r.rejects == []            # an application, a platform and a service each belong to the technical service containing them
    # a relationship the schema does not connect is rejected with both keys: an offering cannot belong to a technical service
    m = mapping()
    m.relationships = [x for x in m.relationships if x.type != "BELONGS_TO" and x.type_lookup != {"Contains": "BELONGS_TO"}] + [
        x for x in m.relationships if x.type_lookup == {"Contains": "BELONGS_TO"}]
    import json
    items = json.loads(files()[0][1])
    items["result"][3]["sys_class_name"] = "service_offering"                    # ci03, contained by ci02
    r = run(m, fs=[("cmdb.json", json.dumps(items).encode())])
    assert [(j.key, j.reason, j.values) for j in r.rejects] == [
        ("ci03", "BELONGS_TO does not connect Service/offering -> Service/technical", {"target.sys_id": "ci03", "parent.sys_id": "ci02"})]
    owned = next(x for x in r.relationships if x.type == "OWNED_BY")
    assert owned.properties == {"role": "support"} and owned.to_target == "Contact/team"


def test_unmapped_columns_are_reported_by_table_without_the_nested_tables_themselves():
    r = run()
    assert r.unmapped == {"cmdb.outbound_relations": ["target.name", "target.sys_class_name", "connection_strength"],
                          "cmdb.inbound_relations": ["type", "source.sys_id", "source.name", "source.sys_class_name",
                                                     "connection_strength"],
                          "cmdb.commitments": ["active"]}


def test_a_row_is_rejected_for_an_unrouted_value_a_bad_cast_or_an_empty_required_field_and_skipped_without_a_key():
    import json
    items = json.loads(files()[0][1])
    items["result"][0]["sys_class_name"] = "cmdb_ci_printer"
    items["result"][1]["name"] = ""
    items["result"][2]["sys_id"] = ""
    items["result"][11]["commitments"][0]["sla_percent"] = "high"
    r = run(fs=[("cmdb.json", json.dumps(items).encode())])
    reasons = {(j.table, j.key): j.reason for j in r.rejects}
    assert reasons[("cmdb", "ci00")] == "sys_class_name = cmdb_ci_printer is not routed"
    assert reasons[("cmdb", "ci01")] == "Service/offering: name required and empty"
    assert not any(j.key == "" for j in r.rejects) and "" not in {e.key for e in r.entities}   # no key: nothing to map
    assert reasons[("cmdb.commitments", "c11")] == "Agreement/sla: sla_percent = high is not a number"
    values = {(j.table, j.key): j.values for j in r.rejects}            # the values the reason names, for research
    assert values[("cmdb", "ci00")] == {"sys_class_name": "cmdb_ci_printer"}
    assert values[("cmdb", "ci01")] == {"name": ""}
    assert values[("cmdb.commitments", "c11")] == {"sla_percent": "high"}


@pytest.mark.parametrize("value,cast,expected", [("12", "number", 12), ("99.9", "number", 99.9), (3, "number", 3),
                                                 ("true", "boolean", True), ("0", "boolean", False),
                                                 ("2026-01-02T03:04", "date", "2026-01-02T03:04")])
def test_casts(value, cast, expected):
    from app.core.mapping.apply import _cast
    assert _cast(value, cast) == expected


def test_split_makes_a_list_and_a_lookup_miss_leaves_the_field_out():
    m = mapping()
    m.entities[2].fields.append(type(m.entities[2].fields[0]).model_validate({"target": "tags", "source": "type",
                                                                              "split": "l"}))   # "Timeliness"
    m.entities[0].fields[2].lookup = {"9": "retired"}        # operational_status 1 is unlisted now
    r = run(m)
    by_key = {e.key: e for e in r.entities}
    assert by_key["c1"].fields["tags"] == ["Time", "iness"]
    assert "lifecycle_state" not in by_key["ci00"].fields and not any(j.key == "ci00" for j in r.rejects)


def test_join_makes_text_from_columns_and_pick_folds_a_list_of_records_into_a_list_field():
    import json
    rows = [{"_key": "k1", "title": "Error rate", "statop": "avg", "field": "error_rate_pct", "period": "1",
             "levels": [{"label": "medium", "value": 1, "color": "#fff"}, {"label": "high", "value": 2}, {"label": ""}]},
            {"_key": "k2", "title": "Latency", "statop": "", "field": "", "period": "", "levels": []}]
    fs = [("kpi.json", json.dumps(rows).encode())]
    m = Mapping.model_validate({"source": "s", "dataset": "d", "schema_version": 1, "relationships": [], "entities": [
        {"table": "kpi", "key": "_key", "target": "Signal/kpi", "fields": [
            {"target": "name", "source": "title"},
            {"target": "measures", "join": "{statop} of {field} every {period} min"},
            {"target": "thresholds", "source": "levels", "pick": {"level": "label", "from": "value"}}]}]})
    out = run(m, fs)
    k1, k2 = sorted(out.entities, key=lambda e: e.key)
    assert k1.fields["measures"] == "avg of error_rate_pct every 1 min"
    assert k1.fields["thresholds"] == [{"level": "medium", "from": 1}, {"level": "high", "from": 2}]   # the blank record is dropped
    assert "measures" not in k2.fields and "thresholds" not in k2.fields           # all blank: left out
    assert out.unmapped.get("kpi.levels") == ["color"]                              # the picked columns count as read


# a catalog-shaped pull: records referenced by a string built from three columns, links in a nested table; and a
# state-shaped file whose dependencies are a list on the row
CATALOG = [
    {"kind": "Component", "metadata": {"namespace": "default", "name": "pay-api"},
     "spec": {"type": "service"}, "relations": [{"type": "dependsOn", "targetRef": "resource:default/pay-db"},
                                                {"type": "dependsOn", "targetRef": "component:default/auth"}]},
    {"kind": "Component", "metadata": {"namespace": "default", "name": "auth"}, "spec": {"type": "service"}, "relations": []},
]
RESOURCES = [{"kind": "Resource", "metadata": {"namespace": "default", "name": "pay-db"}, "spec": {"type": "database"}, "relations": []}]
STATE = {"format_version": "1.0", "values": {"root_module": {"resources": [
    {"address": "aws_instance.a", "type": "aws_instance", "values": {"id": "i-1"}, "depends_on": ["aws_subnet.s", "aws_security_group.g"]},
    {"address": "aws_subnet.s", "type": "aws_subnet", "values": {"id": "subnet-1"}},
    {"address": "aws_security_group.g", "type": "aws_security_group", "values": {"id": "sg-1"}},
]}}}
REF = "{kind|lower}:{metadata.namespace}/{metadata.name}"


def test_a_key_made_from_several_columns_names_the_record_as_its_references_do():
    import json
    fs = [("components.json", json.dumps(CATALOG).encode()), ("resources.json", json.dumps(RESOURCES).encode())]
    m = Mapping.model_validate({"source": "s", "dataset": "d", "schema_version": 1, "entities": [
        {"table": "components", "key": REF, "target": "Service/technical", "fields": [{"target": "name", "source": "metadata.name"}]},
        {"table": "resources", "key": REF, "target": "Service/platform", "fields": [{"target": "name", "source": "metadata.name"}]},
    ], "relationships": [
        {"table": "components.relations", "type": "DEPENDS_ON", "where": {"column": "type", "equals": "dependsOn"},
         "from": "{parent.kind|lower}:{parent.metadata.namespace}/{parent.metadata.name}", "to": "targetRef"},
    ]})
    r = run(m, fs)
    assert sorted(e.key for e in r.entities) == ["component:default/auth", "component:default/pay-api", "resource:default/pay-db"]
    assert sorted((x.from_key, x.to_key, x.to_target) for x in r.relationships) == [
        ("component:default/pay-api", "component:default/auth", "Service/technical"),
        ("component:default/pay-api", "resource:default/pay-db", "Service/platform")]
    assert r.rejects == [] and r.unmapped["components"] == ["spec.type"]      # the key's columns count as read


def test_an_end_column_holding_a_list_links_each_item():
    import json
    fs = [("state.json", json.dumps(STATE).encode())]
    m = Mapping.model_validate({"source": "s", "dataset": "d", "schema_version": 1, "entities": [
        {"table": "state.values.root_module.resources", "key": "address", "target": "Service/infrastructure",
         "fields": [{"target": "name", "source": "values.id"}]},
    ], "relationships": [
        {"table": "state.values.root_module.resources", "type": "DEPENDS_ON", "from": "address", "to": "depends_on"},
    ]})
    r = run(m, fs)
    assert len(r.entities) == 3
    assert sorted(x.to_key for x in r.relationships) == ["aws_security_group.g", "aws_subnet.s"]
    assert all(x.from_key == "aws_instance.a" and x.to_target == "Service/infrastructure" for x in r.relationships)
