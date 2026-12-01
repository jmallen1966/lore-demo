"""Incident types (DESIGN.md, "Ingest", 2): groups of incidents that started alike, chosen by a person.

FalkorDB returns each incident's nearest neighbours once; code forms the groups for any likeness instantly
(incidents at least that alike are linked, linked incidents form a group). Each group is labelled with a
summarized trigger statement (a model, cached per set of members; a group of one uses its own statement). Only
the groups a person chooses are saved, each in its own folder (groups/<name>-<id>/group.json, where its runbook
and later steps' work also live) with its vector, the centroid of its members' vectors; the graph mirrors each
(an IncidentType node with the vector, MEMBER_OF and SIMILAR_TO links). group.json keeps only what the group is:
its folder, its count and the links between its members are worked out when needed.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import threading
from pathlib import Path

from .. import config
from ..storage import embed, graph, lake
from ..observability import telemetry
from . import gateway

GROUPS = "groups/"                   # one folder per saved group: groups/<name>-<id>/
PROMPT = Path(__file__).resolve().parents[1] / "prompts" / "types" / "summary.md"
SUMMARY_SCHEMA = {"type": "object", "additionalProperties": False,
                  "properties": {"label": {"type": "string"}, "sentence": {"type": "string"}},
                  "required": ["label", "sentence"]}
NEIGHBOURS = 50

_links_cache: dict[str, dict] = {}
_lock = threading.Lock()


def default_threshold() -> float:
    """The likeness a grouping starts at: 0.8, where groups of incidents with the same cause and fix form (the
    similarity statements are written from the narratives, and all sit within about 0.7 of each other).
    LORE_TYPES_THRESHOLD overrides it."""
    return float(config.env("LORE_TYPES_THRESHOLD", "0.8"))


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
        # Always the full count: the index can keep entries for deleted or rewritten nodes, which take up
        # places in the answer, so asking for exactly "everyone else" can come back short.
        for m, sim in g.neighbours(n, NEIGHBOURS):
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


def _tidy(x: dict) -> dict:
    return {"label": x["label"].strip().rstrip("."), "sentence": x["sentence"].strip()}


def summarize(statements: list[str]) -> dict:
    """A short label and one sentence covering how all these incidents started (one model call)."""
    task = _summary_task(statements)
    out = gateway.job("types", {"v": 3, "model": summary_model(), "task": task}, lambda: gateway.json_call(
        "You describe how a group of incidents start.", task, SUMMARY_SCHEMA, max_tokens=16000, effort="low",
        model=summary_model(), stream=True))
    return _tidy(out)


def _own(node: dict) -> dict:
    """An incident's own label and sentence: its kind of problem (the first part of its signature) and its
    trigger statement. Used for a group of one, and as the provisional label of a larger group."""
    sig = (node.get("signature") or "").split(" · ")[0].strip()
    label = (sig[:1].upper() + sig[1:]) if sig else (node.get("short_description") or node.get("number") or "")
    return {"label": label, "sentence": node.get("statement") or ""}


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
        if len(members) == 1:
            summary = _own(nodes[members[0]])
        else:
            summary = summarize(statements) if with_summaries else None
        inside = [s for (a, b), s in pairs.items() if a in members and b in members and s >= threshold]
        scores = {m: (round(typical(m), 3) if len(members) > 1 else None) for m in members}
        out.append({"key": _key(members), "members": members, "count": len(members), "typical": rep, "scores": scores,
                    **(summary or _own(nodes[rep])), "summarized": summary is not None,
                    "links": [{"a": a, "b": b, "similarity": round(s, 3)} for (a, b), s in sorted(pairs.items())
                              if a in members and b in members and s >= threshold],
                    "closest": round(max(inside), 3) if inside else None})
    return sorted(out, key=lambda g: (-g["count"], numbers.index(g["members"][0])))


def group_id(members: list[str]) -> str:
    """A new group's id, from the members it is first saved with. It is the group's for life: when its incidents
    change later (add_to), its id, folder, label and history stay."""
    return _key(members)[:8]


def slug(label: str) -> str:
    """A label in lowercase words joined by hyphens, cut at a word to at most 60 characters."""
    words = re.sub(r"[^a-z0-9]+", " ", label.lower()).split()
    out = ""
    for w in words:
        if len(out) + len(w) + 1 > 60:
            break
        out = f"{out}-{w}" if out else w
    return out or "group"


def folder_name(gid: str, label: str) -> str:
    return f"{slug(label)}-{gid}"


def folder(gid: str) -> str | None:
    """The saved group's folder, found by its id (its English part is never relied on)."""
    for k in lake.keys(GROUPS):
        name = k[len(GROUPS):].split("/", 1)[0]
        if name.endswith(f"-{gid}") or name == gid:
            return f"{GROUPS}{name}/"
    return None


def key(gid: str, name: str = "group.json") -> str:
    f = folder(gid)
    if f is None:
        raise ValueError(f"no saved group {gid}")
    return f"{f}{name}"


# What a group record says that its file doesn't: its folder (and the folder's name) and how many incidents it
# holds. Filled in when it is read, left out when it is written.
DERIVED = ("name", "folder", "count")


def _filled(rec: dict, where: str) -> dict:
    return {**rec, "name": where[len(GROUPS):].rstrip("/"), "folder": where, "count": len(rec.get("members") or [])}


def put(rec: dict, where: str | None = None) -> None:
    """Write a group's group.json in its folder: what the group is, without what its folder and members already say."""
    where = where or rec["folder"]
    lake.put(f"{where}group.json", json.dumps({k: v for k, v in rec.items() if k not in DERIVED}, indent=1) + "\n")


def saved(gid: str) -> dict | None:
    f = folder(gid)
    body = lake.get(f"{f}group.json") if f else None
    return _filled(json.loads(body), f) if body else None


def _written(where: str) -> str:
    """When a group's file was last written, from the lake."""
    return next((x["modified"] for x in lake.list_dir(where)["files"] if x["key"].endswith("/group.json")), "")


def saved_groups() -> list[dict]:
    """Every saved group, newest first, without its vector values."""
    out = []
    for k in lake.keys(GROUPS):
        if k.endswith("/group.json"):
            g = json.loads(lake.get(k) or "{}")
            if g:
                where = k[: -len("group.json")]
                out.append({**_filled(g, where), "written": _written(where),
                            "vector": {x: y for x, y in (g.get("vector") or {}).items() if x != "values"}})
    return sorted(out, key=lambda g: g["written"], reverse=True)


def centroid(members: list[str]) -> dict | None:
    """The group's vector: the average of its members' trigger-signature vectors, normalized to unit length,
    so it sits in the same space as its incidents. Members without a vector are left out (and named)."""
    from ..collection import ingest   # ingest does not import this module; kept local all the same
    vecs, used = [], []
    for m in members:
        v = ingest.fingerprint(m).get("vector") or {}
        if v.get("values"):
            vecs.append(v["values"])
            used.append(m)
    if not vecs:
        return None
    mean = [sum(col) / len(vecs) for col in zip(*vecs)]
    norm = math.sqrt(sum(x * x for x in mean)) or 1.0
    out = {"model": embed.model_name(), "dimension": len(mean), "of": "the members' trigger-signature vectors"}
    if len(used) < len(members):
        out["without"] = [m for m in members if m not in used]
    return {**out, "values": [round(x / norm, 7) for x in mean]}


def _mirror(rec: dict) -> None:
    """The group in the graph: its node and vector, its members, and the links between members at least as alike as
    its likeness (worked out from the incidents' vectors, not kept in the file)."""
    members, t = rec["members"], rec.get("threshold", default_threshold())
    links = [(a, b, round(x, 3)) for (a, b), x in sorted(similarities()["pairs"].items())
             if a in members and b in members and x >= t]
    graph.get().write_group({"id": rec["id"], "name": rec["label"], "members": members,
                             "folder": rec["folder"], "vector": (rec.get("vector") or {}).get("values")}, links)


def reindex() -> dict:
    """Rewrite every saved group's node and links in the graph from the lake."""
    with telemetry.span("lore.storage.reindex groups"):
        return _reindex()


def _reindex() -> dict:
    done = []
    for g in saved_groups():
        _mirror(saved(g["id"]))
        done.append(g["id"])
    return {"groups": done}


def choose(threshold: float, members: list[str], selected: list[str] | None = None, into: str | None = None) -> dict:
    """Save the group a person chose at a likeness, with the incidents ticked for its runbook and its vector, in its
    own folder, and mirror it in the graph. `into` names a saved group to add them to instead; choosing a group that
    is already saved adds to it too."""
    match = next((g for g in groups(threshold, with_summaries=True) if sorted(g["members"]) == sorted(members)), None)
    if match is None:
        raise ValueError("that group no longer exists at this likeness; regroup and choose again")
    picked = [m for m in match["members"] if m in set(selected if selected is not None else match["members"])]
    if not picked:
        raise ValueError("tick at least one incident to summarize")
    gid = into or group_id(match["members"])
    if saved(gid):   # the same group chosen again takes its label afresh; a group added into keeps its own
        return add_to(gid, picked, also=match["members"], threshold=threshold,
                      label=None if into else (match["label"], match["sentence"]))
    where = f"{GROUPS}{folder_name(gid, match['label'])}/"   # named once, never renamed
    rec = {"id": gid, "label": match["label"], "sentence": match["sentence"], "members": match["members"],
           "selected": picked, "threshold": threshold, "model": summary_model(), "vector": centroid(match["members"])}
    put(rec, where)
    rec = _filled(rec, where)
    _mirror(rec)
    return rec


def add_to(gid: str, selected: list[str], also: list[str] | tuple = (), label: tuple[str, str] | None = None,
           threshold: float | None = None) -> dict:
    """Change which incidents a saved group holds, keeping its id, folder, label and history. Its members gain any
    incident in `selected` or `also` it lacks, and `selected` become the incidents its runbook is built from. Its
    vector and its links in the graph are made again from its members; `label` gives it a new label and sentence."""
    rec = saved(gid)
    if rec is None:
        raise ValueError(f"no saved group {gid}")
    members = rec["members"] + [m for m in dict.fromkeys([*also, *selected]) if m not in rec["members"]]
    picked = [m for m in members if m in set(selected)]
    if not picked:
        raise ValueError("tick at least one incident to summarize")
    if threshold is not None:
        rec["threshold"] = threshold
    if label:
        rec.update(label=label[0], sentence=label[1])
    rec.update(members=members, count=len(members), selected=picked, vector=centroid(members))
    put(rec)
    _mirror(rec)
    return rec


def suggestions(gid: str, threshold: float | None = None) -> list[dict]:
    """Ingested incidents not yet in a saved group that started like it: each one's similarity to the group's
    vector, at or above the likeness (the group's own, unless one is given), most alike first."""
    from ..collection import ingest
    rec = saved(gid)
    centre = ((rec or {}).get("vector") or {}).get("values")
    if not centre:
        return []
    t = threshold if threshold is not None else rec.get("threshold", default_threshold())
    out = []
    for row in ingest.ingested():
        n = row["number"]
        if n in rec["members"]:
            continue
        v = (ingest.fingerprint(n).get("vector") or {}).get("values")
        if v and len(v) == len(centre):
            s = sum(a * b for a, b in zip(v, centre))
            if s >= t:
                out.append({"number": n, "similarity": round(s, 3)})
    return sorted(out, key=lambda x: -x["similarity"])
