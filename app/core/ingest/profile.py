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
MAX_VALUES_KEPT = 20     # a scalar column with at most this many distinct values, at least one repeating, keeps them
MAX_DEPTH = 4            # how far nested objects are flattened into dotted columns


class ColumnProfile(BaseModel):
    name: str
    kind: str                       # text, number, boolean, date, object, list, mixed
    filled: int                     # rows with a value
    distinct: int                   # distinct values among the filled rows (capped)
    max_length: int | None = None   # text: longest value
    keys: list[str] | None = None   # object: the keys seen, most common first
    item_kind: str | None = None    # list: the kind of its items
    values: dict[str, int] | None = None   # codes and categories: each value and its count, when kept (see above)


class TableProfile(BaseModel):
    name: str                       # the file's name, or <parent>.<column> for a list of records inside it
    file: str
    rows: int
    columns_with_values: int
    columns: list[ColumnProfile]    # columns with at least one value; empty in a summary
    empty_columns: list[str]        # columns with no value in any row
    parent: str | None = None       # the table this one was nested in, for a list of records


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
            lists = [v for v in data.values() if isinstance(v, list) and v and all(isinstance(x, dict) for x in v)]
            others = [v for v in data.values() if not (isinstance(v, list) and v and all(isinstance(x, dict) for x in v))]
            if len(lists) == 1 and all(not isinstance(v, (dict, list)) for v in others):
                return [_row(x) for x in lists[0]]       # an envelope: one list of records plus scalar metadata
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


def flatten(row: dict[str, Any], depth: int = MAX_DEPTH, prefix: str = "") -> dict[str, Any]:
    """Nested objects become dotted columns: {"a": {"b": 1}} -> {"a.b": 1}. Lists are left as they are."""
    out: dict[str, Any] = {}
    for k, v in row.items():
        name = f"{prefix}{k}"
        if isinstance(v, dict) and v and depth > 0:
            out.update(flatten(v, depth - 1, name + "."))
        else:
            out[name] = v
    return out


def record_lists(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """The columns whose values are lists of records, with all their items pooled: each is a nested table."""
    pooled: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        for k, v in r.items():
            if isinstance(v, list) and v and all(isinstance(x, dict) for x in v):
                pooled.setdefault(k, []).extend(v)
    return pooled


def profile_rows(rows: list[dict[str, Any]]) -> tuple[list[ColumnProfile], list[str]]:
    rows = [flatten(r) for r in rows]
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
        counts: Counter = Counter()           # scalar values, while there are few enough to keep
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
                if len(counts) <= MAX_VALUES_KEPT:
                    counts[key] += 1
            if len(distinct) < MAX_DISTINCT_TRACKED:
                distinct.add(key)
        if not filled:
            if not any(n.startswith(name + ".") for n in names):   # blank where other rows hold an object: not a column
                empty.append(name)
            continue
        kind = kinds.most_common(1)[0][0] if len(kinds) == 1 else "mixed"
        keep = (kind in ("text", "number", "boolean", "date") and 0 < len(distinct) <= MAX_VALUES_KEPT
                and len(distinct) < filled)       # few values that repeat: codes and categories, not names
        columns.append(ColumnProfile(
            name=name, kind=kind, filled=filled, distinct=len(distinct),
            max_length=max_length if kind == "text" else None,
            keys=[k for k, _ in keys.most_common()] if kind == "object" else None,
            item_kind=item_kinds.most_common(1)[0][0] if kind == "list" and item_kinds else None,
            values=dict(counts.most_common()) if keep else None))
    return columns, empty


def profile_table(name: str, file: str, rows: list[dict[str, Any]], parent: str | None = None,
                  depth: int = MAX_DEPTH) -> list[TableProfile]:
    """The table, followed by one nested table per column that holds lists of records."""
    columns, empty = profile_rows(rows)
    out = [TableProfile(name=name, file=file, rows=len(rows), columns_with_values=len(columns), columns=columns,
                        empty_columns=empty, parent=parent)]
    if depth > 0:
        for col, items in record_lists([flatten(r) for r in rows]).items():
            out += profile_table(f"{name}.{col}", file, items, parent=name, depth=depth - 1)
    return out


def profile_files(source: str, dataset: str, snapshot: str, files: list[tuple[str, bytes]]) -> Profile:
    tables, skipped = [], []
    for name, body in files:
        try:
            rows = read_rows(name, body)
        except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as e:
            skipped.append(Skipped(file=name, reason=str(e) or type(e).__name__))
            continue
        tables += profile_table(name.rsplit(".", 1)[0], name, rows)
    return Profile(source=source, dataset=dataset, snapshot=snapshot, tables=tables, skipped=skipped)
