"""Step 3: the sources' newest clean loads made into one estate and written to Falkor (the process note, "Step 3,
into Falkor").

1. Inputs: each source's newest load whose report is clean (collection/adapters.py). A load that isn't clean never
   reaches the graph.
2. Identity: a record's id within its source is already one thing.
3. Matching, by the AI (prompts/estate/match.md), per family of types that sources describe in common (components,
   teams, people): which records are one thing, each group with a reason and sure or unsure. The last build's groups
   stand (an unsure one waits for a person; one a person said is wrong is split); only records new since then go to the
   model, which may also join them to a standing group. Code checks every record lands in exactly one group.
4. Contradictions, by the AI (prompts/estate/settle.md), for each group of more than one record: only those across
   the sources' lanes that change who acts and that the trust table can't settle. A group whose records haven't
   changed keeps its last look.
5. Assembly, by code: one node per group; for each kind of fact the trusted source's values and links are shown and
   the others kept beside them (the trust table, `estate/trust/trust-<UTC>.json`, editable; the default is TRUST);
   a person's decisions applied. Then written to Falkor by difference (storage/estate_graph.py).

Each build is kept in the lake, `estate/build-<UTC>/`: inputs.json (the loads used), groups.json, settled.json,
trust.json, estate.json and summary.json. A person's decisions are `estate/decisions/decision-<UTC>.json`.
Opus by default, the user's choice; LORE_ESTATE_MODEL overrides it.
"""
from __future__ import annotations

import hashlib
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable

from .. import config
from ..collection import adapters
from ..storage import estate_graph, lake
from . import gateway

PROMPTS = config.PROMPTS_DIR / "estate"
MATCH_PROMPT, SETTLE_PROMPT, MEASURE_PROMPT = PROMPTS / "match.md", PROMPTS / "settle.md", PROMPTS / "measure.md"
SIGNAL_KIND_PROMPT = PROMPTS / "signal_kind.md"
MARK = "\n\n=== THE RECORDS ===\n\n"
FAMILIES = ["service", "team", "person"]   # what the AI matches across sources: services, teams, people
ORDER = ["servicenow_cmdb", "workday", "pagerduty", "itsi"]   # which source's record names a group, and its key
LINKS_SHOWN = 10


def kind(rec: dict) -> str | None:
    return (rec.get("fields") or {}).get("kind")


def family(rec: dict) -> str | None:
    """Which records the AI may match with this one: any service with any service (sources disagree on the kind),
    teams with teams, people with people. Anything else stands alone."""
    if rec["type"] == "Service":
        return "service"
    return kind(rec) if rec["type"] == "Contact" and kind(rec) in ("team", "person") else None


def _rank(rec: dict) -> tuple:
    return (ORDER.index(rec["source"]) if rec["source"] in ORDER else len(ORDER), rec["id"])


# --- inputs ------------------------------------------------------------------------------------------------------------

def inputs() -> dict[str, tuple[str, dict]]:
    """Each source's newest clean load: its name and its mapped records."""
    out = {}
    for s in adapters.SOURCES:
        base, _ = adapters.SOURCES[s]
        for st in reversed(adapters.loads(s)):
            rep = lake.get(f"{base}/mapped-{st}/load-report.json")
            if rep and json.loads(rep).get("ok"):
                out[s] = (f"mapped-{st}", json.loads(lake.get(f"{base}/mapped-{st}/mapped.json")))
                break
    return out


def records(inp: dict[str, tuple[str, dict]]) -> tuple[dict[str, dict], list[dict]]:
    recs, edges = {}, []
    for s, (_, m) in inp.items():
        for n in m["nodes"]:
            recs[n["id"]] = {"id": n["id"], "source": s, "type": n["type"], "name": n["name"], "fields": n.get("fields") or {}}
        for e in m["edges"]:
            edges.append({**e, "source": s})
    return recs, edges


def _short(v: Any, n: int = 80) -> str:
    s = v if isinstance(v, str) else json.dumps(v, default=str)
    return s if len(s) <= n else s[:n - 3] + "..."


def links(recs: dict[str, dict], edges: list[dict], name_of: Callable[[str], str] | None = None) -> dict[str, list[str]]:
    """Each record's links, in words: "-> DEPENDS_ON pgsql-prod-01", "<- BELONGS_TO Team A"."""
    name_of = name_of or (lambda i: recs[i]["name"] if i in recs else i)
    out: dict[str, list[str]] = {}

    def end(v: Any) -> str:
        return f"{v['name']} (by name)" if isinstance(v, dict) else name_of(v)

    for e in edges:
        if isinstance(e["from"], str):
            out.setdefault(e["from"], []).append(f"-> {e['type']} {end(e['to'])}")
        if isinstance(e["to"], str):
            out.setdefault(e["to"], []).append(f"<- {e['type']} {end(e['from'])}")
    return out


def line(rec: dict, ls: list[str]) -> str:
    fields = "; ".join(f"{k}={_short(v)}" for k, v in rec["fields"].items() if not isinstance(v, (dict, list)))
    shown = sorted(set(ls))
    more = f" (+{len(shown) - LINKS_SHOWN} more)" if len(shown) > LINKS_SHOWN else ""
    return (f"- {rec['id']} | {rec['source']} | {rec['type']} | {rec['name']}"
            + (f" | {fields}" if fields else "") + (f" | links: {', '.join(shown[:LINKS_SHOWN])}{more}" if shown else ""))


# --- the lake ----------------------------------------------------------------------------------------------------------

def builds() -> list[str]:
    return sorted({k.split("/")[1] for k in lake.keys("estate/build-")})


def last_build() -> dict | None:
    b = builds()
    if not b:
        return None
    get = lambda f: json.loads(lake.get(f"estate/{b[-1]}/{f}") or "null")   # noqa: E731
    return {"name": b[-1], "groups": get("groups.json") or [], "settled": get("settled.json") or {},
            "measured": get("measured.json") or {}, "signal_kinds": get("signal_kinds.json") or {},
            "summary": get("summary.json")}


def decisions() -> dict[str, dict]:
    """A person's decisions, the latest winning, by (kind, key, about): match: same | different (an unsure match);
    ask: the option chosen in a contradiction; alias: a name a person added to a thing; verify: yes | no, by whom, with
    the card's facts as they were verified."""
    out = {}
    for k in sorted(lake.keys("estate/decisions/")):
        d = json.loads(lake.get(k))
        out[json.dumps([d["kind"], d["key"], d.get("about")])] = d
    return out


def decide(kind: str, key: str, value: str, about: str | None = None, by: str | None = None) -> str:
    if kind not in ("match", "ask", "alias", "alias_off", "verify", "not_this") \
            or (kind == "match" and value not in ("same", "different")) \
            or (kind == "ask" and not about) or (kind in ("alias", "alias_off") and not value.strip()) \
            or (kind == "verify" and (value not in ("yes", "no") or not (by or "").strip())) \
            or (kind == "not_this" and (value not in ("yes", "no") or not about)):
        raise ValueError("a decision is a match (same | different), an ask (about, the option chosen), an alias (a name, "
                         "added or taken off), a verify (yes | no, by whom) or a not_this (yes | no, about the record)")
    removed = kind == "alias_off"
    if kind in ("alias", "alias_off"):   # one decision per alias: the latest says whether it stands
        kind, value, about = "alias", value.strip(), value.strip().casefold()
    d = {"kind": kind, "key": key, "about": about, "value": value, "by": (by or "").strip() or None}
    if removed:
        d["removed"] = True
    if kind == "verify":
        b = builds()
        est = json.loads(lake.get(f"estate/{b[-1]}/estate.json") or "null") if b else None
        if not est or not any(n["id"] == key for n in est["nodes"]):
            raise ValueError(f"{key} isn't in the estate")
        d.update(facts=facts(est, key))   # what was verified, so a later change lapses it
    stamp = adapters.now()
    lake.put(f"estate/decisions/decision-{stamp}.json", json.dumps({**d, "when": stamp}))
    return stamp


def facts(est: dict, key: str) -> dict:
    """What a card shows, as a person verifies it: the thing's type and name, its fields and its links."""
    n = next(x for x in est["nodes"] if x["id"] == key)
    name = {x["id"]: x["name"] for x in est["nodes"]}
    links = sorted([f"{e['type']} {name.get(e['to'], e['to'])}" for e in est["edges"] if e["from"] == key]
                   + [f"{name.get(e['from'], e['from'])} {e['type']}" for e in est["edges"] if e["to"] == key])
    return {"type": n["type"], "name": n["name"], "fields": {f: n.get(f) for f in sorted(n.get("basis", {}))}, "links": links}


def changed(was: dict, now: dict) -> list[str]:
    """What changed on a card since it was verified, one line each (empty: nothing)."""
    out = [f"{k} {was[k]} → {now[k]}" for k in ("type", "name") if was[k] != now[k]]
    show = lambda v: v if isinstance(v, str) else json.dumps(v, default=str)
    for f in sorted(set(was["fields"]) | set(now["fields"])):
        a, b = was["fields"].get(f), now["fields"].get(f)
        if json.dumps(a, sort_keys=True, default=str) != json.dumps(b, sort_keys=True, default=str):
            out.append(f"{f.replace('_', ' ')} {show(a) if a is not None else '(none)'} → {show(b) if b is not None else '(none)'}")
    out += [f"link gone: {l}" for l in was["links"] if l not in now["links"]]
    out += [f"link added: {l}" for l in now["links"] if l not in was["links"]]
    return out


def _decision(ds: dict, kind: str, key: str, about: str | None = None) -> str | None:
    d = ds.get(json.dumps([kind, key, about]))
    return d["value"] if d else None


# --- aliases ---------------------------------------------------------------------------------------------------------

def not_this(ds: dict, key: str) -> dict[str, dict]:
    """The records a person said are not this thing (and haven't taken back): record id -> their decision."""
    return {d["about"]: d for d in ds.values() if d["kind"] == "not_this" and d["key"] == key and d["value"] == "yes"}


def alias_names(g: dict, recs: dict[str, dict], ds: dict) -> list[str]:
    """Every name a group goes by: its aliases, its records' names, and those a person added."""
    return [a["name"] for a in aliases(g, recs, ds)]


def aliases(g: dict, recs: dict[str, dict], ds: dict) -> list[dict]:
    """A group's aliases, each with where it came from: kept from before, from a source's record, or added by a person.
    The first name seen for each spelling (ignoring case) is kept."""
    out: dict[str, dict] = {}
    off = {d["value"].casefold() for d in ds.values() if d["kind"] == "alias" and d["key"] == g["key"] and d.get("removed")}
    split = {recs[i]["name"].casefold() for i in not_this(ds, g["key"]) if i in recs}
    for i in g["ids"]:   # the records' own names first, so each knows its record
        if i in recs:
            out.setdefault(recs[i]["name"].casefold(), {"name": recs[i]["name"], "source": recs[i]["source"], "record": i})
    for a in g.get("aliases", []):
        if a.get("source") != "person" and a["name"].casefold() not in split:
            out.setdefault(a["name"].casefold(), a)
    for d in ds.values():
        if d["kind"] == "alias" and d["key"] == g["key"] and not d.get("removed"):
            out.setdefault(d["value"].casefold(), {"name": d["value"], "source": "person", "by": d.get("by")})
    return sorted((a for k, a in out.items() if k not in off), key=lambda a: a["name"].casefold())


# --- matching ------------------------------------------------------------------------------------------------------------

MATCH_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["groups"], "properties": {"groups": {
    "type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["ids", "join", "sure", "reason"],
                               "properties": {"ids": {"type": "array", "items": {"type": "string"}},
                                              "join": {"type": "string"}, "sure": {"type": "boolean"},
                                              "reason": {"type": "string"}}}}}}


def _key(ids: list[str], recs: dict[str, dict]) -> str:
    return min(ids, key=lambda i: _rank(recs[i]))


def match(fam: str, recs: dict[str, dict], ls: dict[str, list[str]], previous: list[dict], ds: dict) -> list[dict]:
    """One family's groups: those that stand (a person's decision, or sure last time), and the AI's for the rest."""
    ids = {i for i, r in recs.items() if family(r) == fam}
    fixed, placed = [], set()
    # a person's "not this": the record leaves that thing; taken back, it returns to it
    banned = {(i, d["key"]) for d in ds.values() if d["kind"] == "not_this" and d["value"] == "yes" for i in [d["about"]]}
    back = {d["about"]: d["key"] for d in ds.values() if d["kind"] == "not_this" and d["value"] == "no"}
    keys = {g["key"] for g in previous}
    for g in previous:
        members = [i for i in g["ids"] if i in ids and i not in placed and (i, g["key"]) not in banned
                   and not (back.get(i) in keys and back.get(i) != g["key"] and len(g["ids"]) == 1)]
        members += [i for i, k in back.items() if k == g["key"] and i in ids and i not in placed and i not in members
                    and (i, k) not in banned]
        if not members:
            continue
        d = _decision(ds, "match", g["key"])
        if d == "different" and len(members) > 1:
            for i in members:
                fixed.append({"key": i, "ids": [i], "sure": True, "reason": "a person said these are different",
                              "by": "person"})
        else:   # an unsure group stands too, waiting for a person, so it isn't asked again (and answered differently)
            fixed.append({**g, "ids": members, "by": "person" if d == "same" else g.get("by", "ai")})
        placed.update(members)
    open_ids = sorted(ids - placed, key=lambda i: _rank(recs[i]))
    if not open_ids:
        return fixed
    if len(ids) < 2:
        return fixed + [{"key": i, "ids": [i], "sure": True, "reason": "nothing else like it", "by": "code"} for i in open_ids]
    standing = {g["key"]: g for g in fixed}
    told = [f"- {i} is not {k} ({', '.join(recs[x]['name'] for x in standing[k]['ids'])})" for i, k in sorted(banned)
            if i in open_ids and k in standing]
    task = (f"Family: {fam}.\n\n## Existing groups (they stand; join one by its key)\n"
            + ("\n".join(f"- {g['key']}: " + "; ".join(f"{recs[i]['name']} ({recs[i]['source']} {recs[i]['type']})"
                                                       for i in g["ids"]) for g in fixed) or "(none)")
            + ("\n\n## A person said these records are not these things (never join them)\n" + "\n".join(told) if told else "")
            + MARK + "## Open records (each goes in exactly one group)\n"
            + "\n".join(line(recs[i], ls.get(i, [])) for i in open_ids))
    reply = gateway.ask("estate", gateway.prompt(MATCH_PROMPT, task=task), schema=MATCH_SCHEMA, mark=MARK, kind="estate.match",
                        check=lambda reply: _problems(reply, open_ids, standing, banned))
    # what is still wrong after the re-ask is flagged for a person, never fixed: a group with a problem joins nothing
    # and is unsure, with the problem in its reason; a record in two groups is in neither, waiting
    groups = list(fixed)
    doubled = {i for i, n in Counter(i for g in reply["groups"] for i in g["ids"]).items() if n > 1}
    taken = set()
    for g in reply["groups"]:
        members = [i for i in g["ids"] if i in open_ids and i not in doubled]
        if not members:
            continue
        taken.update(members)
        problems = [f"the AI put {i} with these, but it is not an open record" for i in g["ids"] if i not in open_ids]
        if g["join"] and g["join"] not in standing:
            problems.append(f"the AI joined these to {g['join']}, which is not a group")
        banned_here = [i for i in members if (i, g["join"]) in banned]
        if banned_here:
            problems.append(f"the AI joined these to {g['join']}, which a person said {', '.join(banned_here)} is not")
        if g["join"] in standing and not problems:
            standing[g["join"]]["ids"] = standing[g["join"]]["ids"] + members
            standing[g["join"]]["reason"] += f"; joined: {g['reason']}"
            continue
        k = _key(members, recs)
        k = f"{k}:split" if k in standing else k   # a record split off from the thing it named keeps that thing's key apart
        groups.append({"key": k, "ids": members, "sure": bool(g["sure"]) and not problems,
                       "reason": "; ".join([g["reason"]] + problems), "by": "ai"})
    for i in open_ids:
        if i not in taken:
            groups.append({"key": f"{i}:split" if i in standing else i, "ids": [i], "sure": False,
                           "reason": "the AI put it in two groups" if i in doubled else "the AI didn't place it", "by": "code"})
    return groups


def _problems(reply: dict, open_ids: list[str], standing: dict[str, dict], banned: set[tuple[str, str]]) -> list[str]:
    """What is wrong with the AI's match, by the rules the task states: every open record in exactly one group, only
    open records, joins only to existing groups, and never a join a person forbade."""
    seen, problems = set(), []
    for g in reply["groups"]:
        for i in g["ids"]:
            if i not in open_ids:
                problems.append(f"{i} is not an open record")
            elif i in seen:
                problems.append(f"{i} is in two groups")
            seen.add(i)
            if (i, g["join"]) in banned:
                problems.append(f"{i} is not {g['join']}: a person said so")
        if g["join"] and g["join"] not in standing:
            problems.append(f"{g['join']} is not an existing group's key")
    missing = [i for i in open_ids if i not in seen]
    if missing:
        problems.append("not placed: " + ", ".join(missing))
    return problems


# --- settling --------------------------------------------------------------------------------------------------------

SETTLE_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["things"], "properties": {"things": {
    "type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["key", "ask"], "properties": {
        "key": {"type": "string"},
        "ask": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["about", "options", "why"],
                                           "properties": {"about": {"type": "string"},
                                                          "options": {"type": "array", "items": {"type": "string"}},
                                                          "why": {"type": "string"}}}}}}}}}
SETTLE_V = 2   # what settling asks for; a group settled under another version is settled again


def _signature(g: dict, recs: dict[str, dict], ls: dict[str, list[str]], table: list[dict]) -> str:
    return gateway.stable_hash([SETTLE_V, table, [[recs[i], sorted(set(ls.get(i, [])))] for i in sorted(g["ids"])]])


def settle(groups: list[dict], recs: dict[str, dict], ls: dict[str, list[str]], previous: dict,
           table: list[dict]) -> dict[str, dict]:
    """The AI's look, for every group of more than one record, for contradictions across the sources' lanes that
    change who acts; a group whose records haven't changed keeps its last look."""
    out, todo = {}, []
    for g in groups:
        if len(g["ids"]) < 2:
            continue
        sig = _signature(g, recs, ls, table)
        old = previous.get(g["key"])
        if old and old.get("signature") == sig:
            out[g["key"]] = old
        else:
            todo.append((g, sig))
    if not todo:
        return out
    lanes = "\n".join(f"- {t['label']}: " + " > ".join(t["sources"]) for t in table)
    task = (f"## Which source is trusted, per kind of fact\n{lanes}" + MARK
            + "\n\n".join(f"### {g['key']}\n" + "\n".join(line(recs[i], ls.get(i, [])) for i in sorted(g["ids"], key=lambda i: _rank(recs[i])))
                          for g, _ in todo))
    reply = gateway.ask("estate", gateway.prompt(SETTLE_PROMPT, task=task), schema=SETTLE_SCHEMA, mark=MARK, kind="estate.settle")
    sigs = {g["key"]: sig for g, sig in todo}
    for t in reply["things"]:
        if t["key"] in sigs:
            out[t["key"]] = {"ask": t["ask"], "signature": sigs[t["key"]]}
    return out


# --- which KPI measures an agreement ----------------------------------------------------------------------------------

MEASURE_SCHEMA = {"type": "object", "properties": {"agreements": {"type": "array", "items": {
    "type": "object", "properties": {"agreement": {"type": "string"}, "signal": {"type": "string"},
                                     "sure": {"type": "boolean"}, "reason": {"type": "string"}},
    "required": ["agreement", "signal", "sure", "reason"], "additionalProperties": False}}},
    "required": ["agreements"], "additionalProperties": False}
NOT_MEASURED = "not measured"


def measure(est: dict, previous: dict) -> dict:
    """The AI's pick, for each agreement, of the KPI that measures it (no source gives this link). Asked again only
    when the agreements or the KPIs on offer have changed."""
    nodes = {n["id"]: n for n in est["nodes"]}
    agreements = [n for n in est["nodes"] if n["type"] == "Agreement"]
    if not agreements:
        return {}
    parent = {e["from"]: e["to"] for e in est["edges"] if e["type"] == "BELONGS_TO"}

    def chain(i: str) -> str:
        seen, out = set(), []
        while i in parent and i not in seen:
            seen.add(i)
            i = parent[i]
            out.append(nodes[i]["name"])
        return f" (part of {' > '.join(out)})" if out else ""
    governs = {}
    for e in est["edges"]:
        if e["type"] == "GOVERNED_BY":
            governs.setdefault(e["to"], []).append(nodes[e["from"]]["name"] + chain(e["from"]))
    fields = lambda n, fs: "; ".join(f"{f}={_short(n[f])}" for f in fs if n.get(f) not in (None, ""))   # noqa: E731
    task = ("## Agreements\n" + "\n".join(
        f"- {a['id']} | {a['name']} | {fields(a, ['kind', 'obligation', 'metric', 'threshold'])} | governs: "
        + (", ".join(governs.get(a["id"], [])) or "(nothing)") for a in agreements)
        + "\n\n## KPIs\n" + "\n".join(
        f"- {e['to']} | {nodes[e['to']]['name']} | {fields(nodes[e['to']], ['unit', 'thresholds'])} | on "
        + nodes[e["from"]]["name"] + chain(e["from"]) for e in est["edges"] if e["type"] == "HAS"))
    sig = hashlib.sha256(task.encode()).hexdigest()[:16]
    if previous.get("signature") == sig:
        return previous
    reply = gateway.ask("estate", gateway.prompt(MEASURE_PROMPT, task=task), schema=MEASURE_SCHEMA, mark=MARK, kind="estate.measure")
    ids = {a["id"] for a in agreements}
    picks = {r["agreement"]: r for r in reply["agreements"] if r["agreement"] in ids
             and (not r["signal"] or nodes.get(r["signal"], {}).get("type") == "Signal")}
    return {"signature": sig, "picks": picks}


def apply_measure(est: dict, measured: dict, ds: dict) -> None:
    """A sure pick, or one a person chose, is a link; an unsure one is asked on the agreement's card."""
    nodes = {n["id"]: n for n in est["nodes"]}
    for a, r in (measured.get("picks") or {}).items():
        if a not in nodes or r["signal"] not in nodes:
            continue   # no KPI measures it: nothing to ask, the card says "not measured"
        option = f"{nodes[r['signal']]['name']} (KPI)"
        chose = _decision(ds, "ask", a, "measured by")
        if r["sure"] or chose:
            if chose == option or (not chose and r["sure"]):
                est["edges"].append({"type": "MEASURED_BY", "from": a, "to": r["signal"], "sources": ["ai"],
                                     "properties": {"reason": r["reason"]}, "trusted": True})
            if chose:   # keep the settled ask on the card, as for any other
                nodes[a]["asks"].append({"about": "measured by", "options": [option, NOT_MEASURED],
                                         "why": r["reason"], "choice": chose, "single": True})
            continue
        nodes[a]["asks"].append({"about": "measured by", "options": [option, NOT_MEASURED],
                                 "why": r["reason"], "choice": None, "single": True})
        nodes[a]["waiting"] += 1


# --- what kind of signal ----------------------------------------------------------------------------------------------

SIGNAL_KIND_SCHEMA = {"type": "object", "properties": {"signals": {"type": "array", "items": {
    "type": "object", "properties": {"signal": {"type": "string"}, "kind": {"type": "string", "enum": ["kpi", "state", "change"]},
                                     "reason": {"type": "string"}},
    "required": ["signal", "kind", "reason"], "additionalProperties": False}}},
    "required": ["signals"], "additionalProperties": False}


def signal_kinds(est: dict, previous: dict) -> dict:
    """The AI's call on each signal's kind (a measure, a yes/no or status, or a change): a monitoring tool stores them
    all as numbers and doesn't say. Asked again only when the signals have changed."""
    nodes = {n["id"]: n for n in est["nodes"]}
    on = {e["to"]: nodes[e["from"]]["name"] for e in est["edges"] if e["type"] == "HAS"}
    sigs = [n for n in est["nodes"] if n["type"] == "Signal"]
    if not sigs:
        return {}
    show = lambda n, fs: "; ".join(f"{f}={_short(n[f], 160)}" for f in fs if n.get(f) not in (None, "", []))   # noqa: E731
    task = "## Signals\n" + "\n".join(f"- {n['id']} | {n['name']} | on {on.get(n['id'], '?')} | "
                                        + show(n, ["unit", "thresholds", "description"]) for n in sigs)
    sig = hashlib.sha256(task.encode()).hexdigest()[:16]
    if previous.get("signature") == sig:
        return previous
    reply = gateway.ask("estate", gateway.prompt(SIGNAL_KIND_PROMPT, task=task), schema=SIGNAL_KIND_SCHEMA, mark=MARK, kind="estate.signal_kind")
    return {"signature": sig, "kinds": {r["signal"]: {"kind": r["kind"], "reason": r["reason"]}
                                        for r in reply["signals"] if r["signal"] in nodes}}


def apply_signal_kinds(est: dict, judged: dict) -> None:
    """Where the AI's kind differs from the source's, the card shows the AI's, tagged as the AI's, with the source's
    beside it."""
    nodes = {n["id"]: n for n in est["nodes"]}
    for i, j in (judged.get("kinds") or {}).items():
        n = nodes.get(i)
        if not n or n.get("kind") == j["kind"]:
            continue
        said = {b["source"]: n.get("kind") for f, b in n["basis"].items() if f == "kind"}
        n["by_source"]["kind"] = {**said, "ai": j["kind"]}
        n["kind"] = j["kind"]
        n["basis"]["kind"] = {"source": "ai", "trusted": True, "why": j["reason"]}


# --- assembly ----------------------------------------------------------------------------------------------------------

TRUST = [   # the default: which source is trusted for each kind of fact, then the fallbacks, in order
    {"fact": "exists", "label": "What exists, its kind, tier, lifecycle", "sources": ["servicenow_cmdb", "itsi", "pagerduty"]},
    {"fact": "relationships", "label": "Relationships: belongs to, depends on, runs on", "sources": ["servicenow_cmdb"]},
    {"fact": "owner", "label": "Who owns it", "sources": ["servicenow_cmdb", "pagerduty"]},
    {"fact": "signals", "label": "Signals: KPIs and thresholds", "sources": ["itsi"]},
    {"fact": "people", "label": "People: name, role, email, still employed", "sources": ["workday", "servicenow_cmdb"]},
    {"fact": "teams", "label": "Teams and who is in them", "sources": ["workday", "servicenow_cmdb", "pagerduty"]},
    {"fact": "paging", "label": "Who is told and when: notify rules, rotas", "sources": ["pagerduty"]},
]


def node_fact(rec: dict) -> str:
    """Which kind of fact a thing is, for the trust table."""
    t, k = rec["type"], kind(rec)
    if t == "Signal":
        return "signals"
    if t == "Contact":
        return {"person": "people", "team": "teams"}.get(k, "paging")
    if t == "Rule" and k == "notify":
        return "paging"
    return "exists"


def trust() -> list[dict]:
    """The trust table in use: the newest a person saved (estate/trust/trust-<UTC>.json), else the default."""
    ks = sorted(lake.keys("estate/trust/"))
    if not ks:
        return TRUST
    labels = {r["fact"]: r["label"] for r in TRUST}   # a saved table keeps its order; the words are the current ones
    return [{**r, "label": labels.get(r["fact"], r["label"])} for r in json.loads(lake.get(ks[-1]))]


def save_trust(table: list[dict]) -> str:
    facts = {t["fact"] for t in TRUST}
    if {t.get("fact") for t in table} != facts or any(not isinstance(t.get("sources"), list) for t in table):
        raise ValueError("the trust table has one row per kind of fact, each with its sources in order")
    labels = {t["fact"]: t["label"] for t in TRUST}
    stamp = adapters.now()
    lake.put(f"estate/trust/trust-{stamp}.json", json.dumps(
        [{"fact": t["fact"], "label": labels[t["fact"]], "sources": [s for s in t["sources"] if s in adapters.SOURCES]}
         for t in table], indent=1))
    return stamp


def link_fact(edge_type: str, frm: dict) -> str:
    """Which kind of fact a link is, for the trust table; `frm` is the thing it runs from."""
    if edge_type in ("NOTIFIES_VIA", "NOTIFIES", "ON_ROTA") or (frm["type"] == "Contact" and frm.get("kind") == "rota"):
        return "paging"
    if edge_type == "HAS" or frm["type"] == "Signal":
        return "signals"
    if frm["type"] == "Contact":
        return "teams"
    if edge_type in ("OWNED_BY", "HEADED_BY"):
        return "owner"
    return "relationships"


def assemble(groups: list[dict], settled: dict[str, dict], recs: dict[str, dict], edges: list[dict], ds: dict,
             table: list[dict] | None = None) -> dict:
    """One node per group: for each kind of fact, the trusted source's values and links are shown, and the others are
    kept beside them (the trust table); a gap in the trusted source falls back to the next, marked. The sources' links
    are joined onto the groups."""
    order = {t["fact"]: t["sources"] for t in (table or trust())}

    def ranked(fact: str, sources) -> list[str]:
        listed = order.get(fact, [])
        return sorted(sources, key=lambda s: listed.index(s) if s in listed else len(listed) + ORDER.index(s))

    key_of = {i: g["key"] for g in groups for i in g["ids"]}
    ls_count: dict[str, list] = {}
    for e in edges:
        for end_ in (e["from"], e["to"]):
            if isinstance(end_, str):
                ls_count.setdefault(end_, []).append(e["type"])
    nodes = {}
    for g in groups:
        members = sorted(g["ids"], key=lambda i: _rank(recs[i]))
        fact = node_fact(recs[members[0]])
        lead_src = ranked(fact, {recs[i]["source"] for i in members})[0]
        # the trusted source may hold the thing twice (a duplicate): its record whose name the most sources share leads
        names_said = [recs[i]["name"].casefold() for i in members]
        lead = max((recs[i] for i in members if recs[i]["source"] == lead_src),
                   key=lambda r: (names_said.count(r["name"].casefold()), len(ls_count.get(r["id"], ())), -_rank(r)[0]))
        values: dict[str, dict[str, Any]] = {}
        for i in members:
            for f, v in recs[i]["fields"].items():
                if not (v is None or v == "" or v == [] or v == {}):
                    values.setdefault(f, {})[recs[i]["source"]] = v
        shown, basis = {}, {}
        for f, vs in values.items():
            src = ranked(fact, vs)[0]
            shown[f] = vs[src]
            basis[f] = {"source": src, "trusted": src == order.get(fact, [None])[0] if order.get(fact) else False}
        asks = [{**a, "choice": _decision(ds, "ask", g["key"], a["about"])} for a in settled.get(g["key"], {}).get("ask", [])]
        decision = _decision(ds, "match", g["key"]) if len(members) > 1 else None
        nodes[g["key"]] = {
            "id": g["key"], "type": lead["type"], "name": lead["name"],
            **{f: v for f, v in shown.items() if f not in ("id", "type", "name")},
            "sources": sorted({recs[i]["source"] for i in members}), "records": members,
            "names": sorted({recs[i]["name"] for i in members}), "named_by": lead_src,
            "aliases": [a for a in g.get("aliases", []) if a["name"] != lead["name"]],
            "not_this": [{"record": i, "name": recs[i]["name"] if i in recs else i, "source": recs[i]["source"] if i in recs else None,
                          "by": d.get("by"), "when": d.get("when")} for i, d in not_this(ds, g["key"]).items()],
            "trusted": lead_src == (order.get(fact) or [None])[0],
            "by_source": {f: vs for f, vs in values.items() if len({json.dumps(x, sort_keys=True) for x in vs.values()}) > 1},
            "match": {"sure": g["sure"] or decision == "same", "reason": g["reason"], "by": g.get("by"),
                      "decided": decision} if len(members) > 1 else None,
            "asks": asks, "basis": basis}
    by_name: dict[str, list[str]] = {}
    for g in groups:
        for a in set(alias_names(g, recs, ds)):
            by_name.setdefault(a.casefold(), []).append(g["key"])
    joined: dict[tuple, dict] = {}
    unresolved = 0

    def end(v: Any) -> str | None:
        if isinstance(v, str):
            return key_of.get(v)
        want = v.get("type")
        want = set(want if isinstance(want, list) else [want]) if want else None
        hits = sorted({k for k in by_name.get(str(v["name"]).casefold(), [])
                       if not want or nodes[k]["type"] in want or "component" in want})
        return hits[0] if len(hits) == 1 else None

    for e in edges:
        a, b = end(e["from"]), end(e["to"])
        if not a or not b:
            unresolved += 1
            continue
        if a == b:
            continue
        k = (e["type"], a, b)
        j = joined.setdefault(k, {"type": e["type"], "from": a, "to": b, "sources": [], "properties": {}})
        if e["source"] not in j["sources"]:
            j["sources"].append(e["source"])
        for k, v in (e.get("properties") or {}).items():   # the same link said twice with different values keeps both
            had = j["properties"].get(k)
            if had is None or had == v:
                j["properties"][k] = v
            else:
                vs = had if isinstance(had, list) else [had]
                j["properties"][k] = vs if v in vs else sorted(vs + [v], key=str)
    # per thing and kind of link, only the most trusted source that gives any such link is shown; a source the table
    # doesn't list for that fact isn't shown at all. The rest are kept on the thing, as what the other sources say.
    lanes: dict[tuple, list[dict]] = {}
    for j in joined.values():
        lanes.setdefault((j["from"], j["type"], link_fact(j["type"], nodes[j["from"]])), []).append(j)
    shown_links, others = [], {}
    for (frm, typ, fact), js in lanes.items():
        listed = order.get(fact, [])
        given = [s for s in listed if any(s in j["sources"] for j in js)]
        for j in js:
            if given and given[0] in j["sources"]:
                shown_links.append({**j, "trusted": given[0] == listed[0]})
            else:
                others.setdefault(frm, []).append({"type": typ, "to": nodes[j["to"]]["name"], "sources": j["sources"]})
    sch = adapters.schema()
    look = lambda n: f"{n['type']} · {n['kind']}" if n.get("kind") else n["type"]   # noqa: E731
    given: dict[str, set] = {}   # the fields some source gives, per type and kind
    for n in nodes.values():
        given.setdefault(look(n), set()).update(n["basis"])
    gaps = {}                    # fields no source gives for a type and kind at all: a gap in the sources
    for n in nodes.values():
        want = [f for f in adapters.expected(n["type"], n.get("kind"), sch) if f not in ("name", "kind")]
        lacking = [f for f in want if f not in given[look(n)]]
        if lacking:
            gaps[look(n)] = lacking
    for n in nodes.values():
        n["other_links"] = others.get(n["id"], [])
        # every field its kind expects that has no value: the card shows it as tbd (the graph keeps it empty)
        n["missing"] = [f for f in adapters.expected(n["type"], n.get("kind"), sch)
                        if f not in ("name", "kind") and f not in n["basis"]]
        n["waiting"] = sum(1 for a in n["asks"] if not a["choice"]) + (1 if n["match"] and not n["match"]["sure"]
                                                                       and not n["match"]["decided"] else 0)
    est = {"nodes": list(nodes.values()), "edges": shown_links, "unresolved_links": unresolved,
           "gaps": dict(sorted(gaps.items()))}
    mark_verified(est, ds)
    return est


def mark_verified(est: dict, ds: dict) -> None:
    """A person's verify stands while the card shows what they verified; any change lapses it."""
    for n in est["nodes"]:
        d = ds.get(json.dumps(["verify", n["id"], None]))
        n["verified"] = ({"by": d["by"], "when": d["when"], "changed": changed(d["facts"], facts(est, n["id"]))}
                         if d and d["value"] == "yes" else None)


# --- one build ---------------------------------------------------------------------------------------------------------

def build(progress: Callable[[str], None] = lambda s: None) -> dict:
    """Make the estate from the sources' newest clean loads and write it to Falkor. Returns the build's summary."""
    inp = inputs()
    if not inp:
        raise ValueError("no source has a clean load yet")
    recs, edges = records(inp)
    ls = links(recs, edges)
    prev = last_build() or {"groups": [], "settled": {}}
    ds = decisions()
    table = trust()
    progress("matching")
    with ThreadPoolExecutor(len(FAMILIES)) as pool:
        futs = [pool.submit(match, f, recs, ls, prev["groups"], ds) for f in FAMILIES]
        groups = [g for fut in futs for g in fut.result()]
    grouped = {i for g in groups for i in g["ids"]}
    groups += [{"key": i, "ids": [i], "sure": True, "reason": "only one source has this kind of thing", "by": "code"}
               for i in sorted(recs) if i not in grouped]
    for g in groups:   # an unsure group's names aren't aliases until a person says it's one thing
        g["aliases"] = aliases(g, recs, ds) if (g["sure"] or _decision(ds, "match", g["key"]) == "same") else g.get("aliases", [])
    progress("settling")
    key_of = {i: g["key"] for g in groups for i in g["ids"]}
    group_name = {g["key"]: recs[_key(g["ids"], recs)]["name"] for g in groups}
    gls = links(recs, edges, lambda i: group_name.get(key_of.get(i, ""), recs[i]["name"] if i in recs else i))
    by_family: dict[str, list[dict]] = {}
    for g in groups:
        by_family.setdefault(family(recs[g["ids"][0]]) or "other", []).append(g)
    with ThreadPoolExecutor(len(by_family)) as pool:
        futs = [pool.submit(settle, gs, recs, gls, prev["settled"], table) for gs in by_family.values()]
        settled = {k: v for fut in futs for k, v in fut.result().items()}
    estate = assemble(groups, settled, recs, edges, ds, table)
    progress("measuring")
    judged = signal_kinds(estate, prev.get("signal_kinds") or {})
    apply_signal_kinds(estate, judged)
    measured = measure(estate, prev.get("measured") or {})
    apply_measure(estate, measured, ds)
    mark_verified(estate, ds)
    progress("writing")
    written = estate_graph.get().write(estate)
    stamp = adapters.now()
    multi = [n for n in estate["nodes"] if n["match"]]
    summary = {"build": f"build-{stamp}", "loads": {s: v[0] for s, v in inp.items()}, "records": len(recs),
               "things": len(estate["nodes"]), "links": len(estate["edges"]), "unresolved_links": estate["unresolved_links"],
               "matched": len(multi), "unsure": sum(1 for n in multi if not n["match"]["sure"]),
               "asks": sum(1 for n in estate["nodes"] for a in n["asks"] if not a["choice"]), "written": written,
               "gaps": estate["gaps"]}
    folder = f"estate/build-{stamp}"
    lake.put(f"{folder}/inputs.json", json.dumps(summary["loads"], indent=1))
    lake.put(f"{folder}/trust.json", json.dumps(table, indent=1))
    lake.put(f"{folder}/groups.json", json.dumps(groups, indent=1))
    lake.put(f"{folder}/settled.json", json.dumps(settled, indent=1))
    lake.put(f"{folder}/measured.json", json.dumps(measured, indent=1))
    lake.put(f"{folder}/signal_kinds.json", json.dumps(judged, indent=1))
    lake.put(f"{folder}/estate.json", json.dumps(estate, indent=1))
    lake.put(f"{folder}/summary.json", json.dumps(summary, indent=1))
    return summary


def needs() -> list[dict]:
    """What a person must settle from the last build: unsure matches, and disagreements that change who acts."""
    b = builds()
    if not b:
        return []
    estate = json.loads(lake.get(f"estate/{b[-1]}/estate.json"))
    out = []
    for n in estate["nodes"]:
        m = n.get("match")
        if m and not m["sure"] and not m["decided"]:
            out.append({"kind": "match", "key": n["id"], "name": n["name"], "type": n["type"], "kindOf": n.get("kind"),
                        "names": n["names"],
                        "sources": n["sources"], "reason": m["reason"]})
        for a in n.get("asks", []):
            if not a["choice"]:
                out.append({"kind": "ask", "key": n["id"], "name": n["name"], "type": n["type"], "kindOf": n.get("kind"),
                            "about": a["about"], "options": a["options"], "why": a["why"], "single": a.get("single", False)})
    return out
