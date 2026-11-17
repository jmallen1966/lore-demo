"""Incident types (DESIGN.md, "Ingest", 2): groups of incidents that started alike, chosen by a person.

FalkorDB returns each incident's nearest neighbours once; code forms the groups for any likeness instantly
(incidents at least that alike are linked, linked incidents form a group). Each group is labelled with a
summarized trigger statement (a model, cached per set of members; a group of one uses its own statement). Only
the group a person chooses is saved: the lake keeps it (incident-groups/, with the current choice in
incident-group.json) and the graph mirrors it (an IncidentType node, MEMBER_OF links).
"""
from __future__ import annotations

import hashlib
import json
import threading
from datetime import datetime, timezone
from pathlib import Path

from . import config, graph, llm
from .sources import lake

CHOICE = "incident-group.json"
CHOICES = "incident-groups/"
PROMPT = Path(__file__).resolve().parent / "prompts" / "types" / "summary.md"
SUMMARY_SCHEMA = {"type": "object", "additionalProperties": False,
                  "properties": {"summary": {"type": "string"}}, "required": ["summary"]}
NEIGHBOURS = 50

_links_cache: dict[str, dict] = {}
_lock = threading.Lock()


def default_threshold() -> float:
    return float(config.env("LORE_TYPES_THRESHOLD", "0.5"))


def summary_model() -> str:
    return config.env("LORE_TYPES_MODEL", "claude-haiku-5-5")


def similarities() -> dict:
    """Every incident in the graph and the similarity of each pair FalkorDB returns as near neighbours; fetched
    once per state of the index (its incidents and their signatures)."""
    g = graph.get()
    nodes = {n["number"]: n for n in g.nodes()}
    state = hashlib.sha256(json.dumps(sorted((k, v.get("signature") or v.get("statement") or "")
                                             for k, v in nodes.items())).encode()).hexdigest()
    with _lock:
        if state in _links_cache:
            return _links_cache[state]
    pairs: dict[tuple[str, str], float] = {}
    for n in nodes:
        for m, sim in g.neighbours(n, min(NEIGHBOURS, max(1, len(nodes) - 1))):
            if m in nodes:
                p = tuple(sorted((n, m)))
                pairs[p] = max(sim, pairs.get(p, -1.0))
    out = {"nodes": nodes, "pairs": pairs}
    with _lock:
        _links_cache.clear()
        _links_cache[state] = out
    return out


def _components(numbers: list[str], pairs: dict, t: float) -> list[list[str]]:
    parent = {n: n for n in numbers}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for (a, b), s in pairs.items():
        if s >= t:
            parent[find(a)] = find(b)
    out: dict[str, list[str]] = {}
    for n in numbers:
        out.setdefault(find(n), []).append(n)
    return list(out.values())


def _key(members: list[str]) -> str:
    return hashlib.sha256(",".join(sorted(members)).encode()).hexdigest()[:12]


def _summary_task(statements: list[str]) -> str:
    return PROMPT.read_text() + "\n\nTHE TRIGGER STATEMENTS:\n" + "\n".join(f"- {s}" for s in statements)


def _cached_summary(statements: list[str]) -> str | None:
    hit = llm.cache_get("types", llm.stable_hash({"v": 2, "model": summary_model(), "task": _summary_task(statements)}))
    return hit["summary"] if hit else None


def summarize(statements: list[str]) -> str:
    """One sentence covering how all these incidents started; a group of one is its own statement."""
    if len(statements) == 1:
        return statements[0]
    task = _summary_task(statements)
    key = llm.stable_hash({"v": 2, "model": summary_model(), "task": task})
    hit = llm.cache_get("types", key)
    if hit:
        return hit["summary"]
    out = llm.json_call("You describe how a group of incidents start.", task, SUMMARY_SCHEMA, max_tokens=16000,
                        effort="low", model=summary_model(), stream=True)
    llm.cache_put("types", key, out)
    return out["summary"].strip()


def groups(threshold: float, with_summaries: bool = False) -> list[dict]:
    """The groups at a likeness, largest first. Each has its members (oldest first), its most typical member
    (the highest average similarity to the others) and its label: the summary when known (or made, when asked),
    else the most typical member's statement."""
    sim = similarities()
    nodes, pairs = sim["nodes"], sim["pairs"]
    numbers = sorted(nodes, key=lambda n: (nodes[n].get("opened_at") or "", n))
    out = []
    for members in _components(numbers, pairs, threshold):
        members = sorted(members, key=numbers.index)

        def typical(m: str) -> float:
            others = [pairs.get(tuple(sorted((m, o))), 0.0) for o in members if o != m]
            return sum(others) / len(others) if others else 1.0
        rep = max(members, key=lambda m: (typical(m), -numbers.index(m)))
        statements = [nodes[m].get("statement") or "" for m in members]
        summary = (summarize(statements) if with_summaries else
                   (statements[0] if len(members) == 1 else _cached_summary(statements)))
        inside = [s for (a, b), s in pairs.items() if a in members and b in members and s >= threshold]
        out.append({"key": _key(members), "members": members, "count": len(members), "typical": rep,
                    "label": summary or nodes[rep].get("statement"), "summarized": summary is not None,
                    "links": [{"a": a, "b": b, "similarity": round(s, 3)} for (a, b), s in sorted(pairs.items())
                              if a in members and b in members and s >= threshold],
                    "closest": round(max(inside), 3) if inside else None})
    return sorted(out, key=lambda g: (-g["count"], numbers.index(g["members"][0])))


def chosen() -> dict | None:
    body = lake.get(CHOICE)
    return json.loads(body) if body else None


def choose(threshold: float, members: list[str]) -> dict:
    """Save the group a person chose for the next steps, and mirror it in the graph."""
    match = next((g for g in groups(threshold, with_summaries=True) if sorted(g["members"]) == sorted(members)), None)
    if match is None:
        raise ValueError("that group no longer exists at this likeness; regroup and choose again")
    prev = chosen()
    rec = {"id": f"G{match['key']}", "summary": match["label"], "members": match["members"], "count": match["count"],
           "threshold": threshold, "links": match["links"], "model": summary_model(),
           "chosen_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "version": (prev or {}).get("version", 0) + 1}
    lake.put(f"{CHOICES}v{rec['version']}.json", json.dumps(rec, indent=1) + "\n")
    lake.put(CHOICE, json.dumps(rec, indent=1) + "\n")
    graph.get().write_types([{"id": rec["id"], "name": rec["summary"], "members": rec["members"]}],
                            [(l["a"], l["b"], l["similarity"]) for l in rec["links"]])
    return rec
