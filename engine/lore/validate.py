"""`lore validate`: checks the records must pass before any replay."""
from __future__ import annotations

import json
import re

from . import seed, vocab
from .seed import ts
from .store import get_store

TEAM_PATTERNS = [r"payments[\s\-_]?sre", r"\bdbas?\b", r"treasury", r"risk[\s\-_]?platform",
                 r"payments[\s\-_]?platform"]


def _norm(text: str) -> str:
    return text.lower().replace("’", "'").replace("‘", "'")


def contains_leak(text: str, terms: list[str]) -> list[str]:
    t = _norm(text)
    return [term for term in terms if _norm(term) in t]


def all_leak_terms() -> list[str]:
    return [t for item in seed.planted_items().values() for t in item["leak_terms"]]


def _agent_readable_before(files: dict[str, str], cutoff) -> list[tuple[str, str]]:
    """(source, text) for every agent-readable entry stamped at or before the cutoff."""
    c = ts(cutoff)
    out = [("runbook.md", files["runbook.md"]), ("catalog.json", files["catalog.json"])]
    alert = json.loads(files["alert.json"])
    if ts(alert["at"]) <= c:
        out.append(("alert.json", json.dumps(alert)))
    for e in json.loads(files["timeline.json"]):
        if ts(e["at"]) <= c:
            out.append(("timeline.json", e["text"]))
    for line in files["chat.jsonl"].splitlines():
        if line.strip():
            e = json.loads(line)
            if ts(e["at"]) <= c:
                out.append(("chat.jsonl", f"{e['author']} ({e['role']}): {e['text']}"))
    for name, entries in json.loads(files["telemetry.json"]).items():
        for e in entries:
            if ts(e["at"]) <= c:
                out.append((f"telemetry.json:{name}", e["text"]))
    return out


def check_incident_files(inc: dict, files: dict[str, str]) -> list[str]:
    problems: list[str] = []
    items = seed.planted_items()
    decisions = json.loads(files["decisions.json"])["decision_points"]
    timeline = json.loads(files["timeline.json"])
    chat = [json.loads(l) for l in files["chat.jsonl"].splitlines() if l.strip()]
    prev = None
    for dp in decisions:
        cut, dec = ts(dp["cutoff"]), ts(dp["decided_at"])
        if not cut < dec:
            problems.append(f"{dp['id']}: cutoff is not before decided_at")
        if prev and cut <= prev:
            problems.append(f"{dp['id']}: decision points out of time order")
        prev = cut
        for d in [dp["team"]] + dp.get("also_acceptable", []):
            if not vocab.is_valid(dp["type"], d["action"], d.get("target", "")):
                problems.append(f"{dp['id']}: decision {d} is not in the vocabulary")
        entries = [e for e in timeline if e["text"] == dp["timeline_entry"]]
        if not entries:
            problems.append(f"{dp['id']}: the team's action is missing from the timeline")
        for e in entries:
            if ts(e["at"]) < dec:
                problems.append(f"{dp['id']}: timeline records the team's action before decided_at")
        if dp.get("planted_item"):
            km = dp["key_message"]
            if not cut < ts(km["at"]) <= dec:
                problems.append(f"{dp['id']}: key message is not after the cutoff and by decided_at")
            if not any(m["text"] == km["text"] and m["at"] == km["at"] for m in chat):
                problems.append(f"{dp['id']}: key message missing from chat")
            terms = items[dp["planted_item"]]["leak_terms"]
            for source, text in _agent_readable_before(files, dp["cutoff"]):
                hit = contains_leak(text, terms)
                if hit:
                    problems.append(f"{dp['id']}: {source} before the cutoff contains {hit}: {text[:120]!r}")
    meta = json.loads(files["meta.json"])
    for field in ("summary", "title"):
        hit = contains_leak(meta[field], all_leak_terms())
        if hit:
            problems.append(f"{inc['id']}: {field} contains leak terms {hit}")
        for pat in TEAM_PATTERNS:
            if re.search(pat, meta[field], re.I):
                problems.append(f"{inc['id']}: {field} names a team ({pat})")
    return problems


def validate_all() -> list[str]:
    store = get_store()
    problems: list[str] = []
    ids = [i["id"] for i in seed.incidents()]
    present = set(store.list_incidents())
    for inc in seed.incidents():
        if inc["id"] not in present:
            problems.append(f"{inc['id']}: no records")
            continue
        files = {f: store.read_text(inc["id"], f) for f in
                 ["meta.json", "alert.json", "timeline.json", "chat.jsonl", "telemetry.json",
                  "runbook.md", "catalog.json", "decisions.json"]}
        problems += check_incident_files(inc, files)
        if files["runbook.md"] != seed.runbook():
            problems.append(f"{inc['id']}: runbook differs from the seed")
    for name, text in [("runbook", seed.runbook()), ("catalog", json.dumps(seed.catalog()))]:
        hit = contains_leak(text, all_leak_terms())
        if hit:
            problems.append(f"{name} contains leak terms {hit}")
    working_end = max(ts(i["end"]) for i in seed.incidents() if i["split"] == "working")
    for inc in seed.incidents():
        if inc["split"] == "held_back" and ts(inc["start"]) <= working_end:
            problems.append(f"{inc['id']}: held-back incident starts before the working set ends")
    if len(ids) != 18:
        problems.append(f"expected 18 incidents, found {len(ids)}")
    return problems
