"""Merging incidents into runbooks (data/graph/.../process.md, steps 4 to 7). A person in the loop, to start.

- Suggest (at ingest, after the statement is indexed): the incidents most like this one, found in the incident index,
  give the candidates: the runbooks they were merged into and the incidents still queued. The model picks the runbook,
  or none (a new one, perhaps with queued incidents that are the same problem). Kept as
  `incidents/<n>/replay/suggestion-<time>.json`. Only the runbook is suggested, so it goes stale only when a runbook
  changes; it is made again then.
- The queue: every incident with a graph and no `merged` block, oldest first.
- Match (on Capture, when a person opens the incident and chooses a runbook): the model matches the incident's nodes to
  the runbook as it is now, and names conflicts and values that belong to this incident only. Kept as
  `match-<time>.json`.
- Merge (code, on the person's approval): nodes matched are filled where the runbook has no value (a human_verified
  node is left as it is); new nodes and edges are added with their basis; counts are tallied from the incident's
  labels: incidents on the Trigger and on its ON edge, each outcome on each Action. Conflicts and incident-only
  values become the runbook's flags for the expert. The incident's graph gets its `merged` block, which also holds
  what this merge added to the counts, so a merge made again (after the incident is pulled again) first takes it out.
- Learn: the person's decisions beside the model's, kept as `review-<time>.json`; agreement is a tally of them.

A runbook is kept in the lake (`runbooks/<id>/runbook.json`, the record) and mirrored in FalkorDB, in its own graph.
Counts only, never incident numbers.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from .. import config
from ..collection import ingest
from ..storage import embed, graph, lake, runbook_graph
from . import gateway

PROMPTS = Path(__file__).resolve().parents[1] / "prompts" / "merge"
SUGGEST_PROMPT = PROMPTS / "suggest.md"
MATCH_PROMPT = PROMPTS / "match.md"
RUNBOOKS = "runbooks/"
NEIGHBOURS = 10
OUTCOMES = ("resolved", "failed", "done", "set_aside")
NOT_PROPS = {"id", "type", "basis", "suggested", "sources", "outcome"}
# Kept on the runbook only (never from an incident): the tallies.
TALLIES = {"incidents", "resolved_incidents", "counts"}


def model() -> str:
    """Opus by default. LORE_MERGE_MODEL overrides it."""
    return config.env("LORE_MERGE_MODEL", "claude-opus-5-5")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")   # two merges in one second still differ


def _stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")


# ------------------------------------------------------------------ runbooks

def rb_key(rid: str) -> str:
    return f"{RUNBOOKS}{rid}/runbook.json"


def load(rid: str) -> dict | None:
    body = lake.get(rb_key(rid))
    return json.loads(body) if body else None


def runbooks() -> list[dict]:
    """Every runbook, newest change first."""
    out = [json.loads(lake.get(k) or "{}") for k in lake.keys(RUNBOOKS) if k.endswith("/runbook.json")]
    return sorted((r for r in out if r.get("id")), key=lambda r: r.get("updated_at") or "", reverse=True)


def _latest_change() -> str:
    return max((r.get("updated_at") or "" for r in runbooks()), default="")


def _restate(rb: dict) -> None:
    """The runbook's statement, built by code from its own labels the way an incident's is (its Trigger, the services
    affected, the conditions), and its vector: what an incident is matched against. Made again only when the text or
    the embedding model changes, so it follows the runbook as merges add to it."""
    from . import incident_graph
    fields = incident_graph.statement(rb)
    text = incident_graph.statement_text(fields)
    stamp = gateway.stable_hash([text, embed.model_name()])[:12]
    if (rb.get("statement") or {}).get("stamp") == stamp and rb.get("vector"):
        return
    rb["statement"] = {"text": text, "fields": fields, "stamp": stamp, "model": embed.model_name()}
    rb["vector"] = [round(float(x), 6) for x in embed.embed([text])[0]]


def save(rb: dict) -> str | None:
    """Keep the runbook in the lake, with its statement and vector, and mirror it in FalkorDB. The mirror is never
    fatal: the lake is the record. Returns why the mirror failed, or None."""
    _restate(rb)
    lake.put(rb_key(rb["id"]), json.dumps(rb, indent=1) + "\n")
    try:
        runbook_graph.get().write(rb)
        return None
    except Exception as e:
        return f"{type(e).__name__}: {e}"[:200]


def _trigger(g: dict) -> dict:
    return next((n for n in g.get("nodes") or [] if n.get("type") == "Trigger"), {})


def _label(n: dict) -> str:
    return n.get("title") or n.get("name") or n.get("short_description") or n.get("id", "")


def health(rb: dict) -> dict:
    """How good the runbook is, as tallies: how many incidents it holds and how many of them one of its Actions
    resolved; how much of it a person has verified and how much the AI filled in; the flags still open; and each
    Action's outcomes, best first (resolved out of the times it was tried)."""
    t = _trigger(rb)
    n, fixed = t.get("incidents", 0), t.get("resolved_incidents", 0)
    items = (rb.get("nodes") or []) + (rb.get("edges") or [])
    verified = sum(x.get("basis") == "human_verified" for x in items)
    suggested = sum(x.get("basis") == "ai_suggested" or bool(x.get("suggested")) for x in items)
    actions = []
    for a in (x for x in rb.get("nodes") or [] if x.get("type") == "Action"):
        c = {k: (a.get("counts") or {}).get(k, 0) for k in OUTCOMES}
        tried = c["resolved"] + c["failed"]
        actions.append({"id": a["id"], "name": _label(a), "counts": c, "success": round(c["resolved"] / tried, 2) if tried else None})
    actions.sort(key=lambda a: (-(a["success"] or 0), -a["counts"]["resolved"], a["name"]))
    return {"incidents": n, "resolved_incidents": fixed, "resolved_rate": round(fixed / n, 2) if n else None,
            "verified_rate": round(verified / len(items), 2) if items else None,
            "suggested_rate": round(suggested / len(items), 2) if items else None,
            "flags": len(rb.get("flags") or []), "actions": actions}


def _brief(rb: dict) -> dict:
    """A runbook as the suggestion reads it: its Trigger, Services, Signals and Actions by name."""
    by = lambda t: [_label(n) for n in rb.get("nodes") or [] if n.get("type") == t]
    return {"id": rb["id"], "trigger": _trigger(rb).get("short_description"), "incidents": _trigger(rb).get("incidents", 0),
            "services": by("Service"), "signals": by("Signal"), "actions": by("Action")}


# ------------------------------------------------------------------ the incident's side

def _graph(number: str) -> dict | None:
    body = lake.get(ingest.key(number, "graph.json"))
    return json.loads(body) if body else None


def _latest(number: str, kind: str) -> dict | None:
    """The newest of the incident's records of one kind (suggestion, match, review)."""
    keys = sorted(k for k in lake.keys(ingest.folder(number)) if k.rsplit("/", 1)[-1].startswith(f"{kind}-"))
    return json.loads(lake.get(keys[-1])) if keys else None


def _stale(s: dict | None, m: dict | None, books: dict[str, dict], latest: str) -> bool:
    """Whether the incident's suggestion and match must be made again before it can be approved: none yet; matched to
    another runbook than suggested; the suggested runbook changed since the match (another merge may have added the
    nodes this one would add); or, for a new runbook, any runbook changed since (it may belong to one now)."""
    if not s or not m or m.get("runbook") != s.get("runbook"):
        return True
    if s.get("runbook"):
        return (books.get(s["runbook"]) or {}).get("updated_at") != m.get("runbook_at")
    return (s.get("runbooks_at") or "") < latest


def _what(m: dict | None) -> dict:
    """What a merge as matched would do, in numbers: nodes matched to the runbook, nodes new to it, and the flags."""
    if not m:
        return {}
    rows = m.get("nodes") or []
    return {"matched": sum(1 for x in rows if x.get("runbook_node")), "new": sum(1 for x in rows if not x.get("runbook_node")),
            "conflicts": len(m.get("conflicts") or []), "not_generic": len(m.get("not_generic") or [])}


def queue() -> list[dict]:
    """The incidents waiting to be merged, oldest first, each with its Trigger, its statement, its newest suggestion
    and match, what approving would do, and whether they must be made again first (stale)."""
    books = {r["id"]: r for r in runbooks()}
    latest = max((r.get("updated_at") or "" for r in books.values()), default="")
    out = []
    for row in ingest.ingested():
        g = _graph(row["number"])
        if not g or g.get("merged"):
            continue
        s, m = _latest(row["number"], "suggestion"), _latest(row["number"], "match")
        out.append({**row, "trigger": _trigger(g).get("short_description"),
                    "statement": (ingest.fingerprint(row["number"]).get("statement") or {}).get("text"),
                    "again": bool(g.get("previous_merge")), "suggestion": s, "would": _what(m),
                    "runbook_label": (books.get((s or {}).get("runbook") or "") or {}).get("label"),
                    "runbook_incidents": _trigger(books.get((s or {}).get("runbook") or "") or {}).get("incidents", 0),
                    "stale": _stale(s, m, books, latest)})
    return out


def prepare(number: str) -> dict:
    """The suggestion, then the match to the runbook suggested: everything a person needs to approve in one click."""
    s = suggest(number)
    return {"suggestion": s, "match": match(number, s["runbook"])}


def merge_into(number: str, rid: str | None) -> dict:
    """Merge into the runbook the person chose instead (or a new one): matched to it now unless the newest match is to
    it and still current, then merged as matched."""
    m = _latest(number, "match")
    rb = load(rid) if rid else None
    if rid and rb is None:
        raise ValueError(f"no runbook {rid}")
    if m is None or m.get("runbook") != rid or (rb and rb.get("updated_at") != m.get("runbook_at")):
        match(number, rid)
    return merge(number, rid, {}, "")


def approve(number: str) -> dict:
    """Merge as the AI suggested and matched, unchanged. Refused when that is out of date (prepare it again first)."""
    books = {r["id"]: r for r in runbooks()}
    s, m = _latest(number, "suggestion"), _latest(number, "match")
    if _stale(s, m, books, max((r.get("updated_at") or "" for r in books.values()), default="")):
        raise ValueError(f"{number}: the suggestion is out of date; it is being worked out again")
    return merge(number, s["runbook"], {}, "")


def candidates(number: str) -> dict:
    """From the incidents most like this one in the index: the runbooks they were merged into, and those still queued."""
    rbs: dict[str, dict] = {}
    queued = []
    try:
        near = graph.get().neighbours(number, NEIGHBOURS)
    except Exception:
        near = []
    for m, sim in near:
        g = _graph(m)
        if not g:
            continue
        rid = (g.get("merged") or {}).get("runbook")
        if rid:
            rb = load(rid)
            if rb and rid not in rbs:
                rbs[rid] = {**_brief(rb), "closest": round(sim, 3)}
        else:
            queued.append({"number": m, "statement": (ingest.fingerprint(m).get("statement") or {}).get("text"),
                           "closest": round(sim, 3)})
    return {"runbooks": list(rbs.values()), "queued": queued}


def _plain_graph(g: dict) -> dict:
    """The incident's graph as the model reads it: no sources, no merge bookkeeping."""
    return {"nodes": [{k: v for k, v in n.items() if k != "sources"} for n in g.get("nodes") or []],
            "edges": [{k: v for k, v in e.items() if k != "sources"} for e in g.get("edges") or []]}


SUGGEST_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["runbook", "same_as", "reason"],
                  "properties": {"runbook": {"anyOf": [{"type": "string"}, {"type": "null"}]},
                                 "same_as": {"type": "array", "items": {"type": "string"}},
                                 "reason": {"type": "string"}}}


def suggest(number: str) -> dict:
    """The runbook the incident belongs to, or none, kept as a suggestion record. With no candidate at all there is
    nothing to choose, so no model call: a new runbook."""
    g = _graph(number)
    if not g:
        raise ValueError(f"{number}: no graph yet")
    c = candidates(number)
    if not c["runbooks"] and not c["queued"]:
        out, by = {"runbook": None, "same_as": [], "reason": "Nothing like it has been merged or queued yet."}, "code"
    else:
        task = (SUGGEST_PROMPT.read_text() + "\n\n=== THE INCIDENT ===\n\n"
                + json.dumps({"number": number, "statement": (ingest.fingerprint(number).get("statement") or {}).get("text"),
                              "graph": _plain_graph(g)}, indent=1)
                + "\n\n=== THE CANDIDATES ===\n\n" + json.dumps(c, indent=1))
        m = model()
        out = gateway.job("merge-suggest", {"v": 1, "model": m, "task": task}, lambda: gateway.json_call(
            None, task, SUGGEST_SCHEMA, max_tokens=4000, effort="medium", model=m))
        if out.get("runbook") not in {r["id"] for r in c["runbooks"]}:
            out["runbook"] = None
        queued = {q["number"] for q in c["queued"]}
        out["same_as"] = [n for n in out.get("same_as") or [] if n in queued] if out["runbook"] is None else []
        by = m
    rec = {"incident": number, "runbook": out["runbook"], "same_as": out["same_as"], "reason": out.get("reason", ""),
           "candidates": {"runbooks": [r["id"] for r in c["runbooks"]], "queued": [q["number"] for q in c["queued"]]},
           "runbooks_at": _latest_change(), "by": by, "at": _now()}
    lake.put(ingest.key(number, f"suggestion-{_stamp()}.json"), json.dumps(rec, indent=1) + "\n")
    return rec


MATCH_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["nodes", "conflicts", "not_generic"],
                "properties": {
                    "nodes": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                              "required": ["incident_node", "runbook_node", "reason"],
                              "properties": {"incident_node": {"type": "string"},
                                             "runbook_node": {"anyOf": [{"type": "string"}, {"type": "null"}]},
                                             "reason": {"type": "string"}}}},
                    "conflicts": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                  "required": ["incident_node", "property", "runbook_value", "incident_value", "reason"],
                                  "properties": {k: {"type": "string"} for k in
                                                 ("incident_node", "property", "runbook_value", "incident_value", "reason")}}},
                    "not_generic": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                    "required": ["incident_node", "property", "value", "reason"],
                                    "properties": {k: {"type": "string"} for k in ("incident_node", "property", "value", "reason")}}}}}


def match(number: str, rid: str | None) -> dict:
    """The incident's nodes matched to the runbook as it is now (a model call), kept as a match record. For a new
    runbook nothing is matched: every node is new, and no call is made."""
    g = _graph(number)
    if not g:
        raise ValueError(f"{number}: no graph yet")
    nodes = g.get("nodes") or []
    if rid is None:
        rec = {"incident": number, "runbook": None, "runbook_at": None, "by": "code", "at": _now(), "conflicts": [],
               "not_generic": [], "nodes": [{"incident_node": n["id"], "runbook_node": None, "reason": "a new runbook"}
                                            for n in nodes]}
    else:
        rb = load(rid)
        if rb is None:
            raise ValueError(f"no runbook {rid}")
        plain_rb = {"nodes": [{k: v for k, v in n.items() if k not in TALLIES} for n in rb["nodes"]],
                    "edges": [{k: v for k, v in e.items() if k not in TALLIES} for e in rb["edges"]]}
        task = (MATCH_PROMPT.read_text() + "\n\n=== THE RUNBOOK ===\n\n" + json.dumps(plain_rb, indent=1)
                + "\n\n=== THE INCIDENT'S GRAPH ===\n\n" + json.dumps(_plain_graph(g), indent=1))
        m = model()
        out = gateway.job("merge-match", {"v": 1, "model": m, "task": task}, lambda: gateway.json_call(
            None, task, MATCH_SCHEMA, max_tokens=16000, effort="medium", model=m))
        # Kept to what can be applied: every incident node once; a runbook node of the same type, used once; the
        # Trigger on the Trigger.
        types = {n["id"]: n["type"] for n in rb["nodes"]}
        said = {x["incident_node"]: x for x in out.get("nodes") or []}
        used: set[str] = set()
        rows = []
        for n in nodes:
            x = said.get(n["id"]) or {"runbook_node": None, "reason": "not matched"}
            to = x.get("runbook_node")
            if n["type"] == "Trigger":
                to = _trigger(rb).get("id")
            if to is not None and (types.get(to) != n["type"] or to in used):
                to = None
            if to:
                used.add(to)
            rows.append({"incident_node": n["id"], "runbook_node": to, "reason": x.get("reason", "")})
        ids = {n["id"] for n in nodes}
        rec = {"incident": number, "runbook": rid, "runbook_at": rb.get("updated_at"), "by": m, "at": _now(), "nodes": rows,
               "conflicts": [c for c in out.get("conflicts") or [] if c.get("incident_node") in ids],
               "not_generic": [c for c in out.get("not_generic") or [] if c.get("incident_node") in ids]}
    lake.put(ingest.key(number, f"match-{_stamp()}.json"), json.dumps(rec, indent=1) + "\n")
    return rec


# ------------------------------------------------------------------ the merge

def _empty(v) -> bool:
    return v is None or v == "" or v == [] or v == {}


def _take_out(prev: dict) -> None:
    """Take an earlier merge's tallies out of its runbook (the incident is being merged again)."""
    rb = load(prev.get("runbook") or "")
    if rb is None:
        return
    nodes = {n["id"]: n for n in rb["nodes"]}
    t = _trigger(rb)
    if t:
        t["incidents"] = max(0, t.get("incidents", 0) - 1)
        t["resolved_incidents"] = max(0, t.get("resolved_incidents", 0) - (1 if prev.get("resolved") else 0))
    on = prev.get("on")
    for e in rb["edges"]:
        if on and e["type"] == "ON" and [e["from"], e["to"]] == on:
            e["incidents"] = max(0, e.get("incidents", 0) - 1)
    for aid, outcome in (prev.get("outcomes") or {}).items():
        a = nodes.get(aid)
        if a and outcome in (a.get("counts") or {}):
            a["counts"][outcome] = max(0, a["counts"][outcome] - 1)
    rb["updated_at"] = _now()
    save(rb)


def merge(number: str, rid: str | None, decisions: dict[str, str | None], reason: str = "") -> dict:
    """Merge the incident into the runbook (or a new one when `rid` is None), as the person decided: for each incident
    node, the runbook node it is (an id), new (None), or "leave_out". Undecided nodes follow the newest match record."""
    g = _graph(number)
    if not g:
        raise ValueError(f"{number}: no graph yet")
    if g.get("merged"):
        raise ValueError(f"{number} is already merged into {g['merged']['runbook']}")
    plan = _latest(number, "match")
    if plan is None or plan.get("runbook") != rid:
        raise ValueError(f"{number}: match it to {'a new runbook' if rid is None else rid} first")
    if g.get("previous_merge"):
        _take_out(g["previous_merge"])
    now = _now()
    trig = _trigger(g)
    if rid is None:
        rid = f"rb-{_stamp()}"
        rb = {"id": rid, "label": trig.get("short_description") or rid, "made_at": now, "updated_at": now,
              "nodes": [], "edges": [], "flags": []}
    else:
        rb = load(rid)
        if rb is None:
            raise ValueError(f"no runbook {rid}")
    nodes = {n["id"]: n for n in rb["nodes"]}
    ai = {x["incident_node"]: x["runbook_node"] for x in plan["nodes"]}

    # each incident node: matched (filled where the runbook has no value), new (added), or left out
    mapping: dict[str, str] = {}
    for n in g.get("nodes") or []:
        to = decisions[n["id"]] if n["id"] in decisions else ai.get(n["id"])
        if to == "leave_out" and n["type"] != "Trigger":    # the Trigger is never left out
            continue
        if n["type"] == "Trigger" and _trigger(rb):
            to = _trigger(rb)["id"]
        if to and to in nodes:
            r = nodes[to]
            if r.get("basis") != "human_verified":
                for k, v in n.items():
                    if k in NOT_PROPS or _empty(v):
                        continue
                    if k == "caveats" and isinstance(r.get(k), list):
                        r[k] += [c for c in v if c not in r[k]]
                    elif _empty(r.get(k)):
                        r[k] = v
                        if k in (n.get("suggested") or []):
                            r["suggested"] = sorted(set(r.get("suggested") or []) | {k})
            mapping[n["id"]] = to
        else:
            new_id, i = n["id"], 2
            while new_id in nodes:
                new_id, i = f"{n['id']}-{i}", i + 1
            r = {k: v for k, v in n.items() if k not in ("sources", "outcome")}
            r["id"] = new_id
            nodes[new_id] = r
            rb["nodes"].append(r)
            mapping[n["id"]] = new_id

    # edges: added when the runbook has no such edge between the same two nodes
    have = {(e["type"], e["from"], e["to"]): e for e in rb["edges"]}
    on = None
    for e in g.get("edges") or []:
        a, b = mapping.get(e["from"]), mapping.get(e["to"])
        if not a or not b:
            continue
        k = (e["type"], a, b)
        if k not in have:
            have[k] = {**{x: v for x, v in e.items() if x != "sources"}, "from": a, "to": b}
            rb["edges"].append(have[k])
        if e["type"] == "ON":
            have[k]["incidents"] = have[k].get("incidents", 0) + 1
            on = [a, b]

    # tallies, from the incident's own labels
    outcomes = {}
    for n in g.get("nodes") or []:
        if n.get("type") == "Action" and n["id"] in mapping and n.get("outcome") in OUTCOMES:
            a = nodes[mapping[n["id"]]]
            a.setdefault("counts", {k: 0 for k in OUTCOMES})
            a["counts"][n["outcome"]] = a["counts"].get(n["outcome"], 0) + 1
            outcomes[a["id"]] = n["outcome"]
    resolved = "resolved" in outcomes.values()
    t = _trigger(rb)
    t["incidents"] = t.get("incidents", 0) + 1
    t["resolved_incidents"] = t.get("resolved_incidents", 0) + (1 if resolved else 0)

    # flags for the expert: conflicts (the runbook's value is kept) and values that belong to one incident
    for c in plan.get("conflicts") or []:
        if c["incident_node"] in mapping:
            rb["flags"].append({"kind": "conflict", "node": mapping[c["incident_node"]], "property": c["property"],
                                "runbook_value": c["runbook_value"], "other_value": c["incident_value"],
                                "reason": c["reason"], "at": now})
    for c in plan.get("not_generic") or []:
        if c["incident_node"] in mapping:
            rb["flags"].append({"kind": "not_generic", "node": mapping[c["incident_node"]], "property": c["property"],
                                "value": c["value"], "reason": c["reason"], "at": now})
    rb["updated_at"] = now
    mirror_error = save(rb)

    # the incident: its merged block, then the index, then the review
    g.pop("previous_merge", None)
    g["merged"] = {"runbook": rid, "at": now, "nodes": mapping, "on": on, "outcomes": outcomes, "resolved": resolved}
    lake.put(ingest.key(number, "graph.json"), json.dumps(g, indent=1) + "\n")
    rec = json.loads(lake.get(ingest.key(number)) or "{}")
    ingest.index(rec)
    s = _latest(number, "suggestion")
    rows = []
    for n in g.get("nodes") or []:
        said = ai.get(n["id"])
        rows.append({"incident_node": n["id"], "ai": said, "human": decisions.get(n["id"], said),
                     "decision": _decision(said, decisions, n["id"])})
    review = {"incident": number, "at": now, "suggested_runbook": (s or {}).get("runbook"),
              "chosen_runbook": None if plan["runbook"] is None else rid,
              "runbook_decision": "accepted" if s and s.get("runbook") == plan["runbook"] else "changed",
              "nodes": rows, "reason": reason, "merged_into": rid}
    lake.put(ingest.key(number, f"review-{_stamp()}.json"), json.dumps(review, indent=1) + "\n")
    return {"runbook": rid, "health": health(rb), "mirror_error": mirror_error}


def _decision(said, decisions: dict, nid: str) -> str:
    if nid not in decisions or decisions[nid] == said:
        return "accepted"
    return "rejected" if decisions[nid] == "leave_out" else "changed"


# ------------------------------------------------------------------ learning

def reviews() -> list[dict]:
    out = []
    for k in lake.keys(ingest.INCIDENTS):
        if k.rsplit("/", 1)[-1].startswith("review-"):
            out.append(json.loads(lake.get(k) or "{}"))
    return out


def agreement() -> dict:
    """How often the person kept what the AI suggested: the runbook choice and each node match."""
    rs = reviews()
    rb_ok = sum(r.get("runbook_decision") == "accepted" for r in rs)
    rows = [x for r in rs for x in r.get("nodes") or []]
    node_ok = sum(x.get("decision") == "accepted" for x in rows)
    rate = lambda a, n: round(a / n, 2) if n else None
    return {"reviews": len(rs), "runbook": {"accepted": rb_ok, "of": len(rs), "rate": rate(rb_ok, len(rs))},
            "nodes": {"accepted": node_ok, "of": len(rows), "rate": rate(node_ok, len(rows))}}
