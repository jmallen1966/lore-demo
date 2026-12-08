"""Adapters: the mapping from one source's shape to the estate schema (prompts/estate/schema.yaml), run by code on
every pull. The AI writes and revises them (engine/adapter_builder.py); code only runs them and checks each load.
See the process note, "Adapters".

In the lake:
  adapters/<source>/adapter-<UTC>.yaml              each version a new file; the newest is the one in use
  <source's folder>/<kind>-<UTC>/<file>.json         a pull, as the API sent it (collection/estate.py)
  <source's folder>/mapped-<UTC>/mapped.json         the pull mapped by the adapter: nodes and edges
                                 load-report.json    the checks on that load
                                 adapter.yaml        a copy of the adapter it ran

The adapter format is enterprise intelligence's (its adapters/FORMAT.md), extended for pulls of many files, nested
records and the checks. It is written out for the model in prompts/estate/adapter.md; this module is its reader.

A path names a value in a record: dots go into objects ("owned_by.value"), "x[]" takes every item of a list, "x[2]"
one item; "^." starts from the record's parent (the item of the list above it), "^^." from its grandparent; "#" is
the record's position in its list, from 1; "$file" is the file's name.
"""
from __future__ import annotations

import fnmatch
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from ..storage import lake

SCHEMA = Path(__file__).resolve().parents[1] / "prompts" / "estate" / "schema.yaml"

# Each source: its folder in the lake and the name its pulls go by (collection/estate.py writes them).
SOURCES = {
    "servicenow_cmdb": ("sources/servicenow/cmdb", "cmdb"),
    "itsi": ("sources/itsi/services", "services"),
    "workday": ("sources/workday/workers", "workers"),
    "pagerduty": ("sources/pagerduty/oncall", "oncall"),
}
FEEDS = {"servicenow_cmdb": "cmdb", "itsi": "itsi", "workday": "workday", "pagerduty": "pagerduty"}   # estate.py's names
LABELS = {"servicenow_cmdb": "ServiceNow CMDB", "itsi": "Splunk ITSI", "workday": "Workday", "pagerduty": "PagerDuty"}
ONBOARDED = "sources/onboarded"   # a source added on the Onboarding tab: its pulls are the files a person gave


def add_source(source: str, label: str) -> None:
    """A source added on the Onboarding tab (engine/onboarding.py), its pulls under sources/onboarded/<source>/."""
    SOURCES.setdefault(source, (f"{ONBOARDED}/{source}", "pull"))
    LABELS.setdefault(source, label)


STAMP = re.compile(r"\d{8}T\d{6}Z")
MOVED = 0.25        # a count or fill rate that moves by more than this since the last load is reported
SHOWN = 10          # names listed per finding; the count is always given


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


# --- the schema ------------------------------------------------------------------------------------------------------

def schema() -> dict:
    """Node types and edge types. nodes: each type's fields, those of every kind included; kinds: each kind's fields,
    the type's own included."""
    s = yaml.safe_load(SCHEMA.read_text())
    types = s["entity_types"]
    own = {t: list(d.get("expected_fields") or []) for t, d in types.items()}
    kinds = {t: {k: own[t] + [f for f in (fs or []) if f not in own[t]] for k, fs in (d.get("kinds") or {}).items()}
             for t, d in types.items()}
    return {"nodes": {t: list(dict.fromkeys(own[t] + [f for fs in kinds[t].values() for f in fs])) for t in types},
            "kinds": kinds, "kinds_common": own, "edges": list(s["relationship_types"]),
            "edge_props": {t: list(ps or {}) for t, ps in (s.get("relationship_properties") or {}).items()},
            # a property written "a | b | c" takes only those words
            "edge_words": {(t, p): [w.strip() for w in str(d).split("|")] for t, ps in (s.get("relationship_properties") or {}).items()
                           for p, d in (ps or {}).items() if "|" in str(d)}}


def expected(t: str, kind: Any = None, s: dict | None = None) -> list[str]:
    """The fields a thing of this type (and kind, when the type has kinds) is expected to have."""
    s = s or schema()
    ks = s["kinds"].get(t) or {}
    if not ks:
        return s["nodes"].get(t, [])
    return ks.get(kind) or s["kinds_common"][t]   # no kind known: only what every kind has


# --- the lake --------------------------------------------------------------------------------------------------------

def _stamps(prefix: str) -> list[str]:
    """The stamps of the folders `<prefix>-<UTC>/` in the lake, oldest first."""
    found = set()
    for k in lake.keys(prefix + "-"):
        m = STAMP.match(k[len(prefix) + 1:])
        if m:
            found.add(m.group(0))
    return sorted(found)


def pulls(source: str) -> list[str]:
    base, kind = SOURCES[source]
    return _stamps(f"{base}/{kind}")


def pull_files(source: str, stamp: str) -> dict[str, Any]:
    """One pull: each file's name and its body, parsed."""
    base, kind = SOURCES[source]
    folder = f"{base}/{kind}-{stamp}/"
    return {k[len(folder):]: json.loads(lake.get(k)) for k in sorted(lake.keys(folder)) if k.endswith(".json")}


def adapter_versions(source: str) -> list[str]:
    folder = f"adapters/{source}/"
    return sorted(k[len(folder):] for k in lake.keys(folder) if k.endswith(".yaml"))


def latest_adapter(source: str) -> tuple[str, str] | None:
    """The adapter in use, the newest: its file name and its text."""
    v = adapter_versions(source)
    return (v[-1], lake.get(f"adapters/{source}/{v[-1]}")) if v else None


def save_adapter(source: str, text: str, stamp: str | None = None) -> str:
    name = f"adapter-{stamp or now()}.yaml"
    lake.put(f"adapters/{source}/{name}", text)
    return name


def decide(source: str, adapter: str, decision: str, by: str | None = None) -> str:
    """A person's decision on an adapter version (approved | rejected), and who made it, kept beside it as its own
    file, named by time."""
    if decision not in ("approved", "rejected"):
        raise ValueError("decision must be approved or rejected")
    if adapter not in adapter_versions(source):
        raise ValueError(f"{source} has no adapter {adapter}")
    stamp = now()
    lake.put(f"adapters/{source}/decision-{stamp}.json", json.dumps({"adapter": adapter, "decision": decision,
                                                                        "by": by, "when": stamp}))
    return stamp


def decisions(source: str) -> dict[str, str]:
    """Each adapter version's decision, the latest winning; a version not in it is still proposed."""
    out = {}
    folder = f"adapters/{source}/"
    for k in sorted(k for k in lake.keys(folder) if k[len(folder):].startswith("decision-")):
        d = json.loads(lake.get(k))
        out[d["adapter"]] = d["decision"]
    return out


def loads(source: str) -> list[str]:
    base, _ = SOURCES[source]
    return _stamps(f"{base}/mapped")


def last_mapped(source: str) -> tuple[str, dict] | None:
    base, _ = SOURCES[source]
    done = loads(source)
    if not done:
        return None
    return f"mapped-{done[-1]}", json.loads(lake.get(f"{base}/mapped-{done[-1]}/mapped.json"))


def save_load(source: str, mapped: dict, report: dict, adapter_text: str, stamp: str) -> str:
    base, _ = SOURCES[source]
    folder = f"{base}/mapped-{stamp}"
    lake.put(f"{folder}/mapped.json", json.dumps(mapped, indent=1))
    lake.put(f"{folder}/load-report.json", json.dumps(report, indent=1))
    lake.put(f"{folder}/adapter.yaml", adapter_text)
    return folder


# --- paths -----------------------------------------------------------------------------------------------------------

def file_pattern(name: str) -> str:
    """A file's name with the ids in it as *: one adapter rule reads every file of the same kind
    (e.g. a file per item, named by the item's id)."""
    return re.sub(r"(?<![A-Za-z0-9])(?:[A-Z0-9]{5,}|[0-9a-f]{8,}|\d+)(?![A-Za-z0-9])", "*", name)


def file_matches(rule: str, name: str) -> bool:
    """A rule's source_file names the file, or is its pattern: * stands for one id (letters and digits only)."""
    if rule == name:
        return True
    return "*" in rule and re.fullmatch(re.escape(rule).replace(r"\*", "[A-Za-z0-9]+"), name) is not None


class BadPath(ValueError):
    """A rule names a value in a way the format doesn't allow; reported as a problem in the adapter."""


class Record:
    """One record: the object, its file, where it is in the file, and the chain of list items above it."""
    __slots__ = ("obj", "file", "at", "chain", "file_pattern")

    def __init__(self, obj: Any, file: str, at: str, chain: list[tuple[Any, int]]):
        self.obj, self.file, self.at, self.chain = obj, file, at, chain
        self.file_pattern = file


def records(doc: Any, path: str, file: str) -> list[Record]:
    """The records a `records` path names in a file: "result[]" the items of a key's list, "[]" the items of a
    file that is a list, "[].kpis[]" the items of a list in each item, "schedule" one object."""
    states = [([(doc, 0)], doc, "")]
    segs = [s for s in path.split(".") if s] if path else []
    for seg in segs:
        nxt = []
        for chain, cur, at in states:
            key, many = (seg[:-2], True) if seg.endswith("[]") else (seg, False)
            val = (cur.get(key) if isinstance(cur, dict) else None) if key else cur
            if many:
                for i, item in enumerate(val if isinstance(val, list) else []):
                    nxt.append((chain + [(item, i + 1)], item, f"{at}{'.' if at and key else ''}{key}[{i}]"))
            elif val is not None:
                nxt.append((chain, val, f"{at}{'.' if at else ''}{key}"))
        states = nxt
    out = []
    for chain, cur, at in states:
        if chain[-1][0] is not cur:
            chain = chain + [(cur, 1)]
        out.append(Record(cur, file, at or "(the file)", chain))
    return out


def get(rec: Record, path: str) -> Any:
    """The value a path names in a record (see the module's note), or None."""
    if not isinstance(path, str):
        raise BadPath(f"a path must be text, not {json.dumps(path, default=str)[:80]}")
    if path == "$file":
        return rec.file
    up = len(path) - len(path.lstrip("^"))
    rest = path[up:].lstrip(".")
    if up >= len(rec.chain):
        return None
    obj, pos = rec.chain[-1 - up]
    if rest == "#":
        return pos
    vals, many = [obj], False
    for seg in [s for s in rest.split(".") if s]:
        m = re.fullmatch(r"([^\[\]]*)(?:\[(\d*)\])?", seg)
        key, idx = m.group(1), m.group(2)
        nxt = []
        for v in vals:
            if key:
                v = v.get(key) if isinstance(v, dict) else None
            if idx is None:
                nxt.append(v)
            elif idx == "":
                many = True
                nxt.extend(v if isinstance(v, list) else [])
            else:
                nxt.append(v[int(idx)] if isinstance(v, list) and int(idx) < len(v) else None)
        vals = nxt
    return vals if many else vals[0] if vals else None


def empty(v: Any) -> bool:
    return v is None or v == "" or v == [] or v == {}


def _paths(spec: Any) -> list[str]:
    """The record paths a value spec reads."""
    if isinstance(spec, str):
        return [spec]
    if isinstance(spec, dict) and "from" in spec:
        return [spec["from"]]
    if isinstance(spec, dict) and "each" in spec:
        return [spec["each"]]
    if isinstance(spec, dict) and isinstance(spec.get("all"), list):
        return [p for x in spec["all"] for p in _paths(x)]
    return []


def _first_key(path: str) -> str | None:
    """The record's own field a path starts from (None for a parent's field, a position or the file name)."""
    if not isinstance(path, str) or path.startswith(("^", "$", "#")):
        return None
    return re.split(r"[.\[]", path, maxsplit=1)[0] or None


# --- one load --------------------------------------------------------------------------------------------------------

class Load:
    """One run of an adapter over one pull: the mapped nodes and edges, and what the checks found."""

    def __init__(self, adapter: dict, files: dict[str, Any], source: str):
        self.a, self.files, self.source = adapter, files, source
        self.ns = adapter.get("namespace") or adapter.get("source_namespace") or source
        self.schema = schema()
        self.nodes: dict[str, dict] = {}
        self.edges: list[dict] = []
        self.errors: list[str] = []
        self.failed: list[dict] = []
        self.groups: dict[tuple[str, str], dict] = {}
        self.unmapped: dict[tuple, Counter] = defaultdict(Counter)
        self.empty_refs: Counter = Counter()
        self.new_files: list[str] = []
        self.ignored_files: list[str] = []
        self.unresolved: dict[str, list] = defaultdict(list)
        self.wrong_type: dict[str, list] = defaultdict(list)
        self.by_name: Counter = Counter()

    # value specs: "path" | {from: path, map: {...}, default, pattern} | {value: constant} | {each: path, fields: {...}}
    #              | {all: [spec, ...]}
    def value(self, rec: Record, spec: Any, where: str) -> Any:
        if isinstance(spec, str):
            return get(rec, spec)
        if not isinstance(spec, dict):
            self.errors.append(f"{where}: a value must be a path or {{from, map, pattern, default}} or {{value}} or {{each, fields}}")
            return None
        if "value" in spec:
            return spec["value"]
        if "all" in spec:    # one list joined from several values, in order
            if not isinstance(spec["all"], list):
                self.errors.append(f"{where}: all needs a list of values")
                return None
            out = []
            for i, x in enumerate(spec["all"]):
                v = self.value(rec, x, f"{where}[{i}]")
                out += v if isinstance(v, list) else [] if empty(v) else [v]
            return out or spec.get("default")
        if "each" in spec:   # a list built from a nested list, each entry only the parts named
            items = get(rec, spec["each"])
            items = items if isinstance(items, list) else [] if items is None else [items]
            if not isinstance(spec.get("fields"), dict):
                self.errors.append(f"{where}: each needs fields: {{<name>: <value>}}")
                return None
            out = []
            for i, item in enumerate(items):
                sub = Record(item, rec.file, f"{rec.at}.{spec['each']}[{i}]", rec.chain + [(item, i + 1)])
                sub.file_pattern = rec.file_pattern
                e = {k: self.value(sub, s, f"{where}.{k}") for k, s in spec["fields"].items()}
                e = {k: v for k, v in e.items() if not empty(v)}
                if e:
                    out.append(e)
            return out or spec.get("default")
        v = get(rec, spec.get("from", ""))
        if empty(v):
            return spec.get("default")
        if spec.get("pattern"):
            m = re.search(spec["pattern"], str(v))
            v = (m.group(1) if m.groups() else m.group(0)) if m else None
        if "map" in spec and v is not None:
            table = {str(k): x for k, x in (spec["map"] or {}).items()}

            def one(x):
                if str(x) in table:
                    return table[str(x)]
                self.unmapped[(rec.file_pattern, spec.get("from"), where)][str(x)] += 1
                return None
            v = [one(x) for x in v] if isinstance(v, list) else one(v)
        return v

    def holds(self, rec: Record, conds: Any) -> bool:
        for c in conds or []:
            v = get(rec, c.get("field", ""))
            if "equals" in c and str(v) != str(c["equals"]):
                return False
            if "in" in c and str(v) not in {str(x) for x in c["in"]}:
                return False
            if "not_in" in c and str(v) in {str(x) for x in c["not_in"]}:
                return False
            if "empty" in c and empty(v) != bool(c["empty"]):
                return False
        return True

    def conds(self, rule: dict) -> list:
        out = list(rule.get("when") or [])
        if rule.get("class_field"):
            out.append({"field": rule["class_field"], "in": rule.get("class_values") or []})
        return out

    def label(self, rec: Record, mapping: dict | None = None) -> str:
        name = None
        if mapping and (mapping.get("field_mappings") or {}).get("name"):
            try:
                name = self.value(rec, mapping["field_mappings"]["name"], "label")
            except BadPath:
                name = None
        if empty(name) and isinstance(rec.obj, dict):
            for k in ("name", "title", "descriptor", "summary", "display_name"):
                if not empty(rec.obj.get(k)):
                    name = rec.obj[k]
                    break
        return f"{name} ({rec.file} {rec.at})" if not empty(name) else f"{rec.file} {rec.at}"

    def ref(self, value: Any, match: str, types: Any) -> Any:
        if match == "name":
            return {"name": str(value), "type": types}
        return f"{self.ns}:{value}"

    # ---

    def run(self) -> None:
        a = self.a
        ems = a.get("entity_mappings") or []
        rts = a.get("relationship_tables") or []
        skips = a.get("skip") or []
        if not isinstance(ems, list) or not isinstance(rts, list) or not isinstance(skips, list):
            self.errors.append("entity_mappings, relationship_tables and skip must be lists")
            return
        def props_check(r: dict) -> None:   # a link takes only the properties the schema names for its type
            rel = r.get("rel_type")
            types = [rel] if isinstance(rel, str) else list(((rel or {}).get("map") or {}).values()) if isinstance(rel, dict) else []
            allowed = {p for t in types for p in self.schema["edge_props"].get(t, [])}
            for k in (r.get("properties") or {}):
                if k not in allowed:
                    self.errors.append(f"{'/'.join(map(str, types)) or rel}: property {k!r} is not in the schema"
                                       + (f" (it allows {', '.join(sorted(allowed))})" if allowed else " (it allows none)"))
        for m in ems:
            if m.get("entity_type") not in self.schema["nodes"]:
                self.errors.append(f"entity_type {m.get('entity_type')!r} is not in the schema")
            for r in m.get("relationship_mappings") or []:
                if r.get("rel_type") not in self.schema["edges"]:
                    self.errors.append(f"rel_type {r.get('rel_type')!r} is not in the schema")
                props_check(r)
        for r in rts:
            if r.get("rel_type") not in self.schema["edges"]:
                self.errors.append(f"rel_type {r.get('rel_type')!r} is not in the schema")
            props_check(r)

        rules = [("entity", m) for m in ems] + [("table", r) for r in rts] + [("skip", s) for s in skips]
        by_group: dict[tuple[str, str], list] = defaultdict(list)
        for kind, r in rules:
            if not r.get("source_file"):
                self.errors.append(f"a {kind} rule has no source_file")
                continue
            by_group[(r["source_file"], r.get("records", ""))].append((kind, r))

        # which files each rule reads; a file nothing reads or ignores is new
        ignored = [i["file"] if isinstance(i, dict) else i for i in a.get("ignored_files") or []]
        file_groups: dict[str, list[tuple[str, str]]] = defaultdict(list)
        for f in self.files:
            hit = [g for g in by_group if file_matches(g[0], f)]
            for g in hit:
                file_groups[f].append(g)
            if not hit:
                (self.ignored_files if any(file_matches(i, f) for i in ignored) else self.new_files).append(f)

        for g, rs in by_group.items():
            self.group(g, rs, [f for f, gs in file_groups.items() if g in gs])
        self.check_references()

    def group(self, g: tuple[str, str], rules: list, files: list[str]) -> None:
        source_file, path = g
        stats = {"source_file": source_file, "records": path, "files": len(files), "in": 0, "mapped": 0,
                 "skipped": Counter(), "failed": 0}
        self.groups[g] = stats
        seen_fields: dict[str, Any] = {}
        used, ignore = set(), []
        for kind, r in rules:
            for c in self.conds(r):
                used.add(_first_key(c.get("field", "")))
            ignore += r.get("ignored_fields") or []
            if kind == "entity":
                used.add(_first_key(r.get("external_id_field", "")))
                for spec in (r.get("field_mappings") or {}).values():
                    used.update(_first_key(p) for p in _paths(spec))
                for rm in r.get("relationship_mappings") or []:
                    used.add(_first_key(rm.get("source_field", "")))
                    for spec in (rm.get("properties") or {}).values():
                        used.update(_first_key(p) for p in _paths(spec))
            elif kind == "table":
                for k in ("from_field", "to_field"):
                    used.add(_first_key(r.get(k, "")))
                for spec in (r.get("properties") or {}).values():
                    used.update(_first_key(p) for p in _paths(spec))

        for f in files:
            for rec in records(self.files[f], path, f):
                rec.file_pattern = source_file
                stats["in"] += 1
                if isinstance(rec.obj, dict):
                    for k, v in rec.obj.items():
                        if k not in seen_fields or empty(seen_fields[k]):
                            seen_fields[k] = v
                try:
                    outcome = self.record(rec, rules)
                except BadPath as e:
                    if str(e) not in self.errors:
                        self.errors.append(str(e))
                    outcome = ("failed", f"the adapter names a value wrongly: {e}", self.label(rec))
                if outcome[0] == "skipped":
                    stats["skipped"][outcome[1]] += 1
                elif outcome[0] == "mapped":
                    stats["mapped"] += 1
                else:
                    stats["failed"] += 1
                    self.failed.append({"record": outcome[2], "reason": outcome[1]})
        stats["adds_up"] = stats["in"] == stats["mapped"] + sum(stats["skipped"].values()) + stats["failed"]
        stats["skipped"] = dict(stats["skipped"])
        stats["fields"] = {"mapped": sorted(k for k in seen_fields if k in used),
                           "ignored": sorted(k for k in seen_fields if k not in used
                                             and any(fnmatch.fnmatchcase(k, p) for p in ignore)),
                           "new": {k: _example(v) for k, v in sorted(seen_fields.items()) if k not in used
                                   and not any(fnmatch.fnmatchcase(k, p) for p in ignore)}}

    def record(self, rec: Record, rules: list) -> tuple:
        """One record through its file's rules: ("skipped", why) | ("mapped",) | ("failed", reason, label)."""
        for kind, r in rules:
            if kind == "skip" and self.holds(rec, self.conds(r)):
                return ("skipped", r.get("why") or "(no reason given)")
        claim = [(k, r) for k, r in rules if k != "skip" and self.holds(rec, self.conds(r))]
        ents = [r for k, r in claim if k == "entity"]
        if not claim:
            return ("failed", "no rule in the adapter takes it", self.label(rec))
        if len(ents) > 1:
            return ("failed", f"two entity mappings take it ({', '.join(e['entity_type'] for e in ents)})",
                    self.label(rec))
        reasons = []
        done = False
        for kind, r in claim:
            why = self.entity(rec, r) if kind == "entity" else self.table(rec, r)
            if why:
                reasons.append(why)
            else:
                done = True
        if reasons:
            return ("failed", "; ".join(reasons), self.label(rec, ents[0] if ents else None))
        return ("mapped",) if done else ("failed", "nothing made", self.label(rec))

    def entity(self, rec: Record, m: dict) -> str | None:
        t = m["entity_type"]
        ext = self.value(rec, m.get("external_id_field", ""), f"{t}.external_id")
        if empty(ext):
            return f"no id in {m.get('external_id_field')!r}"
        fields = {}
        for f, spec in (m.get("field_mappings") or {}).items():
            v = self.value(rec, spec, f"{t}.{f}")
            if not empty(v):
                fields[f] = v
        if empty(fields.get("name")):
            return "no name"
        nid = f"{self.ns}:{ext}"
        if nid in self.nodes:
            return f"the id {ext} is taken by {self.nodes[nid]['name']!r} ({self.nodes[nid]['from']})"
        self.nodes[nid] = {"type": t, "id": nid, "external_id": str(ext), "name": fields.pop("name"),
                           "fields": fields, "from": f"{rec.file} {rec.at}"}
        for rm in m.get("relationship_mappings") or []:
            raw = get(rec, rm.get("source_field", ""))
            items = (raw if isinstance(raw, list) else [raw]) if rm.get("is_array") else [raw]
            for item in items:
                key = rm.get("target_name_field") if rm.get("match") == "name" else rm.get("target_id_field")
                v = (item.get(key) if isinstance(item, dict) else None) if key else item
                if empty(v):
                    self.empty_refs[(t, rm.get("rel_type"), rm.get("source_field"))] += 1
                    continue
                other = self.ref(v, rm.get("match", "id"), rm.get("target_type"))
                ends = (other, nid) if rm.get("reverse") else (nid, other)
                props = {k: self.value(rec, s, f"{rm.get('rel_type')}.{k}") for k, s in (rm.get("properties") or {}).items()}
                self.edges.append({"type": rm.get("rel_type"), "from": ends[0], "to": ends[1],
                                   "to_type": rm.get("target_type") if not rm.get("reverse") else t,
                                   "from_type": t if not rm.get("reverse") else rm.get("target_type"),
                                   "properties": {k: v for k, v in props.items() if not empty(v)},
                                   "record": f"{rec.file} {rec.at}", "rule": f"{t} {rm.get('source_field')}"})
        return None

    def table(self, rec: Record, r: dict) -> str | None:
        rel = r.get("rel_type")
        if isinstance(rel, dict):
            rel = self.value(rec, rel, "rel_type")
            if empty(rel):
                return "its relationship type is not in the adapter's map"
        f = self.value(rec, r.get("from_field", ""), f"{rel}.from")
        t = self.value(rec, r.get("to_field", ""), f"{rel}.to")
        if empty(f) or empty(t):
            return f"no {'from' if empty(f) else 'to'} end for {rel}"
        fs, ts = (f if isinstance(f, list) else [f]), (t if isinstance(t, list) else [t])
        props = {k: self.value(rec, s, f"{rel}.{k}") for k, s in (r.get("properties") or {}).items()}
        for a in fs:
            for b in ts:
                ends = [self.ref(a, r.get("from_match", "id"), r.get("from_entity_type")),
                        self.ref(b, r.get("to_match", "id"), r.get("to_entity_type"))]
                types = [r.get("from_entity_type"), r.get("to_entity_type")]
                if r.get("reverse"):
                    ends.reverse()
                    types.reverse()
                self.edges.append({"type": rel, "from": ends[0], "to": ends[1], "from_type": types[0],
                                   "to_type": types[1], "properties": {k: v for k, v in props.items() if not empty(v)},
                                   "record": f"{rec.file} {rec.at}", "rule": f"{rec.file_pattern} {rel}"})
        return None

    def check_references(self) -> None:
        for e in self.edges:
            for end, want in (("from", e.get("from_type")), ("to", e.get("to_type"))):
                v = e[end]
                if isinstance(v, dict):
                    self.by_name[e["type"]] += 1
                    continue
                n = self.nodes.get(v)
                if n is None:
                    self.unresolved[e["rule"]].append(f"{v} ({e['record']})")
                elif want and n["type"] not in (want if isinstance(want, list) else [want]):
                    self.wrong_type[e["rule"]].append(f"{n['name']} is a {n['type']}, not {want} ({e['record']})")

    # --- the outputs ---

    def mapped(self) -> dict:
        edges = [{k: v for k, v in e.items() if k not in ("from_type", "to_type", "rule") and not (k == "properties" and not v)}
                 for e in self.edges]
        for e, src in zip(edges, self.edges):
            for end in ("from", "to"):
                if isinstance(src[end], dict):
                    e[end] = src[end]
        return {"source": self.source, "namespace": self.ns, "nodes": list(self.nodes.values()), "edges": edges}

    def report(self, previous: tuple[str, dict] | None) -> dict:
        node_types = Counter(n["type"] for n in self.nodes.values())
        missing, not_mapped = {}, {}
        mapped_fields = defaultdict(set)
        for m in self.a.get("entity_mappings") or []:
            mapped_fields[m.get("entity_type")].update(f for f in (m.get("field_mappings") or {}) if f != "name")
        for t in node_types:
            want = [f for f in self.schema["nodes"].get(t, []) if f != "name"]
            not_mapped[t] = [f for f in want if f not in mapped_fields[t]]
            for f in want:
                if f not in mapped_fields[t]:
                    continue
                lacking = [n["name"] for n in self.nodes.values() if n["type"] == t and empty(n["fields"].get(f))
                           and f in expected(t, n["fields"].get("kind"), self.schema)]
                if lacking:
                    missing.setdefault(t, {})[f] = {"count": len(lacking), "of": node_types[t], "records": lacking[:SHOWN]}
        groups = list(self.groups.values())
        new_fields = [{"source_file": g["source_file"], "records": g["records"], "field": k, "example": v}
                      for g in groups for k, v in g["fields"]["new"].items()]
        unmapped = [{"source_file": k[0], "field": k[1], "rule": k[2], "values": dict(c)} for k, c in self.unmapped.items()]
        refs = {"unresolved": {r: {"count": len(v), "examples": v[:SHOWN]} for r, v in self.unresolved.items()},
                "wrong_type": {r: {"count": len(v), "examples": v[:SHOWN]} for r, v in self.wrong_type.items()},
                "by_name_resolved_later": dict(self.by_name),
                "empty": {f"{t} {rel} {fld}": n for (t, rel, fld), n in self.empty_refs.items()}}
        since = self.since_last(previous)
        bad_words = Counter()
        for e in self.edges:
            for k, v in (e.get("properties") or {}).items():
                words = self.schema["edge_words"].get((e["type"], k))
                if words and str(v) not in words:
                    bad_words[(e["type"], k, str(v), " | ".join(words))] += 1
        for (t, k, v, ws), n in sorted(bad_words.items()):
            self.errors.append(f"{t}: {k} {v!r} on {n} links is not one of the schema's words ({ws})")
        why = []
        if self.errors:
            why.append(f"{len(self.errors)} problems in the adapter itself")
        if self.failed:
            why.append(f"{len(self.failed)} records the adapter could not map")
        if not all(g["adds_up"] for g in groups):
            why.append("records in do not add up to mapped + skipped + failed")
        if self.new_files:
            why.append(f"{len(self.new_files)} files no rule reads")
        if new_fields:
            why.append(f"{len(new_fields)} fields neither mapped nor ignored")
        if unmapped:
            why.append(f"{len(unmapped)} fields with values not in the adapter's map")
        if self.unresolved:
            why.append(f"{sum(len(v) for v in self.unresolved.values())} references that do not resolve")
        if self.wrong_type:
            why.append(f"{sum(len(v) for v in self.wrong_type.values())} references to the wrong type")
        return {
            "source": self.source,
            "ok": not self.errors and not self.failed and all(g["adds_up"] for g in groups),
            "needs_new_adapter": bool(why),
            "why": why,
            "counts": {"nodes": dict(node_types), "edges": dict(Counter(e["type"] for e in self.edges))},
            "records": [{k: g[k] for k in ("source_file", "records", "files", "in", "mapped", "skipped", "failed",
                                           "adds_up")} for g in groups],
            "adapter_errors": self.errors,
            "failed": self.failed,
            "files": {"new": self.new_files, "ignored": self.ignored_files},
            "fields": {"new": new_fields,
                       "per_file": {f"{g['source_file']} {g['records']}".strip(): {"mapped": len(g["fields"]["mapped"]),
                                    "ignored": len(g["fields"]["ignored"]), "new": len(g["fields"]["new"])}
                                    for g in groups}},
            "values_not_in_map": unmapped,
            "missing": missing,
            "not_from_this_source": {t: f for t, f in not_mapped.items() if f},
            "references": refs,
            "since_last": since,
        }

    def since_last(self, previous: tuple[str, dict] | None) -> dict | None:
        if not previous:
            return None
        name, prev = previous
        old = {n["id"]: n for n in prev.get("nodes", [])}
        gone = [f"{n['name']} ({n['type']})" for i, n in old.items() if i not in self.nodes]
        new = [f"{n['name']} ({n['type']})" for i, n in self.nodes.items() if i not in old]
        before, after = Counter(n["type"] for n in old.values()), Counter(n["type"] for n in self.nodes.values())
        moved = {t: {"before": before[t], "now": after[t]} for t in set(before) | set(after)
                 if abs(after[t] - before[t]) > MOVED * max(before[t], 1)}
        fill_dropped = []
        for t in after:
            olds = [n for n in old.values() if n["type"] == t]
            news = [n for n in self.nodes.values() if n["type"] == t]
            for f in {f for n in olds for f in n["fields"]}:
                a = sum(1 for n in olds if not empty(n["fields"].get(f))) / max(len(olds), 1)
                b = sum(1 for n in news if not empty(n["fields"].get(f))) / max(len(news), 1)
                if a - b > MOVED:
                    fill_dropped.append({"type": t, "field": f, "filled_before": round(a, 2), "filled_now": round(b, 2)})
        return {"previous": name, "gone": {"count": len(gone), "records": gone[:SHOWN]},
                "new": {"count": len(new), "records": new[:SHOWN]}, "counts_moved": moved, "fill_dropped": fill_dropped}


def _example(v: Any) -> Any:
    s = json.dumps(v, default=str)
    return v if len(s) <= 120 else s[:117] + "..."


def run(adapter_text: str, files: dict[str, Any], source: str, previous: tuple[str, dict] | None = None) -> tuple[dict, dict]:
    """Run an adapter over one pull: the mapped nodes and edges, and the load report. An adapter that isn't YAML
    gives an empty load whose report says why."""
    try:
        adapter = yaml.safe_load(adapter_text)
        if not isinstance(adapter, dict):
            raise ValueError("the adapter is not a mapping")
    except Exception as e:  # noqa: BLE001
        adapter = {}
        ld = Load(adapter, files, source)
        ld.errors.append(f"the adapter does not read as YAML: {e}")
    else:
        ld = Load(adapter, files, source)
        ld.run()
    return ld.mapped(), ld.report(previous)


# --- what the model is shown ------------------------------------------------------------------------------------------

def shape(files: dict[str, Any], examples: int = 2) -> str:
    """A pull's shape, for the model that writes the adapter: files of the same kind together, each list of records
    with its fields (how many records have each, a few values, every value when there are few), and an example
    record or two as they came. Worked out by code from the pull; nothing is guessed."""
    by_pattern: dict[str, list[str]] = defaultdict(list)
    for f in files:
        by_pattern[file_pattern(f)].append(f)
    out = []
    for pat, names in by_pattern.items():
        head = f"### {pat}" + (f"  ({len(names)} files of this kind, e.g. {names[0]})" if len(names) > 1 else "")
        out.append(head)
        docs = [files[n] for n in names]
        top = docs[0]
        if isinstance(top, list):
            out.append("The file is a list.")
        elif isinstance(top, dict):
            out.append("Top-level keys: " + ", ".join(f"{k} ({_kind(v)})" for k, v in top.items()))
        for path, items in _lists(docs):
            out.append(f"\nRecords at `{path}`: {len(items)} in all")
            out += _fields(items)
            for it in items[:examples]:
                s = json.dumps(it, default=str)
                out.append("Example: " + (s if len(s) <= 2500 else s[:2500] + " ...(cut)"))
        out.append("")
    return "\n".join(out)


def _kind(v: Any) -> str:
    return "list" if isinstance(v, list) else "object" if isinstance(v, dict) else type(v).__name__


def _lists(docs: list[Any]) -> list[tuple[str, list]]:
    """Every list of objects in the documents, by its records path ("result[]", "[]", "[].kpis[]"); a single object
    at the top that holds no list of objects is itself the record ("schedule")."""
    found: dict[str, list] = defaultdict(list)

    def walk(v: Any, path: str) -> None:
        if isinstance(v, list):
            objs = [x for x in v if isinstance(x, dict)]
            if objs:
                p = f"{path}[]" if path else "[]"
                found[p].extend(objs)
                for o in objs:
                    for k, x in o.items():
                        walk(x, f"{p}.{k}")
        elif isinstance(v, dict):
            for k, x in v.items():
                walk(x, f"{path}.{k}" if path else k)

    for d in docs:
        walk(d, "")
        if isinstance(d, dict):
            for k, v in d.items():
                if isinstance(v, dict) and not any(p.startswith(k + ".") or p.startswith(k + "[") for p in found):
                    found[k].append(v)
    return list(found.items())


def _fields(items: list[dict], depth: int = 3) -> list[str]:
    stats: dict[str, list] = defaultdict(list)

    def walk(v: Any, path: str, d: int) -> None:
        if isinstance(v, dict) and d < depth and v:
            for k, x in v.items():
                walk(x, f"{path}.{k}" if path else k, d + 1)
        elif isinstance(v, list) and v and isinstance(v[0], dict):
            stats[path].append(f"(a list of {len(v)} objects)")
        else:
            stats[path].append(v)

    for it in items:
        walk(it, "", 0)
    lines = []
    for path, vals in stats.items():
        filled = [v for v in vals if not empty(v)]
        distinct = list(dict.fromkeys(json.dumps(v, default=str)[:80] for v in filled))
        every = len(distinct) <= 12 and (len(distinct) < len(filled) or len(filled) <= 3)   # few values, repeating
        shown = distinct if every else distinct[:3]
        lines.append(f"- {path}: in {len(vals)}/{len(items)}, filled {len(filled)}; "
                     + ("values: " if every else f"{len(distinct)} distinct, e.g. ") + ", ".join(shown))
    return lines
