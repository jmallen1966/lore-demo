import json

import pytest

from app.core.ingest.profile import profile_files, profile_rows, read_rows


def test_readers_give_the_same_rows_for_each_format():
    rows = [{"id": "1", "name": "a"}, {"id": "2", "name": "b"}]
    assert read_rows("t.json", json.dumps(rows).encode()) == rows
    assert read_rows("t.json", json.dumps({"result": rows}).encode()) == rows          # one wrapped list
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
    assert by["group"].kind == "object" and by["group"].keys == ["link", "value"] and by["group"].distinct == 2
    assert by["tags"].kind == "list" and by["tags"].item_kind == "text" and by["tags"].filled == 1
    assert by["mixed"].kind == "mixed"
    assert "Billing" not in json.dumps([c.model_dump() for c in columns])      # never values


def test_profile_files_skips_what_it_cannot_read():
    p = profile_files("s", "d", "snap", [("a.json", b'[{"x": 1}]'), ("notes.txt", b"hello"), ("bad.json", b"{")])
    assert [t.name for t in p.tables] == ["a"] and p.tables[0].rows == 1
    assert [s.file for s in p.skipped] == ["notes.txt", "bad.json"]
