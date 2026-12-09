import json

import pytest

from app.core.ingest.profile import profile_files, profile_rows, read_rows


def test_readers_give_the_same_rows_for_each_format():
    rows = [{"id": "1", "name": "a"}, {"id": "2", "name": "b"}]
    assert read_rows("t.json", json.dumps(rows).encode()) == rows
    assert read_rows("t.json", json.dumps({"result": rows}).encode()) == rows          # one wrapped list
    envelope = {"instance": "x.service-now.com", "pulled": "2026-12-08T10:00:00Z", "result": rows}
    assert read_rows("t.json", json.dumps(envelope).encode()) == rows                  # a list plus metadata
    assert read_rows("t.jsonl", b'{"id": "1", "name": "a"}\n{"id": "2", "name": "b"}\n') == rows
    assert read_rows("t.csv", b"id,name\n1,a\n2,b\n") == rows
    assert read_rows("doc.json", b'{"id": "1", "parts": [1, 2]}') == [{"id": "1", "parts": [1, 2]}]   # a document
    with pytest.raises(ValueError):
        read_rows("t.xml", b"<a/>")
    with pytest.raises(ValueError):
        read_rows("t.json", b"[1, 2]")


def test_column_kinds_counts_and_empties():
    rows = [
        {"id": "a1", "name": "Billing", "category": "Middleware", "cost": "12.5", "on": "true",
         "seen": "2024-06-11 03:24:55", "group": {"link": "http://x/sys_user_group/1", "value": "1"},
         "tags": ["x", "y"], "blank": "", "mixed": "text"},
        {"id": "a2", "name": "Ledger", "category": "Middleware", "cost": "3", "on": "false",
         "seen": "2024-06-12", "group": {"link": "http://x/sys_user_group/2", "value": "2"},
         "tags": [], "blank": None, "mixed": 7},
        {"id": "a3", "name": "Cards", "category": "", "cost": "", "on": "", "seen": "",
         "group": "", "tags": None, "blank": "", "mixed": None},
    ]
    columns, empty = profile_rows(rows)
    by = {c.name: c for c in columns}
    assert empty == ["blank"]
    assert by["id"].kind == "text" and by["id"].filled == 3 and by["id"].distinct == 3 and by["id"].max_length == 2
    assert by["category"].kind == "text" and by["category"].filled == 2 and by["category"].distinct == 1
    assert by["cost"].kind == "number" and by["on"].kind == "boolean" and by["seen"].kind == "date"
    assert "group" not in by and by["group.link"].kind == "text" and by["group.value"].distinct == 2   # flattened
    assert by["tags"].kind == "list" and by["tags"].item_kind == "text" and by["tags"].filled == 1
    assert by["mixed"].kind == "mixed"
    assert "Billing" not in json.dumps([c.model_dump() for c in columns])      # never values


def test_profile_files_skips_what_it_cannot_read():
    p = profile_files("s", "d", "snap", [("a.json", b'[{"x": 1}]'), ("notes.txt", b"hello"), ("bad.json", b"{")])
    assert [t.name for t in p.tables] == ["a"] and p.tables[0].rows == 1
    assert [s.file for s in p.skipped] == ["notes.txt", "bad.json"]


def test_nested_documents_flatten_and_record_lists_become_nested_tables():
    rows = [{"sys_id": "1", "name": "kafka", "attributes": {"category": "Middleware", "owner": {"name": "Noah", "id": "u1"}},
             "relations": [{"type": "Runs on", "target": {"name": "srv1", "id": "s1"}},
                           {"type": "Runs on", "target": {"name": "srv2", "id": "s2"}}]},
            {"sys_id": "2", "name": "ledger", "attributes": {"category": "", "owner": {"name": "", "id": ""}},
             "relations": []}]
    p = profile_files("s", "d", "snap", [("cmdb.json", json.dumps(rows).encode())])
    assert [(t.name, t.rows, t.parent) for t in p.tables] == [("cmdb", 2, None), ("cmdb.relations", 2, "cmdb")]
    top = {c.name: c for c in p.tables[0].columns}
    assert top["attributes.category"].filled == 1 and top["attributes.owner.name"].distinct == 1
    assert "attributes.owner.id" in top and "attributes" not in top
    assert top["relations"].kind == "list" and top["relations"].item_kind == "object" and top["relations"].filled == 1
    rel = {c.name: c for c in p.tables[1].columns}
    assert rel["type"].distinct == 1 and rel["target.id"].distinct == 2
    assert "Noah" not in p.model_dump_json() and "srv1" not in p.model_dump_json()


def test_a_column_with_few_repeating_values_keeps_them_and_a_column_of_names_does_not():
    rows = [{"id": f"r{i}", "name": f"Thing {i}", "status": "1" if i < 7 else "6", "tier": i % 3} for i in range(10)]
    by = {c.name: c for c in profile_rows(rows)[0]}
    assert by["status"].values == {"1": 7, "6": 3} and by["tier"].values == {"0": 4, "1": 3, "2": 3}
    assert by["id"].values is None and by["name"].values is None       # every value occurs once: not kept
    many = [{"code": str(i % 25)} for i in range(100)]                   # too many distinct to be a code set
    assert profile_rows(many)[0][0].values is None
