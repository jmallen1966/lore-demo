"""An adapter run accounts for every file, record and field of a pull, and the load report names what it can't."""
import re

from lore.collection import adapters as A

FILES = {
    "groups.json": {"result": [
        {"id": "g1", "name": "Team A", "kind": "team", "lead": {"value": "u1"}, "stamp": "x"},
        {"id": "g2", "name": "Team B", "kind": "team", "lead": {"value": "u9"}, "stamp": "x"},
        {"id": "g3", "name": "Old", "kind": "archive", "lead": {"value": ""}, "stamp": "x"},
        {"id": "g4", "name": "Odd", "kind": "other", "lead": {"value": ""}, "stamp": "x"},
    ]},
    "people.json": [{"id": "u1", "name": "Ann", "state": "1", "teams": [{"id": "g1"}], "new_field": "?"},
                    {"id": "u2", "name": "Bo", "state": "3", "teams": [{"id": "g2"}], "new_field": "?"}],
    "rota-AB12CD3.json": {"rota": {"id": "r1", "name": "Rota", "levels": [{"after": 5, "who": [{"id": "u1"}]},
                                                                           {"after": 10, "who": [{"id": "u2"}]}]}},
    "rota-QWERTYU.json": {"rota": {"id": "r2", "name": "Rota 2", "levels": []}},
    "notes.json": {"result": []},
    "extra.json": {"result": []},
}

ADAPTER = """
source: test
namespace: t
ignored_files: [{file: notes.json, why: nothing in it}]
skip:
  - {source_file: groups.json, records: "result[]", when: [{field: kind, equals: archive}], why: archived}
entity_mappings:
  - entity_type: Contact
    source_file: groups.json
    records: "result[]"
    class_field: kind
    class_values: [team]
    external_id_field: id
    field_mappings: {name: name, kind: {value: team}}
    ignored_fields: [st*]
    relationship_mappings:
      - {rel_type: OWNED_BY, target_type: Contact, source_field: lead, target_id_field: value}
  - entity_type: Contact
    source_file: people.json
    records: "[]"
    external_id_field: id
    field_mappings: {name: name, kind: {value: person}, role: {from: state, map: {"1": active, "2": away}}}
    relationship_mappings:
      - {rel_type: BELONGS_TO, target_type: Contact, source_field: teams, target_id_field: id, is_array: true}
  - entity_type: Rule
    source_file: rota-*.json
    records: rota
    external_id_field: id
    field_mappings: {name: name, kind: {value: notify}, repeats: levels, time_zone: {from: $file, pattern: "rota-(\\\\w+)\\\\.json"}}
relationship_tables:
  - source_file: rota-*.json
    records: "rota.levels[].who[]"
    rel_type: NOTIFIES
    from_field: ^^.rota.id
    to_field: id
    to_entity_type: [Contact]
    properties: {step: "^.#", after_minutes: ^.after}
"""


def test_paths_reach_parents_positions_and_the_file():
    recs = A.records(FILES["rota-AB12CD3.json"], "rota.levels[].who[]", "rota-AB12CD3.json")
    assert [A.get(r, "id") for r in recs] == ["u1", "u2"]
    assert [A.get(r, "^.#") for r in recs] == [1, 2]
    assert A.get(recs[1], "^.after") == 10 and A.get(recs[0], "^^.rota.id") == "r1"
    assert A.get(recs[0], "$file") == "rota-AB12CD3.json"
    assert A.file_pattern("rota-QWERTYU.json") == "rota-*.json"
    assert not A.file_matches("rota-*.json", "rota-AB12CD3-extra.json")


def test_each_builds_a_list_of_only_the_parts_named():
    load = A.Load({}, FILES, "test")
    rec = A.records(FILES["rota-AB12CD3.json"], "rota", "rota-AB12CD3.json")[0]
    spec = {"each": "levels[]", "fields": {"after": "after", "first": "who[0].id", "rota": "^.id", "gone": "nope"}}
    assert load.value(rec, spec, "levels") == [{"after": 5, "first": "u1", "rota": "r1"},
                                                {"after": 10, "first": "u2", "rota": "r1"}]
    assert load.value(rec, {"each": "nope[]", "fields": {"a": "a"}}, "x") is None and load.errors == []


def test_all_joins_values_into_one_list_and_a_thing_with_no_kind_is_held_to_its_type_only():
    load = A.Load({}, FILES, "test")
    rec = A.records(FILES["rota-AB12CD3.json"], "rota", "rota-AB12CD3.json")[0]
    spec = {"all": [{"each": "id", "fields": {"level": {"value": "bottom"}}}, {"each": "levels[]", "fields": {"level": "#", "from": "after"}},
                    "nope"]}
    assert load.value(rec, spec, "x") == [{"level": "bottom"}, {"level": 1, "from": 5}, {"level": 2, "from": 10}]
    s = A.schema()
    assert A.expected("Service", None, s) == s["kinds_common"]["Service"] and "tier" in A.expected("Service", "business", s)


def test_a_link_takes_only_the_schema_s_properties_in_its_words():
    adapter = ADAPTER.replace("{rel_type: OWNED_BY, target_type: Contact, source_field: lead, target_id_field: value}",
                              "{rel_type: OWNED_BY, target_type: Contact, source_field: lead, target_id_field: value, "
                              "properties: {role: {value: lead}, strength: {value: always}}}")
    _, r = A.run(adapter, FILES, "test", None)
    assert "OWNED_BY: property 'strength' is not in the schema (it allows role)" in r["adapter_errors"]
    assert any(e.startswith("OWNED_BY: role 'lead' on ") and "accountable | support | manager" in e for e in r["adapter_errors"])
    assert r["needs_new_adapter"]


def test_every_record_is_mapped_skipped_or_failed_and_the_report_names_what_is_off():
    mapped, r = A.run(ADAPTER, FILES, "test")
    assert r["adapter_errors"] == []
    groups = {(g["source_file"], g["records"]): g for g in r["records"]}
    g = groups[("groups.json", "result[]")]
    assert (g["in"], g["mapped"], g["skipped"], g["failed"]) == (4, 2, {"archived": 1}, 1) and g["adds_up"]
    assert [f["reason"] for f in r["failed"]] == ["no rule in the adapter takes it"]
    assert r["files"] == {"new": ["extra.json"], "ignored": ["notes.json"]}
    assert [(f["source_file"], f["field"]) for f in r["fields"]["new"]] == [("people.json", "new_field")]
    assert r["values_not_in_map"][0]["values"] == {"3": 1}
    assert r["references"]["unresolved"]["Contact lead"]["count"] == 1          # u9 is not in the pull
    assert r["references"]["empty"] == {}                                    # g3 was skipped before its rule ran
    esc = [e for e in mapped["edges"] if e["type"] == "NOTIFIES"]
    assert [(e["from"], e["to"], e["properties"]) for e in esc] == [
        ("t:r1", "t:u1", {"step": 1, "after_minutes": 5}),
        ("t:r1", "t:u2", {"step": 2, "after_minutes": 10})]
    rota = next(n for n in mapped["nodes"] if n["id"] == "t:r2")
    assert rota["fields"]["time_zone"] == "QWERTYU"
    assert not r["ok"] and r["needs_new_adapter"]


def test_a_second_load_reports_what_went():
    first, _ = A.run(ADAPTER, FILES, "test")
    fewer = {**FILES, "people.json": FILES["people.json"][:1]}
    _, r = A.run(ADAPTER, fewer, "test", ("mapped-1", first))
    assert r["since_last"]["gone"] == {"count": 1, "records": ["Bo (Contact)"]}


def test_a_bad_adapter_is_a_report_not_a_crash():
    _, r = A.run("entity_mappings: [", FILES, "test")
    assert r["adapter_errors"] and r["needs_new_adapter"]
    _, r = A.run("entity_mappings: [{entity_type: Widget, source_file: people.json, records: '[]'}]", FILES, "test")
    assert any("Widget" in e for e in r["adapter_errors"])


def test_the_adapter_prompt_carries_no_words_from_the_test_incidents():
    from lore.engine import adapter_builder
    from tests.test_prompts import DEV_WORDS
    text = adapter_builder.prompt("")
    hits = [w for w in DEV_WORDS if re.search(rf"\b{re.escape(w)}" + ("" if w.islower() else r"\b"), text, re.I if w.islower() else 0)]
    assert hits == []
