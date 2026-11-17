"""Incident types (DESIGN.md, "Ingest", 2): found when a person asks, from the graph index.

FalkorDB returns each incident's nearest neighbours; a neighbour at or above the similarity threshold is alike,
and each such pair becomes a SIMILAR_TO link. Code forms the types (incidents connected through the links), a
model names each from its members' trigger statements, the lake keeps the record (incident-types.json, with
earlier runs as versions) and the graph mirrors it (IncidentType nodes, MEMBER_OF links).
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from . import config, graph, llm
from .sources import lake

RECORD = "incident-types.json"
VERSIONS = "incident-types/"
PROMPT = Path(__file__).resolve().parent / "prompts" / "types" / "name.md"
NAME_SCHEMA = {"type": "object", "additionalProperties": False,
               "properties": {"name": {"type": "string"}}, "required": ["name"]}


def default_threshold() -> float:
    return float(config.env("LORE_TYPES_THRESHOLD", "0.5"))


def name_model() -> str:
    return config.env("LORE_TYPES_MODEL", "claude-haiku-5-5")


def current() -> dict | None:
    body = lake.get(RECORD)
    return json.loads(body) if body else None


def _name(statements: list[str]) -> str:
    task = PROMPT.read_text() + "\n\nTHE TRIGGER STATEMENTS:\n" + "\n".join(f"- {s}" for s in statements)
    key = llm.stable_hash({"v": 1, "model": name_model(), "task": task})
    hit = llm.cache_get("types", key)
    if hit:
        return hit["name"]
    out = llm.json_call("You name types of incidents.", task, NAME_SCHEMA, max_tokens=16000, effort="low",
                        model=name_model(), stream=True)
    llm.cache_put("types", key, out)
    return out["name"].strip().rstrip(".")


def groups(numbers: list[str], links: list[tuple[str, str, float]]) -> list[list[str]]:
    """Incidents connected through the links form one group (deterministic)."""
    parent = {n: n for n in numbers}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b, _ in links:
        if a in parent and b in parent:
            parent[find(a)] = find(b)
    out: dict[str, list[str]] = {}
    for n in numbers:
        out.setdefault(find(n), []).append(n)
    return list(out.values())


def find_types(threshold: float | None = None, k: int = 10) -> dict:
    t = default_threshold() if threshold is None else float(threshold)
    g = graph.get()
    nodes = {n["number"]: n for n in g.nodes()}
    numbers = sorted(nodes, key=lambda n: (nodes[n].get("opened_at") or "", n))
    links: dict[tuple[str, str], float] = {}
    for n in numbers:
        for m, sim in g.neighbours(n, k):
            if sim >= t and m in nodes:
                pair = tuple(sorted((n, m)))
                links[pair] = max(sim, links.get(pair, 0.0))
    link_list = [(a, b, s) for (a, b), s in sorted(links.items())]
    found = sorted(groups(numbers, link_list), key=lambda grp: (-len(grp), numbers.index(grp[0])))
    types = []
    for i, members in enumerate(found, start=1):
        members = sorted(members, key=numbers.index)
        types.append({"id": f"T{i}", "name": _name([nodes[m]["statement"] for m in members]), "members": members,
                      "count": len(members)})
    prev = current()
    rec = {"made_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "threshold": t, "neighbours": k,
           "models": {"name": name_model()}, "incidents": len(numbers), "types": types,
           "links": [{"a": a, "b": b, "similarity": s} for a, b, s in link_list],
           "version": (prev or {}).get("version", 0) + 1}
    lake.put(f"{VERSIONS}v{rec['version']}.json", json.dumps(rec, indent=1) + "\n")
    lake.put(RECORD, json.dumps(rec, indent=1) + "\n")
    g.write_types(types, link_list)
    return rec
