"""The replay's Referenced names, verified in steps before the timeline (the process note, "Runbooks built on the
estate", step 2, "Things first, then steps"). Each step is finished before the next starts:

1. Ids to graph, by code: each name's ids are looked up on the graph. The expert sees what was found and what wasn't
   (an id the graph doesn't have; one that hits several things, to pick) and confirms the step.
2. Names to things, by the AI (prompts/learn/groups.md): names on the same graph thing are one thing, exactly; the AI
   consolidates the rest. The expert confirms each thing, or moves a name to another thing or splits it off.
3. Things to the graph, by the AI (prompts/learn/things.md): each thing its ids didn't place gets a graph thing, new,
   or none. The expert agrees, changes or moves on; a match adds the thing's names as the person's aliases on it.

Every confirmation is a decision in the global store (`learn/decisions/`), its `stage` saying which step: ids (the
lookups as confirmed), groups (the whole grouping after each change: the newest is the state), place (one thing). The
AI's work is kept beside the replay: `replay/learn/groups-<UTC>.json`, `replay/learn/place-<UTC>.json`.
"""
from __future__ import annotations

import json
import re
from collections import Counter

from .. import config
from ..storage import lake
from . import gateway, learn_common

GROUPS_PROMPT = learn_common.PROMPTS / "groups.md"
PLACE_PROMPT = learn_common.PROMPTS / "things.md"
CHAT_PROMPT = learn_common.PROMPTS / "thing_chat.md"
FITS = {"Service": ("Service",), "Measure": ("Signal",), "Person": ("Contact",), "Team": ("Contact", "Rule"),
        "Role": ("Role", "Contact", "Rule"), "Rule": ("Rule",), "Action": ("Action",), "Outside": ("Contact", "Service")}
CHOICES = learn_common.CHOICES
GROUPS_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["groups"], "properties": {"groups": {
    "type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["rows", "sure", "why"],
                               "properties": {"rows": {"type": "array", "items": {"type": "integer"}},
                                              "sure": {"type": "boolean"}, "why": {"type": "string"}}}}}}
PLACE = {"type": "object", "additionalProperties": False, "required": ["g", "choices", "pick", "sure", "why"],
         "properties": {"g": {"type": "integer"}, "choices": CHOICES, "pick": {"type": "string"},
                        "sure": {"type": "boolean"}, "why": {"type": "string"}}}
PLACE_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["things"],
                "properties": {"things": {"type": "array", "items": PLACE}}}
CHAT_SCHEMA = {"type": "object", "additionalProperties": False,
               "required": ["reply", "changes", "choices", "pick", "sure", "why"],
               "properties": {"reply": {"type": "string"}, "changes": {"type": "boolean"},
                              **{k: PLACE["properties"][k] for k in ("choices", "pick", "sure", "why")}}}


# ------------------------------------------------------------------ the names

def rows(text: str) -> list[dict]:
    """The Referenced rows, as the replay writes them: `| type | name | id | steps |`, numbered from 1. A row's key is
    its type, name and id, so it stays the same when the replay is made again."""
    out, inside = [], False
    for line in text.splitlines():
        if line.startswith("## "):
            inside = line.strip() == "## Referenced"
            continue
        if not inside or not line.startswith("|"):
            continue
        c = [x.strip() for x in line.strip().strip("|").split("|")]
        if len(c) < 4 or c[0].lower() == "type" or set(c[0]) <= set("-: "):
            continue
        id_text = "" if c[2] in ("—", "-", "") else c[2]
        ids = [x.split(":", 1)[-1].strip().strip("`") for x in re.split(r"[;,]\s*", id_text) if x.strip()]
        out.append({"n": len(out) + 1, "key": f"{c[0]}|{c[1]}|{id_text}", "type": c[0], "name": c[1].strip("`"),
                    "id": id_text, "ids": [i for i in ids if i], "steps": c[3]})
    return out


def _rows(number: str) -> list[dict]:
    return rows(learn_common.replay_text(number) or "")


def _mine(number: str, stage: str) -> list[dict]:
    return [d for d in learn_common.decisions() if d.get("incident") == number and d.get("stage") == stage]


def _newest(number: str, prefix: str) -> dict | None:
    names = sorted(k for k in lake.keys(learn_common.learn_dir(number)) if k.rsplit("/", 1)[-1].startswith(prefix + "-"))
    return json.loads(lake.get(names[-1])) if names else None


# ------------------------------------------------------------------ 1. ids to graph

def by_id(est: dict) -> dict[str, set[str]]:
    """Every id a graph thing carries (its records' ids, a person's email, a KPI's monitoring id) -> things."""
    idx: dict[str, set[str]] = {}
    for n in est["nodes"].values():
        keys = [n["id"], n.get("email"), n.get("monitor_id")]
        for r in n.get("records") or []:
            keys += [r, r.split(":", 1)[-1]]
        for k in keys:
            if k:
                idx.setdefault(str(k).casefold(), set()).add(n["id"])
    return idx


def lookup(row: dict, est: dict, idx: dict) -> dict:
    """What a row's ids give on the graph, by code: found (the one of its type, else the only one), several (to pick),
    missing (ids the graph doesn't have) or no ids. No judgement: an id the graph carries is that thing."""
    if not row["ids"]:
        return {"status": "no ids", "node": None, "candidates": []}
    found = {n for i in row["ids"] for n in idx.get(i.casefold(), ())}
    fit = {n for n in found if est["nodes"][n]["type"] in FITS.get(row["type"], ())}
    one = next(iter(fit)) if len(fit) == 1 else next(iter(found)) if len(found) == 1 else None
    if one:
        return {"status": "found", "node": one, "candidates": [one]}
    return {"status": "several" if found else "missing", "node": None, "candidates": sorted(fit or found)}


def ids_step(number: str, est: dict) -> dict:
    """Step 1 as it stands: each row with ids, what the graph gave, and the confirmation (the newest), if any."""
    idx = by_id(est)
    conf = (_mine(number, "ids") or [None])[-1]
    picks = (conf or {}).get("picks", {})
    out = []
    for r in _rows(number):
        lk = lookup(r, est, idx)
        if lk["status"] == "no ids":
            continue
        node = picks.get(r["key"], lk["node"]) if lk["status"] == "several" else lk["node"]
        node = node if node in est["nodes"] else None
        out.append({**r, **lk, "node": node, "label": learn_common.label(est["nodes"][node], est) if node else None,
                    "options": [{"key": c, "label": learn_common.label(est["nodes"][c], est)} for c in lk["candidates"]]})
    return {"rows": out, "confirmed": conf}


def confirm_ids(number: str, picks: dict[str, str], by: str) -> dict:
    """Step 1 confirmed: each row that hit several things gets the one picked (or none); kept at once."""
    est = learn_common.estate()
    step = ids_step(number, est)
    several = {r["key"]: r for r in step["rows"] if r["status"] == "several"}
    for k, v in picks.items():
        if k not in several or (v != "none" and v not in several[k]["candidates"]):
            raise ValueError(f"{k}: pick one of the things its ids hit, or none")
    if set(several) - set(picks):
        raise ValueError("pick a thing (or none) for every name whose ids hit several")
    nodes = {r["key"]: (picks.get(r["key"]) if r["status"] == "several" else r["node"]) for r in step["rows"]}
    nodes = {k: v for k, v in nodes.items() if v and v != "none"}
    return learn_common.write_decision({"incident": number, "stage": "ids", "picks": picks, "nodes": nodes, "by": by})


def placed_by_ids(number: str) -> dict[str, str] | None:
    """Row key -> graph thing, as step 1 was confirmed; None until it is."""
    conf = (_mine(number, "ids") or [None])[-1]
    return conf["nodes"] if conf else None


# ------------------------------------------------------------------ 2. names to things

def _problems(reply: dict, rs: dict[int, dict], nodes: dict[str, str]) -> list[str]:
    """What is wrong with the AI's grouping, by the rules the prompt states: every row in exactly one group, rows on
    the same graph thing together, rows on two graph things never together."""
    seen, problems, groups_on = set(), [], {}
    for gi, g in enumerate(reply["groups"]):
        on = []
        for n in g["rows"]:
            if n not in rs:
                problems.append(f"row {n} is not in the list")
            elif n in seen:
                problems.append(f"row {n} is in two groups")
            elif rs[n]["key"] in nodes and nodes[rs[n]["key"]] not in on:
                on.append(nodes[rs[n]["key"]])
            seen.add(n)
        if len(on) > 1:
            problems.append(f"one group holds rows on different graph things: {', '.join(on)}")
        for node in on:
            if node in groups_on:
                problems.append(f"rows on {node} are in two groups: they are one thing by their ids")
            groups_on[node] = gi
    missing = [str(n) for n in rs if n not in seen]
    if missing:
        problems.append("not placed: rows " + ", ".join(missing))
    return problems


def _things(ai: list[dict], rs: dict[int, dict], nodes: dict[str, str]) -> list[dict]:
    """The AI's groups as stored. Rows on one graph thing are one thing by their ids, whatever the AI said (a fact
    code made, not a judgement); the rest is the AI's grouping as it gave it, the rows it joined to a graph thing
    joined. What is still wrong after the re-ask is flagged for the expert, never fixed: a group that mixes graph
    things keeps its other rows as a thing of their own, unsure; a graph thing whose rows the AI split, or put in two
    things, is unsure; a row the AI put in two things, or in none, is a thing of its own, unsure."""
    by_node: dict[str, dict] = {}
    for r in rs.values():
        if r["key"] in nodes:
            by_node.setdefault(nodes[r["key"]], {"keys": [], "joined": [], "sure": True,
                                                 "why": "the same thing on the graph by its ids"})["keys"].append(r["key"])
    doubled = {n for n, c in Counter(n for g in ai for n in g["rows"]).items() if c > 1}
    out, seen, groups_on = [], set(), Counter()
    for g in ai:
        ns = [n for n in g["rows"] if n in rs and n not in doubled]
        on = list(dict.fromkeys(nodes[rs[n]["key"]] for n in ns if rs[n]["key"] in nodes))
        ks = [rs[n]["key"] for n in ns if rs[n]["key"] not in nodes]
        seen.update(ns)
        groups_on.update(on)
        if len(on) == 1 and ks:
            h = by_node[on[0]]
            h["keys"] += ks
            h["joined"] += ks
            h["sure"], h["why"] = h["sure"] and g["sure"], g["why"]
        elif ks:
            out.append({"keys": ks, "joined": ks, "sure": g["sure"] and not on,
                        "why": g["why"] if not on else f"{g['why']}; the AI put these with names that are different things on the graph"})
    for node, h in by_node.items():
        if groups_on[node] > 1:
            h["sure"], h["why"] = False, f"{h['why']}; the AI split them across things"
        twice = [rs[n]["name"] for n in doubled if rs[n]["key"] in nodes and nodes[rs[n]["key"]] == node]
        if twice:
            h["sure"], h["why"] = False, f"{h['why']}; the AI put {', '.join(twice)} in two things"
    for n, r in rs.items():
        if n not in seen and r["key"] not in nodes:
            out.append({"keys": [r["key"]], "joined": [r["key"]], "sure": False,
                        "why": "the AI put it in two things" if n in doubled else "left out by the AI"})
    return [{**g, "agreed": None if g["joined"] or not g["sure"] else {"by": "ids"}} for g in list(by_node.values()) + out]


def make_groups(number: str) -> dict:
    """Step 2's suggestion: the AI consolidates the names into things. Kept as `replay/learn/groups-<UTC>.json`."""
    nodes = placed_by_ids(number)
    if nodes is None:
        raise ValueError(f"{number}: confirm the ids first")
    text = learn_common.replay_text(number) or ""
    est = learn_common.estate()
    rs = {r["n"]: r for r in rows(text)}
    listing = "\n".join(f"{n} | {r['type']} | {r['name']} | {r['id'] or '—'} | {r['steps']} | "
                        + (f"{nodes[r['key']]} {learn_common.label(est['nodes'][nodes[r['key']]], est)}"
                           if nodes.get(r["key"]) in est["nodes"] else "—") for n, r in rs.items())
    before = [f"{d['incident']} | " + " = ".join(k.split("|")[1] for k in g["keys"])
              for d in _latest_groupings() if d["incident"] != number for g in d["groups"] if len(g["keys"]) > 1]
    task = (GROUPS_PROMPT.read_text() + learn_common.MARK + "## The replay\n\n" + text
            + "\n\n## The rows (n | type | name | id | steps | graph thing)\n\n" + listing
            + "\n\n## Grouped by people in other incidents (incident | names that are one thing)\n\n"
            + ("\n".join(before) or "Nothing yet."))

    got = gateway.ask("things", task, schema=GROUPS_SCHEMA, mark=learn_common.MARK, kind="learn-groups",
                      check=lambda reply: _problems(reply, rs, nodes))["groups"]
    d = {"incident": number, "made_at": learn_common.now().isoformat(timespec="seconds"), "model": config.model("things"),
         "groups": _things(got, rs, nodes)}
    lake.put(f"{learn_common.learn_dir(number)}groups-{learn_common.stamp()}.json", json.dumps(d, indent=1) + "\n")
    return d


def _latest_groupings() -> list[dict]:
    newest: dict[str, dict] = {}
    for d in learn_common.decisions():
        if d.get("stage") == "groups":
            newest[d["incident"]] = d
    return list(newest.values())


def grouping(number: str) -> list[dict] | None:
    """The things as they stand: the newest grouping a person changed, else the AI's; None before the AI's."""
    mine = _mine(number, "groups")
    if mine:
        return mine[-1]["groups"]
    d = _newest(number, "groups")
    return d["groups"] if d else None


def _save_grouping(number: str, groups: list[dict], what: str, by: str) -> dict:
    return learn_common.write_decision({"incident": number, "stage": "groups", "what": what,
                   "groups": [g for g in groups if g["keys"]], "by": by})


def _group(groups: list[dict], gkey: str) -> dict:
    g = next((g for g in groups if g["keys"] and g["keys"][0] == gkey), None)
    if not g:
        raise ValueError(f"no thing starts with {gkey}; the things have changed, look again")
    return g


def agree_group(number: str, gkey: str, by: str) -> dict:
    """A person confirms one thing's names are one thing."""
    groups = grouping(number)
    if groups is None:
        raise ValueError(f"{number}: no things yet")
    g = _group(groups, gkey)
    g["agreed"] = {"by": by, "at": learn_common.now().isoformat(timespec="seconds")}
    return _save_grouping(number, groups, f"agreed: {' = '.join(k.split('|')[1] for k in g['keys'])}", by)


def move_names(number: str, keys: list[str], to: str, by: str) -> dict:
    """A person moves names to another thing (`to` is its first key) or splits them off as a thing of their own
    (`to` = "new"). The thing they left and the thing they joined wait to be confirmed again; a split is confirmed
    by the move itself."""
    groups = grouping(number)
    if groups is None:
        raise ValueError(f"{number}: no things yet")
    every = {k for g in groups for k in g["keys"]}
    if not keys or set(keys) - every:
        raise ValueError("move names this incident has")
    target = None if to == "new" else _group(groups, to)
    if target and set(keys) & set(target["keys"]):
        raise ValueError("those names are already that thing")
    for g in groups:
        if set(keys) & set(g["keys"]):
            g["keys"] = [k for k in g["keys"] if k not in keys]
            g["agreed"] = None
    when = {"by": by, "at": learn_common.now().isoformat(timespec="seconds")}
    if target:
        target["keys"] += keys
        target["agreed"] = None
    else:
        groups.append({"keys": list(keys), "joined": list(keys), "sure": True, "why": "split off by a person",
                       "agreed": when})
    names = ", ".join(k.split("|")[1] for k in keys)
    return _save_grouping(number, groups, f"moved {names} to " + (target["keys"][0].split("|")[1] if target else "a thing of its own"), by)


# ------------------------------------------------------------------ 3. things to the graph

def _gid(g: dict) -> str:
    return json.dumps(sorted(g["keys"]))


def _node_of(g: dict, nodes: dict[str, str]) -> str | None:
    on = {nodes[k] for k in g["keys"] if k in nodes}
    return on.pop() if len(on) == 1 else None


def places(number: str) -> dict[str, dict]:
    """A person's place for each thing, by the thing's names (the newest; a thing whose names changed since has none)."""
    out = {}
    for d in _mine(number, "place"):
        out[d["thing"]] = d
    return out


def _on(pick: str, est: dict) -> str:
    if pick in learn_common.SPECIAL:
        return {"new": "new on the estate", "none": "not on the estate"}[pick]
    n = est["nodes"].get(pick)
    return learn_common.label(n, est) if n else pick


def _clean(s: dict, est: dict) -> dict:
    ch = [{"key": c["key"], "label": _on(c["key"], est)} for c in s["choices"] if c["key"] in est["nodes"] or c["key"] in learn_common.SPECIAL]
    pick = s["pick"] if s["pick"] in {c["key"] for c in ch} else ""
    return {"choices": ch, "pick": pick, "sure": bool(s["sure"] and pick), "why": s["why"]}


def _thing_type(g: dict) -> str:
    return Counter(k.split("|")[0] for k in g["keys"]).most_common(1)[0][0]


def _thing_line(i: int, g: dict, rs: dict[str, dict]) -> str:
    names = [rs[k] for k in g["keys"] if k in rs]
    return (f"{i} | {_thing_type(g)} | " + "; ".join(r["name"] for r in names) + " | "
            + ("; ".join(r["id"] for r in names if r["id"]) or "—") + " | "
            + ", ".join(dict.fromkeys(s.strip() for r in names for s in r["steps"].split(","))))


def make_places(number: str) -> dict:
    """Step 3's suggestion: where each thing its ids didn't place goes. Kept as `replay/learn/place-<UTC>.json`."""
    groups, nodes = grouping(number), placed_by_ids(number)
    if not groups or nodes is None or any(not g.get("agreed") for g in groups):
        raise ValueError(f"{number}: confirm every thing first")
    text = learn_common.replay_text(number) or ""
    est = learn_common.estate()
    rs = {r["key"]: r for r in rows(text)}
    lines, todo = [], {}
    for i, g in enumerate(groups, start=1):
        node = _node_of(g, nodes)
        lines.append(_thing_line(i, g, rs) + (f" | placed by its ids: {node} {learn_common.label(est['nodes'][node], est)}" if node else ""))
        if not node:
            todo[i] = g
    before = [f"{d['incident']} | {d['names']} | {d['on']}" for d in learn_common.decisions()
              if d.get("stage") == "place" and d["incident"] != number]
    task = (PLACE_PROMPT.read_text() + learn_common.MARK + "## The replay\n\n" + text
            + "\n\n## The things (g | type | names | ids | steps)\n\n" + "\n".join(lines)
            + "\n\n## The estate (id | what it is | other names)\n\n" + learn_common.estate_text(est)
            + "\n\n## Decided by people in other incidents (incident | names | where it went)\n\n"
            + ("\n".join(before) or "Nothing yet."))

    got = {s["g"]: s for s in gateway.ask("things", task, schema=PLACE_SCHEMA, mark=learn_common.MARK, kind="learn-place")["things"]} if todo else {}
    out = [{"thing": _gid(g), "suggestion": _clean(got.get(i) or {"choices": [], "pick": "", "sure": False, "why": ""}, est)}
           for i, g in todo.items()]
    d = {"incident": number, "made_at": learn_common.now().isoformat(timespec="seconds"), "model": config.model("things"), "things": out}
    lake.put(f"{learn_common.learn_dir(number)}place-{learn_common.stamp()}.json", json.dumps(d, indent=1) + "\n")
    return d


def decide_place(number: str, gkey: str, how: str, pick: str, by: str) -> dict:
    """One thing placed: a graph thing, new or none. Kept at once. A graph thing also gets the thing's names it
    doesn't already go by, as the person's aliases."""
    if how not in ("agree", "change"):
        raise ValueError("a thing is agreed or changed")
    groups, nodes = grouping(number), placed_by_ids(number)
    if not groups or nodes is None:
        raise ValueError(f"{number}: confirm the ids and the things first")
    g = _group(groups, gkey)
    est = learn_common.estate()
    if pick not in est["nodes"] and pick not in learn_common.SPECIAL:
        raise ValueError("choose a thing on the estate, new or none")
    rs = {r["key"]: r for r in _rows(number)}
    sug = next((s["suggestion"] for s in (_newest(number, "place") or {}).get("things", []) if s["thing"] == _gid(g)), None)
    d = learn_common.write_decision({"incident": number, "stage": "place", "thing": _gid(g), "type": _thing_type(g),
                "names": "; ".join(rs[k]["name"] for k in g["keys"] if k in rs), "decision": how, "pick": pick,
                "on": _on(pick, est), "suggested": (sug or {}).get("pick"), "by": by})
    added = []
    if pick in est["nodes"]:
        n = est["nodes"][pick]
        known = {x.casefold() for x in [n.get("name") or ""] + learn_common.aliases(n) + list(n.get("names") or [])}
        from . import estate_build
        for k in g["keys"]:
            name = rs[k]["name"] if k in rs else k.split("|")[1]
            if name.casefold() not in known:
                estate_build.decide("alias", pick, name, by=by)
                known.add(name.casefold())
                added.append(name)
    return {**d, "aliases": added}


# ------------------------------------------------------------------ settled, for the steps walk and the screen

def resolve(number: str, est: dict) -> dict[str, str]:
    """Each name's place as settled so far, by row key: a graph thing, new or none."""
    groups, nodes = grouping(number), placed_by_ids(number) or {}
    out = dict(nodes)
    pl = places(number)
    for g in groups or []:
        if not g.get("agreed"):
            continue
        node = _node_of(g, nodes) or (pl.get(_gid(g)) or {}).get("pick")
        for k in g["keys"]:
            if node:
                out[k] = node
    return out


def settled_text(number: str, est: dict) -> list[str]:
    """For the steps walk: each name the replay uses and where it is settled to be."""
    res = resolve(number, est)
    return [f"{r['type']} \"{r['name']}\" | " + (f"{res[r['key']]} {learn_common.label(est['nodes'][res[r['key']]], est)}"
                                                if res[r["key"]] in est["nodes"] else _on(res[r["key"]], est))
            for r in _rows(number) if r["key"] in res]


def things_view(number: str, est: dict | None = None) -> dict:
    """The three steps as they stand, and which one is open."""
    est = est or learn_common.estate()
    rs = {r["key"]: r for r in _rows(number)}
    s1 = ids_step(number, est)
    nodes = placed_by_ids(number)
    groups = grouping(number) if nodes is not None else None
    pl = places(number)
    sug = {s["thing"]: s["suggestion"] for s in (_newest(number, "place") or {}).get("things", [])}
    things = []
    for g in groups or []:
        node = _node_of(g, nodes or {})
        p = pl.get(_gid(g))
        things.append({"gkey": g["keys"][0], "type": _thing_type(g), "names": [rs.get(k) or {"key": k, "name": k.split("|")[1], "type": k.split("|")[0], "id": ""} for k in g["keys"]],
                       "joined": g.get("joined", []), "sure": g.get("sure"), "why": g.get("why"), "agreed": g.get("agreed"),
                       "by_ids": {"node": node, "label": learn_common.label(est["nodes"][node], est)} if node else None,
                       "suggestion": sug.get(_gid(g)) if not node else None, "place": p})
    done2 = groups is not None and all(t["agreed"] for t in things)
    left3 = [t for t in things if not t["by_ids"] and not t["place"]]
    stage = 1 if nodes is None else 2 if not done2 else 3 if left3 else 4
    return {"stage": stage, "ids": s1, "things": things,
            "grouped": groups is not None, "placing_made": _newest(number, "place") is not None,
            "names": len(rs), "count": len(things),
            "to_confirm": sum(1 for t in things if not t["agreed"]), "to_place": len(left3)}


def thing_chat(number: str, gkey: str, suggestion: dict | None, messages: list[dict]) -> dict:
    """The expert and the AI about one thing: the AI's reply, and where it goes again when that changes."""
    text = learn_common.replay_text(number) or ""
    est = learn_common.estate()
    groups = grouping(number) or []
    g = _group(groups, gkey)
    rs = {r["key"]: r for r in rows(text)}
    lines = [_thing_line(i, x, rs) for i, x in enumerate(groups, start=1)]
    talk = "\n".join(f"{m['role']}: {m['text']}" for m in messages)
    task = (CHAT_PROMPT.read_text() + learn_common.MARK + "## The replay\n\n" + text
            + "\n\n## The things (g | type | names | ids | steps)\n\n" + "\n".join(lines)
            + "\n\n## The estate (id | what it is | other names)\n\n" + learn_common.estate_text(est)
            + f"\n\n## The thing you are on: {groups.index(g) + 1}\n\nThe suggestion now:\n{json.dumps(suggestion, indent=1)}"
            + f"\n\n## The conversation about it\n\n{talk}")

    out = gateway.ask("things", task, schema=CHAT_SCHEMA, mark=learn_common.MARK, kind="learn-thing-chat")
    return {"reply": out["reply"], "suggestion": _clean(out, est) if out["changes"] else None}
