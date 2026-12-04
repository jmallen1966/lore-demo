"""Step 2 of the runbooks (the process note, "Runbooks built on the estate", step 2): the replay as a living document,
worked through with an expert.

1. Seed, by code: each alert event carries ITSI's KPI id, the same id the estate's Signals carry (monitor_id), so the
   Signal it fired on, and its service, are found exactly.
2. Walk, by the AI (prompts/learn/place.md): every step of the replay's timeline with a suggestion: the node it is
   on (or a short list where it isn't sure), what it teaches, and a fix to the step itself when one is due. It sees
   the estate, the seeds, and every decision people have made, so it asks less as the graph settles.
3. Decide, by the expert, step by step: agree, change (the options, the wording, or through the chat,
   prompts/learn/chat.md), or move on (nothing recorded; the step stays open). Each agree or change is a decision the
   moment it is made, kept in one global store, `learn/decisions/decision-<UTC>.json`, with the incident and step as
   its evidence. When every step of an incident is decided, its confirmed replay is kept as a new version,
   `incidents/<number>/replay/replay-<UTC>.md`, with the corrections and who confirmed it.

The AI's walk is kept beside the replay: `incidents/<number>/replay/learn/draft-<UTC>.json`. Nothing goes on the graph
here (that is step 3). Opus by default; LORE_LEARN_MODEL overrides it.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

from .. import config
from ..collection import ingest
from ..storage import lake
from . import gateway

PROMPTS = Path(__file__).resolve().parents[1] / "prompts" / "learn"
PROMPT = PROMPTS / "place.md"
CHAT_PROMPT = PROMPTS / "chat.md"
THINGS_PROMPT = PROMPTS / "things.md"
MARK = "\n\n=== THE INCIDENT ===\n\n"
KINDS = ["Alert", "Check", "Action", "Caveat", "Rule", "Call", "Result"]
PLACED = ("Alert", "Check", "Action", "Rule")          # the kinds that go on a node; a Caveat is on its action's step
SPECIAL = ("new", "none")
DECISIONS = "learn/decisions/"


def model() -> str:
    return config.env("LORE_LEARN_MODEL", "claude-opus-5-5")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _stamp(fine: bool = False) -> str:
    return _now().strftime("%Y%m%dT%H%M%S%fZ" if fine else "%Y%m%dT%H%M%SZ")


def _dir(number: str) -> str:
    return f"{ingest.folder(number)}replay/learn/"


def draft(number: str) -> dict | None:
    names = sorted(k for k in lake.keys(_dir(number)) if k.rsplit("/", 1)[-1].startswith("draft-"))
    return json.loads(lake.get(names[-1])) if names else None


# ------------------------------------------------------------------ the replay's steps

def replay_text(number: str) -> str | None:
    """The newest replay: a confirmed version if there is one, else the one the pull wrote."""
    versions = sorted(k for k in lake.keys(f"{ingest.folder(number)}replay/") if k.rsplit("/", 1)[-1].startswith("replay-"))
    return lake.get(versions[-1]) if versions else lake.get(ingest.key(number, "replay.md"))


def steps(text: str) -> list[dict]:
    """The timeline's rows, as the replay writes them: `| step | time | kind | what happened |`."""
    out, inside = [], False
    for line in text.splitlines():
        if line.startswith("## "):
            inside = line.strip() == "## Timeline"
            continue
        if not inside or not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 4 or cells[0].lower() == "step" or set(cells[0]) <= set("-: "):
            continue
        out.append({"step": cells[0], "time": cells[1], "kind": cells[2], "text": " | ".join(cells[3:])})
    return out


# ------------------------------------------------------------------ the estate, as the AI and the screen see it

def estate() -> dict:
    """The live estate: its nodes by id, and each Signal's service (from HAS)."""
    from ..storage import estate_graph
    g = estate_graph.FalkorEstate().read()
    nodes = {n["id"]: n for n in g["nodes"] if n.get("state") != "gone"}
    on = {e["to"]: e["from"] for e in g["edges"] if e["type"] == "HAS" and e["from"] in nodes}
    return {"nodes": nodes, "on": on}


def label(n: dict, est: dict) -> str:
    """A node as a person reads it: type · kind, name, and for a Signal the service it is on."""
    t = n["type"] + (f" · {n['kind']}" if n.get("kind") else "")
    svc = est["nodes"].get(est["on"].get(n["id"], ""), {}).get("name")
    return f"{t} \"{n.get('name', n['id'])}\"" + (f" on {svc}" if svc else "")


def _aliases(n: dict) -> list[str]:
    al = n.get("aliases")
    if isinstance(al, str):
        try:
            al = json.loads(al)
        except ValueError:
            al = []
    return [a.get("name") for a in al or [] if isinstance(a, dict) and a.get("name")]


def estate_text(est: dict) -> str:
    """One line per node a step can be on: services, signals, actions, rules, contacts and roles."""
    lines = []
    for n in sorted(est["nodes"].values(), key=lambda n: (n["type"], n.get("kind") or "", n.get("name") or "")):
        if n["type"] in ("Agreement", "LineOfBusiness"):
            continue
        al = _aliases(n)
        lines.append(f"{n['id']} | {label(n, est)}" + (f" | also called: {', '.join(al)}" if al else ""))
    return "\n".join(lines)


def seeds(number: str, est: dict) -> list[dict]:
    """The alert events placed by their KPI ids: each event's time, what fired and the Signal it is, if any."""
    body = lake.get(ingest.key(number, "itsi.json"))
    if not body:
        return []
    by_kpi = {n.get("monitor_id"): n for n in est["nodes"].values() if n["type"] == "Signal" and n.get("monitor_id")}
    out = []
    for e in json.loads(body).get("notable_events") or []:
        s = by_kpi.get(e.get("itsi_kpi_id"))
        out.append({"time": e["time"], "what": e.get("title", ""), "alert": e.get("source") != "ITSI KPI threshold",
                    "signal": s["id"] if s else None, "label": label(s, est) if s else None})
    return out


def _on(r: dict, est: dict) -> str:
    """Where a row is, in words."""
    if r.get("pick") == "new":
        svc = est["nodes"].get(r.get("new_on"), {}).get("name", r.get("new_on"))
        return f"new {r.get('new_kind') or ''} Signal \"{r.get('new_name')}\" on {svc}"
    if r.get("kind") == "Caveat":
        return f"the action at step {r.get('about_step')}"
    n = est["nodes"].get(r.get("pick") or "")
    return label(n, est) if n else (r.get("pick") or "nothing")


# ------------------------------------------------------------------ the decisions: one global store

def decisions() -> list[dict]:
    """Every decision people have made, oldest first."""
    return [json.loads(lake.get(k)) for k in sorted(lake.keys(DECISIONS)) if k.endswith(".json")]


def decided(number: str) -> dict[str, dict]:
    """An incident's steps as decided: the newest decision for each step whose evidence is this incident."""
    out: dict[str, dict] = {}
    for d in decisions():
        if d["incident"] == number and d.get("step"):
            out[d["step"]] = d
    return out


def decisions_text(est: dict, but: str | None = None) -> list[str]:
    """What people decided, for the AI: the newest per incident and step, its evidence first."""
    newest: dict[tuple, dict] = {}
    for d in decisions():
        if d.get("step"):
            newest[(d["incident"], d["step"])] = d
    return [f"{d['incident']} step {d['step']} | {d['kind']} | {d.get('says') or d.get('text', '')} | on: {_on(d, est)}"
            for (inc, _), d in newest.items() if inc != but and (d.get("says") or d.get("pick"))]


# ------------------------------------------------------------------ the AI's walk

ROW = {
    "type": "object", "additionalProperties": False,
    "required": ["step", "kind", "says", "about_step", "choices", "pick", "sure", "why", "new_name", "new_kind",
                 "new_on", "fix"],
    "properties": {
        "step": {"type": "string"}, "kind": {"type": "string", "enum": KINDS}, "says": {"type": "string"},
        "about_step": {"type": "string"},
        "choices": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                               "required": ["key", "label"],
                                               "properties": {"key": {"type": "string"}, "label": {"type": "string"}}}},
        "pick": {"type": "string"}, "sure": {"type": "boolean"}, "why": {"type": "string"},
        "new_name": {"type": "string"}, "new_kind": {"type": "string"}, "new_on": {"type": "string"},
        "fix": {"type": "string"}},
}
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["rows"],
          "properties": {"rows": {"type": "array", "items": ROW}}}
CHAT_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["reply", "changes", "row"],
               "properties": {"reply": {"type": "string"}, "changes": {"type": "boolean"}, "row": ROW}}


def _clean(r: dict, est: dict, seeded: set[str]) -> dict:
    """Only choices that are real nodes (or new / none); a pick that isn't one of them waits for the person."""
    if r["kind"] not in PLACED:
        return {**r, "choices": [], "pick": "", "sure": True, "from_ids": False}
    ch = [c for c in r["choices"] if c["key"] in est["nodes"] or c["key"] in SPECIAL]
    if not (r.get("new_name") and r.get("new_on") in est["nodes"]):
        ch = [c for c in ch if c["key"] != "new"]
    for c in ch:
        c["label"] = _on({**r, "pick": c["key"]}, est) if c["key"] != "none" else "none"
    pick = r["pick"] if r["pick"] in {c["key"] for c in ch} else ""
    return {**r, "choices": ch, "pick": pick, "sure": bool(r["sure"] and pick), "from_ids": pick in seeded}


def _context(number: str, est: dict, sd: list[dict]) -> str:
    return ("## The replay\n\n" + (replay_text(number) or "")
            + "\n\n## The alert events, placed by their ids\n\n"
            + "\n".join(f"{s['time']} | {s['what']}" + (" | the alert that opened the incident" if s["alert"] else "")
                        + f" | {s['signal'] + ' ' + s['label'] if s['signal'] else 'not on the estate'}" for s in sd)
            + "\n\n## The replay's names, as placed on the estate (by their ids or by people)\n\n"
            + ("\n".join(settled_text(number, est)) or "None placed yet.")
            + "\n\n## The estate (id | what it is | other names)\n\n" + estate_text(est)
            + "\n\n## Decided by people (their evidence: incident and step)\n\n"
            + ("\n".join(decisions_text(est)) or "Nothing yet."))


def make_draft(number: str) -> dict:
    """The AI's walk of every step, kept in the lake. A step the AI leaves out gets a row with nothing to place."""
    text = replay_text(number)
    if not text:
        raise ValueError(f"{number}: no replay yet")
    est = estate()
    sd = seeds(number, est)
    task = PROMPT.read_text() + MARK + _context(number, est, sd)

    def make() -> dict:
        return gateway.json_call(None, gateway.cached(task, MARK), SCHEMA, max_tokens=48000, effort="medium",
                                 model=model(), stream=True)
    reply = gateway.job("learn-draft", {"v": 2, "model": model(), "task": task}, make)
    seeded = {s["signal"] for s in sd if s["signal"]}
    got = {r["step"]: r for r in reply["rows"]}
    rows = []
    for s in steps(text):
        r = got.get(s["step"]) or {"step": s["step"], "kind": s["kind"] if s["kind"] in KINDS else "Result",
                                   "says": "", "about_step": "", "choices": [], "pick": "", "sure": True,
                                   "why": "", "new_name": "", "new_kind": "", "new_on": "", "fix": ""}
        rows.append(_clean(r, est, seeded))
    d = {"incident": number, "made_at": _now().isoformat(timespec="seconds"), "model": model(), "seeds": sd,
         "rows": rows}
    lake.put(f"{_dir(number)}draft-{_stamp()}.json", json.dumps(d, indent=1) + "\n")
    return d


def chat(number: str, step: str, row: dict, messages: list[dict]) -> dict:
    """The expert and the AI about one step: the AI's reply, and the step's suggestion again when it changes."""
    est = estate()
    sd = seeds(number, est)
    talk = "\n".join(f"{m['role']}: {m['text']}" for m in messages)
    task = (CHAT_PROMPT.read_text() + MARK + _context(number, est, sd)
            + f"\n\n## The step you are on: {step}\n\nThe suggestion now:\n{json.dumps(row, indent=1)}"
            + f"\n\n## The conversation about it\n\n{talk}")

    def make() -> dict:
        return gateway.json_call(None, gateway.cached(task, MARK), CHAT_SCHEMA, max_tokens=8000, effort="medium",
                                 model=model(), stream=True)
    out = gateway.job("learn-chat", {"v": 1, "model": model(), "task": task}, make)
    new = _clean({**out["row"], "step": step}, est, {s["signal"] for s in sd if s["signal"]}) if out["changes"] else None
    return {"reply": out["reply"], "row": new}


# ------------------------------------------------------------------ a decision

FIELDS = ("kind", "says", "about_step", "pick", "new_name", "new_kind", "new_on", "fix")


def decide(number: str, step: str, how: str, row: dict, by: str) -> dict:
    """One step decided: agreed as suggested, or changed. Kept in the global store at once."""
    if how not in ("agree", "change"):
        raise ValueError("a step is agreed or changed")
    text = replay_text(number) or ""
    known = {s["step"]: s for s in steps(text)}
    if step not in known:
        raise ValueError(f"{number} has no step {step}")
    est = estate()
    r = {k: (row.get(k) or "") for k in FIELDS}
    if r["kind"] not in KINDS:
        raise ValueError(f"step {step}: kind must be one of {', '.join(KINDS)}")
    if r["kind"] in PLACED:
        if r["pick"] == "new" and r["new_on"] not in est["nodes"]:
            raise ValueError(f"step {step}: a new Signal must be on a service in the estate")
        if r["pick"] not in est["nodes"] and r["pick"] not in SPECIAL:
            raise ValueError(f"step {step}: choose a node in the estate, new or none")
    elif r["kind"] == "Caveat" and r["about_step"] not in known:
        raise ValueError(f"step {step}: a caveat is about one of this incident's steps")
    else:
        r["pick"] = ""
    sug = next((x for x in (draft(number) or {}).get("rows", []) if x["step"] == step), None)
    d = {"incident": number, "step": step, "decision": how, **r, "on": _on(r, est),
         "step_text": known[step]["text"], "suggested": {k: sug.get(k) for k in FIELDS} if sug else None,
         "by": by, "at": _now().isoformat(timespec="seconds")}
    lake.put(f"{DECISIONS}decision-{_stamp(fine=True)}.json", json.dumps(d, indent=1) + "\n")
    confirmed = _confirm_if_done(number)
    return {**d, "confirmed": confirmed}


def _confirm_if_done(number: str) -> str | None:
    """Every step decided: the replay is kept again as a confirmed version, each corrected step in its place and the
    corrections and who confirmed it at the end. Code only merges what people decided."""
    text = replay_text(number) or ""
    ss = steps(text)
    dd = decided(number)
    if not ss or any(s["step"] not in dd for s in ss):
        return None
    fixes, out = [], []
    base = text.split("\n## Confirmed")[0]
    for line in base.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")] if line.startswith("|") else []
        d = dd.get(cells[0]) if len(cells) >= 4 else None
        if d and (d.get("fix") or d["kind"] != cells[2]):
            new_text = d.get("fix") or " | ".join(cells[3:])
            fixes.append(f"- {d['step']}: was \"{cells[2]} · {' | '.join(cells[3:])}\" (changed by {d['by']})")
            line = f"| {cells[0]} | {cells[1]} | {d['kind']} | {new_text} |"
        out.append(line)
    who = sorted({d["by"] for d in dd.values()})
    body = ("\n".join(out).rstrip() + "\n\n## Confirmed\n\n"
            + f"Every step confirmed by {', '.join(who)}, {_now().strftime('%Y-%m-%d %H:%M UTC')}.\n"
            + ("\nCorrections:\n" + "\n".join(fixes) + "\n" if fixes else "\nNo corrections.\n"))
    if "\n## Confirmed" in text and body.split("\n## Confirmed")[0] == base.rstrip():
        return None                                       # already confirmed as it stands
    key = f"{ingest.folder(number)}replay/replay-{_stamp()}.md"
    lake.put(key, body)
    return key


# ------------------------------------------------------------------ for the screen

def view(number: str) -> dict:
    """The living document: the newest replay's steps, the AI's suggestion for each, and what people decided."""
    text = replay_text(number)
    d = draft(number)
    est = estate() if d else {"nodes": {}, "on": {}}
    sug = {r["step"]: {**r, "on": _on(r, est)} for r in (d or {}).get("rows", [])}
    for r in sug.values():
        for c in r["choices"]:
            c["label"] = c.get("label") or c["key"]
    dd = decided(number)
    fired = next((s for s in (d or {}).get("seeds", []) if s["alert"]), None)
    return {"incident": number, "made_at": d["made_at"] if d else None, "fired": fired,
            "steps": [{**s, "suggestion": sug.get(s["step"]), "decision": dd.get(s["step"])} for s in steps(text or "")]}


def progress(number: str) -> dict:
    ss = steps(replay_text(number) or "")
    dd = decided(number)
    return {"steps": len(ss), "decided": sum(1 for s in ss if s["step"] in dd), "drafted": bool(draft(number))}


# ------------------------------------------------------------------ things first: the replay's Referenced names

FITS = {"Service": ("Service",), "Measure": ("Signal",), "Person": ("Contact",), "Team": ("Contact", "Rule"),
        "Role": ("Role", "Contact", "Rule"), "Rule": ("Rule",), "Action": ("Action",), "Outside": ("Contact", "Service")}
THING = {"type": "object", "additionalProperties": False, "required": ["n", "choices", "pick", "sure", "why"],
         "properties": {"n": {"type": "integer"}, "choices": ROW["properties"]["choices"], "pick": {"type": "string"},
                        "sure": {"type": "boolean"}, "why": {"type": "string"}}}
THINGS_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["rows"],
                 "properties": {"rows": {"type": "array", "items": THING}}}


def things(text: str) -> list[dict]:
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


def _by_id(est: dict) -> dict[str, set[str]]:
    """Every id a thing on the estate carries (its records' ids, a person's email, a KPI's monitoring id) -> things."""
    idx: dict[str, set[str]] = {}
    for n in est["nodes"].values():
        keys = [n["id"], n.get("email"), n.get("monitor_id")]
        for r in n.get("records") or []:
            keys += [r, r.split(":", 1)[-1]]
        for k in keys:
            if k:
                idx.setdefault(str(k).casefold(), set()).add(n["id"])
    return idx


def from_id(row: dict, est: dict, idx: dict) -> str | None:
    """The thing a row's ids give, by code: the one of its type, else the only one; None when they give none or
    several. No judgement: an id the estate carries is that thing."""
    found = {n for i in row["ids"] for n in idx.get(i.casefold(), ())}
    fit = {n for n in found if est["nodes"][n]["type"] in FITS.get(row["type"], ())}
    if len(fit) == 1:
        return fit.pop()
    return found.pop() if len(found) == 1 else None


def thing_decisions() -> list[dict]:
    return [d for d in decisions() if d.get("thing")]


def decided_things(number: str) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for d in thing_decisions():
        if d["incident"] == number:
            out[d["thing"]] = d
    return out


def _thing_on(pick: str, rows: dict[int, dict], est: dict) -> str:
    if pick.startswith("same:"):
        r = rows.get(int(pick[5:]) if pick[5:].isdigit() else -1)
        return f"the same as {r['type']} \"{r['name']}\"" if r else pick
    if pick in SPECIAL:
        return {"new": "new on the estate", "none": "not on the estate"}[pick]
    n = est["nodes"].get(pick)
    return label(n, est) if n else pick


def resolve(number: str, est: dict) -> dict[str, dict]:
    """Each row's place as settled so far, by key: from its ids, or a person's decision; a `same:<n>` follows row n.
    {node: id | None, how: id | person, pick}."""
    rows = things(replay_text(number) or "")
    idx = _by_id(est)
    dd = decided_things(number)
    by_n = {r["n"]: r for r in rows}
    out: dict[str, dict] = {}
    for r in rows:
        d = dd.get(r["key"])
        if d:
            out[r["key"]] = {"pick": d["pick"], "how": "person"}
        else:
            node = from_id(r, est, idx)
            if node:
                out[r["key"]] = {"pick": node, "how": "id"}
    for k, v in out.items():                      # follow same:<n>, a few hops at most
        p, hops = v["pick"], 0
        while p.startswith("same:") and hops < 5:
            t_ = by_n.get(int(p[5:]) if p[5:].isdigit() else -1)
            p = out.get(t_["key"], {}).get("pick", "") if t_ else ""
            hops += 1
        v["node"] = p if p in est["nodes"] else None
    return out


def settled_text(number: str, est: dict) -> list[str]:
    """For the steps walk: each name the replay uses and where it is settled to be."""
    rows = {r["n"]: r for r in things(replay_text(number) or "")}
    res = resolve(number, est)
    lines = []
    for r in rows.values():
        s = res.get(r["key"])
        if s:
            lines.append(f"{r['type']} \"{r['name']}\" | " + (f"{s['node']} {label(est['nodes'][s['node']], est)}"
                                                              if s["node"] else _thing_on(s["pick"], rows, est)))
    return lines


def things_draft(number: str) -> dict | None:
    names = sorted(k for k in lake.keys(_dir(number)) if k.rsplit("/", 1)[-1].startswith("things-"))
    return json.loads(lake.get(names[-1])) if names else None


def _clean_thing(s: dict, est: dict, rows: dict[int, dict], n: int) -> dict:
    ok = lambda k: k in est["nodes"] or k in SPECIAL or (k.startswith("same:") and k[5:].isdigit()
                                                          and int(k[5:]) in rows and int(k[5:]) != n)
    ch = [{"key": c["key"], "label": _thing_on(c["key"], rows, est)} for c in s["choices"] if ok(c["key"])]
    pick = s["pick"] if s["pick"] in {c["key"] for c in ch} else ""
    return {"choices": ch, "pick": pick, "sure": bool(s["sure"] and pick), "why": s["why"]}


def make_things(number: str) -> dict:
    """Code places the rows its ids give; the AI suggests the rest. Kept as `replay/learn/things-<UTC>.json`."""
    text = replay_text(number)
    if not text:
        raise ValueError(f"{number}: no replay yet")
    est = estate()
    rows = {r["n"]: r for r in things(text)}
    idx = _by_id(est)
    placed = {n: from_id(r, est, idx) for n, r in rows.items()}
    listing = "\n".join(f"{n} | {r['type']} | {r['name']} | {r['id'] or '—'} | {r['steps']}"
                        + (f" | placed by its ids: {placed[n]} {label(est['nodes'][placed[n]], est)}" if placed[n] else "")
                        for n, r in rows.items())
    before = [f"{d['incident']} | {d['type']} \"{d['name']}\" | {d['on']}" for d in thing_decisions() if d["incident"] != number]
    task = (THINGS_PROMPT.read_text() + MARK + "## The replay\n\n" + text
            + "\n\n## The rows (n | type | name | id | steps)\n\n" + listing
            + "\n\n## The estate (id | what it is | other names)\n\n" + estate_text(est)
            + "\n\n## Decided by people in other incidents (incident | name | where it went)\n\n"
            + ("\n".join(before) or "Nothing yet."))
    todo = [n for n in rows if not placed[n]]

    def make() -> dict:
        return gateway.json_call(None, gateway.cached(task, MARK), THINGS_SCHEMA, max_tokens=32000, effort="medium",
                                 model=model(), stream=True)
    got = {s["n"]: s for s in gateway.job("learn-things", {"v": 1, "model": model(), "task": task}, make)["rows"]} if todo else {}
    out = []
    for n, r in rows.items():
        sug = None
        if not placed[n]:
            s = got.get(n) or {"choices": [], "pick": "", "sure": False, "why": ""}
            sug = _clean_thing(s, est, rows, n)
        out.append({**r, "from_id": placed[n], "suggestion": sug})
    d = {"incident": number, "made_at": _now().isoformat(timespec="seconds"), "model": model(), "rows": out}
    lake.put(f"{_dir(number)}things-{_stamp()}.json", json.dumps(d, indent=1) + "\n")
    return d


def decide_thing(number: str, key: str, how: str, pick: str, by: str) -> dict:
    """One name decided: what it is on the estate. Kept in the global store at once. A match to a thing on the estate
    also adds the name as that thing's alias, as the person's, unless the thing already goes by it."""
    if how not in ("agree", "change"):
        raise ValueError("a name is agreed or changed")
    rows = {r["n"]: r for r in things(replay_text(number) or "")}
    row = next((r for r in rows.values() if r["key"] == key), None)
    if not row:
        raise ValueError(f"{number}'s replay doesn't name {key}")
    est = estate()
    if not (pick in est["nodes"] or pick in SPECIAL or (pick.startswith("same:") and pick[5:].isdigit()
                                                         and int(pick[5:]) in rows and int(pick[5:]) != row["n"])):
        raise ValueError("choose a thing on the estate, the same as another row, new or none")
    sug = next((r.get("suggestion") for r in (things_draft(number) or {}).get("rows", []) if r["key"] == key), None)
    d = {"incident": number, "thing": key, "type": row["type"], "name": row["name"], "decision": how, "pick": pick,
         "on": _thing_on(pick, rows, est), "suggested": (sug or {}).get("pick"), "by": by,
         "at": _now().isoformat(timespec="seconds")}
    lake.put(f"{DECISIONS}decision-{_stamp(fine=True)}.json", json.dumps(d, indent=1) + "\n")
    node = resolve(number, est).get(key, {}).get("node")
    alias = None
    if node:
        n = est["nodes"][node]
        known = {x.casefold() for x in [n.get("name") or ""] + _aliases(n) + list(n.get("names") or [])}
        if row["name"].casefold() not in known:
            from . import estate_build
            estate_build.decide("alias", node, row["name"], by=by)
            alias = {"thing": node, "name": row["name"]}
    return {**d, "alias": alias}


def things_view(number: str, est: dict | None = None) -> dict:
    """The replay's names: where each is placed (by its ids or by a person), the AI's suggestion for the rest."""
    est = est or estate()
    dr = things_draft(number)
    rows = {r["n"]: r for r in things(replay_text(number) or "")}
    sug = {r["key"]: r.get("suggestion") for r in (dr or {}).get("rows", [])}
    dd = decided_things(number)
    res = resolve(number, est)
    out = []
    for r in rows.values():
        s = res.get(r["key"])
        out.append({**r, "suggestion": sug.get(r["key"]), "decision": dd.get(r["key"]),
                    "placed": ({"how": s["how"], "pick": s["pick"], "label": _thing_on(s["pick"], rows, est)}
                               if s else None)})
    return {"made_at": dr["made_at"] if dr else None, "rows": out,
            "placed": sum(1 for r in out if r["placed"]), "total": len(out)}


THING_CHAT_PROMPT = PROMPTS / "thing_chat.md"
THING_CHAT_SCHEMA = {"type": "object", "additionalProperties": False,
                     "required": ["reply", "changes", "choices", "pick", "sure", "why"],
                     "properties": {"reply": {"type": "string"}, "changes": {"type": "boolean"},
                                    **{k: THING["properties"][k] for k in ("choices", "pick", "sure", "why")}}}


def chat_thing(number: str, key: str, suggestion: dict | None, messages: list[dict]) -> dict:
    """The expert and the AI about one name: the AI's reply, and the suggestion again when it changes."""
    text = replay_text(number) or ""
    est = estate()
    rows = {r["n"]: r for r in things(text)}
    row = next((r for r in rows.values() if r["key"] == key), None)
    if not row:
        raise ValueError(f"{number}'s replay doesn't name {key}")
    listing = "\n".join(f"{n} | {r['type']} | {r['name']} | {r['id'] or '—'} | {r['steps']}" for n, r in rows.items())
    talk = "\n".join(f"{m['role']}: {m['text']}" for m in messages)
    task = (THING_CHAT_PROMPT.read_text() + MARK + "## The replay\n\n" + text
            + "\n\n## The rows (n | type | name | id | steps)\n\n" + listing
            + "\n\n## Placed so far\n\n" + ("\n".join(settled_text(number, est)) or "None.")
            + "\n\n## The estate (id | what it is | other names)\n\n" + estate_text(est)
            + f"\n\n## The row you are on: {row['n']} | {row['type']} | {row['name']}"
            + f"\n\nThe suggestion now:\n{json.dumps(suggestion, indent=1)}\n\n## The conversation about it\n\n{talk}")

    def make() -> dict:
        return gateway.json_call(None, gateway.cached(task, MARK), THING_CHAT_SCHEMA, max_tokens=8000,
                                 effort="medium", model=model(), stream=True)
    out = gateway.job("learn-thing-chat", {"v": 1, "model": model(), "task": task}, make)
    return {"reply": out["reply"], "suggestion": _clean_thing(out, est, rows, row["n"]) if out["changes"] else None}
