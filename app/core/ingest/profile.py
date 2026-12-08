"""The source profiler: what a snapshot's files contain, as counts and kinds. Never values.

Generic by design: it knows file formats (JSON rows, CSV, JSON lines), not products. A product's conventions,
such as what its reference cells look like, belong in its source template, not here.
"""
from __future__ import annotations

import csv
import io
import json
import re
from collections import Counter
from typing import Any

from pydantic import BaseModel

ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}([T ]\d{2}:\d{2}(:\d{2})?)?")
MAX_DISTINCT_TRACKED = 10_000


class ColumnProfile(BaseModel):
    name: str
    kind: str                       # text, number, boolean, date, object, list, mixed
    filled: int                     # rows with a value
    distinct: int                   # distinct values among the filled rows (capped)
    max_length: int | None = None   # text: longest value
    keys: list[str] | None = None   # object: the keys seen, most common first
    item_kind: str | None = None    # list: the kind of its items


class TableProfile(BaseModel):
    name: str
    file: str
    rows: int
    columns_with_values: int
    columns: list[ColumnProfile]    # columns with at least one value; empty in a summary
    empty_columns: list[str]        # columns with no value in any row


class Skipped(BaseModel):
    file: str
    reason: str


class Profile(BaseModel):
    source: str
    dataset: str
    snapshot: str
    tables: list[TableProfile]
    skipped: list[Skipped]


def read_rows(name: str, body: bytes) -> list[dict[str, Any]]:
    """The file as rows with named columns. Raises ValueError with a reason when it cannot be read that way."""
    lower = name.lower()
    if lower.endswith(".csv"):
        rows = list(csv.DictReader(io.StringIO(body.decode("utf-8-sig"))))
        return [dict(r) for r in rows]
    if lower.endswith((".jsonl", ".ndjson")):
        return [_row(json.loads(line)) for line in body.decode("utf-8").splitlines() if line.strip()]
    if lower.endswith(".json"):
        data = json.loads(body)
        if isinstance(data, list):
            return [_row(x) for x in data]
        if isinstance(data, dict):
            lists = [v for v in data.values() if isinstance(v, list) and all(isinstance(x, dict) for x in v)]
            if len(lists) == 1 and len(data) == 1:
                return [_row(x) for x in lists[0]]       # one wrapped list, such as {"result": [...]}
            return [data]                               # one document is one row
        raise ValueError("JSON is not a list of records or a document")
    raise ValueError("unsupported file type")


def _row(x: Any) -> dict[str, Any]:
    if not isinstance(x, dict):
        raise ValueError("a record is not an object")
    return x


def _kind(v: Any) -> str | None:
    if v is None or v == "" or v == []:
        return None
    if isinstance(v, bool):
        return "boolean"
    if isinstance(v, (int, float)):
        return "number"
    if isinstance(v, dict):
        return "object"
    if isinstance(v, list):
        return "list"
    s = str(v)
    if s.lower() in ("true", "false"):
        return "boolean"
    if ISO_DATE.match(s):
        return "date"
    try:
        float(s)
        return "number"
    except ValueError:
        return "text"


def profile_rows(rows: list[dict[str, Any]]) -> tuple[list[ColumnProfile], list[str]]:
    names: list[str] = []
    for r in rows:
        for k in r:
            if k not in names:
                names.append(k)
    columns, empty = [], []
    for name in names:
        kinds: Counter = Counter()
        distinct: set = set()
        keys: Counter = Counter()
        item_kinds: Counter = Counter()
        filled = max_length = 0
        for r in rows:
            v = r.get(name)
            k = _kind(v)
            if k is None:
                continue
            filled += 1
            kinds[k] += 1
            if k == "object":
                keys.update(v.keys())
                key = json.dumps(v, sort_keys=True, default=str)
            elif k == "list":
                item_kinds.update(_kind(x) or "empty" for x in v)
                key = json.dumps(v, sort_keys=True, default=str)
            else:
                key = str(v)
                if k == "text":
                    max_length = max(max_length, len(key))
            if len(distinct) < MAX_DISTINCT_TRACKED:
                distinct.add(key)
        if not filled:
            empty.append(name)
            continue
        kind = kinds.most_common(1)[0][0] if len(kinds) == 1 else "mixed"
        columns.append(ColumnProfile(
            name=name, kind=kind, filled=filled, distinct=len(distinct),
            max_length=max_length if kind == "text" else None,
            keys=[k for k, _ in keys.most_common()] if kind == "object" else None,
            item_kind=item_kinds.most_common(1)[0][0] if kind == "list" and item_kinds else None))
    return columns, empty


def profile_files(source: str, dataset: str, snapshot: str, files: list[tuple[str, bytes]]) -> Profile:
    tables, skipped = [], []
    for name, body in files:
        try:
            rows = read_rows(name, body)
        except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as e:
            skipped.append(Skipped(file=name, reason=str(e) or type(e).__name__))
            continue
        columns, empty = profile_rows(rows)
        tables.append(TableProfile(name=name.rsplit(".", 1)[0], file=name, rows=len(rows),
                                   columns_with_values=len(columns), columns=columns, empty_columns=empty))
    return Profile(source=source, dataset=dataset, snapshot=snapshot, tables=tables, skipped=skipped)
