"""Extract each source (DESIGN.md, "Ingest", the first of the summary's two passes): one model call per source of an
incident, each handed one record exactly as ingested, labelled with its kind and short label, returning a structured
extract of what that source says (prompts/summarize/source.md). The second pass, which will stitch the extracts into
one account of the incident, is not built yet; nothing reads the extracts so far.

Code does plumbing and checks only. Each extract is kept beside its incident, `incidents/<number>/extracts/<kind>.json`:
the extract as JSON (or null, with the reply as written, when it is not JSON), the code checks, the model, the prompt
version and a stamp of the source, so it is redone only when the source, the prompt or the model changes.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from .. import config
from ..collection import ingest
from ..storage import lake
from . import gateway

PROMPT = Path(__file__).resolve().parents[1] / "prompts" / "summarize" / "source.md"
# Each source: its kind as the prompt names it, its short label for citations, and the file it is kept in.
SOURCES = (("monitoring", "mon", "itsi.json"), ("ticket", "ticket", "ticket.json"),
           ("paging", "page", "pagerduty.json"), ("chat", "chat", "slack.json"))
LORE_FIELDS = ("trigger", "vector", "similarity")   # what Lore added to the ticket; not part of the record
MAX_TOKENS = 64000


def model() -> str:
    """Sonnet by default, the user's choice. LORE_SOURCE_MODEL overrides it."""
    return config.env("LORE_SOURCE_MODEL", "claude-sonnet-5-5")


def prompt() -> str:
    return PROMPT.read_text()


def _hash(*parts: str) -> str:
    return hashlib.sha256("\n\x00".join(parts).encode()).hexdigest()[:12]


def _key(number: str, kind: str) -> str:
    """Where each step's output is kept: the replay, the machine's account, in the incident's own folder; the rest
    in its extracts folder."""
    return ingest.key(number, "replay.json" if kind == "replay" else f"extracts/{kind}.json")


def source(number: str, fname: str) -> str | None:
    """One record of the incident, exactly as ingested (the ticket without what Lore added to it)."""
    body = lake.get(ingest.key(number, fname))
    if body is None:
        return None
    if fname == "ticket.json":
        rec = json.loads(body)
        return json.dumps({k: v for k, v in rec.items() if k not in LORE_FIELDS}, indent=1)
    return body


SOURCE_MARK = "\n\nTHE SOURCE: "


def _task(kind: str, label: str, text: str) -> str:
    return f"{prompt()}{SOURCE_MARK}kind {kind}, label {label}\n\n{text}"


def _call(task: str) -> str:
    """One model call: the reply as written."""
    m = model()

    def make() -> dict:
        # the prompt is the same for every source: cached, so the next source reads it at a fraction of the price
        text, stop = gateway.call(None, gateway.cached(task, SOURCE_MARK), m, MAX_TOKENS, {"effort": "medium"}, stream=True)
        if stop == "refusal":
            raise RuntimeError("model refused the request")
        if stop == "max_tokens":
            raise RuntimeError(f"reply cut off at max_tokens={MAX_TOKENS}")
        return {"text": text}
    return gateway.job("extract-source", {"v": 1, "model": m, "task": task}, make)["text"]


def _parse(text: str) -> tuple[dict | None, str | None]:
    try:
        v = json.loads(text)
    except ValueError as e:
        return None, f"not JSON: {e}"
    return (v, None) if isinstance(v, dict) else (None, "not a JSON object")


def _cites(v) -> list[str]:
    """Every citation key anywhere in the extract."""
    if isinstance(v, dict):
        return [c for k, x in v.items() for c in (x if k in ("cite", "role_cite", "mentions") and isinstance(x, list)
                                                  else _cites(x)) if isinstance(c, str)]
    if isinstance(v, list):
        return [c for x in v for c in _cites(x)]
    return []


def _path(cite: str) -> str:
    """A citation's field path with any index or key in brackets made generic: users[alex].title -> users[].title."""
    return re.sub(r"\[[^\]]*\]", "[]", cite.split(":", 1)[1] if ":" in cite else cite)


def check(extract: dict, label: str) -> dict:
    """The code checks: every citation uses this source's label; every envelope value cites a path the extract lists
    as found; the events counted against the manifest's entries."""
    wrong_label = sorted({c for c in _cites(extract) if not c.startswith(label + ":")})
    found = {re.sub(r"\[[^\]]*\]", "[]", str(p)) for p in extract.get("envelope_fields_found") or []}
    unlisted = sorted({c for e in extract.get("envelope") or [] for c in e.get("cite") or []
                       if isinstance(c, str) and _path(c) not in found})
    events = len(extract.get("events") or [])
    entries = (extract.get("manifest") or {}).get("entries")
    return {"wrong_label": wrong_label, "envelope_cites_not_listed": unlisted, "events": events, "entries": entries,
            "events_match_entries": events == entries}


def load(number: str, kind: str) -> dict | None:
    body = lake.get(_key(number, kind))
    return json.loads(body) if body else None


def extract(number: str, kind: str, label: str, fname: str) -> dict | None:
    """One source's extract, redone only when the source, the prompt or the model changes; None when the incident
    has no such source."""
    text = source(number, fname)
    if text is None:
        return None
    stamp = _hash(text, prompt(), model())
    have = load(number, kind)
    if have and have.get("stamp") == stamp:
        return {**have, "reused": True}
    reply = _call(_task(kind, label, text))
    parsed, error = _parse(reply)
    rec = {"incident": number, "kind": kind, "label": label, "extract": parsed, "error": error,
           **({"text": reply} if parsed is None else {}), "checks": check(parsed, label) if parsed else None,
           "model": model(), "prompt": _hash(prompt()), "stamp": stamp,
           "made_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    lake.put(_key(number, kind), json.dumps(rec, indent=1) + "\n")
    return rec


def extract_all(number: str) -> dict[str, dict]:
    """Every source the incident has, one call each."""
    out = {}
    for kind, label, fname in SOURCES:
        rec = extract(number, kind, label, fname)
        if rec is not None:
            out[kind] = rec
    return out


# ------------------------------------------------------------------ the merge: all the extracts as one, in code

ORDER = [kind for kind, _, _ in SOURCES]          # where two entries share a time: monitoring, ticket, paging, chat
MERGED = "merged"


def _instant(at) -> datetime | None:
    """A time as a real instant, so times in different offsets sort together; None when it is not one."""
    if not isinstance(at, str):
        return None
    try:
        t = datetime.fromisoformat(at.replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else None


def _in_order(items: list[dict]) -> list[dict]:
    """Items from every source in time order; a tie goes by source (ORDER), then by the source's own order. An item
    with no usable time goes at the end, marked, never dropped."""
    timed = [x for x in items if _instant(x.get("at")) is not None]
    untimed = [{**x, "untimed": True} for x in items if _instant(x.get("at")) is None]
    timed.sort(key=lambda x: (_instant(x["at"]), ORDER.index(x["source_kind"]), x["source_order"]))
    return timed + untimed


def merge(number: str) -> dict:
    """The incident's extracts put together by code, with no judgement: every event and signal from every source in
    one time order, each kept with its source; identifiers, envelope and unextracted items together, each labelled by
    source; people by exact name, every source's role and mentions side by side. Nothing is removed as a duplicate:
    two sources recording one thing stay two entries. Kept as `incidents/<number>/extracts/merged.json`."""
    got, missing = {}, []
    for kind, label, fname in SOURCES:
        if lake.get(ingest.key(number, fname)) is None:
            continue
        rec = load(number, kind)
        if not rec or not rec.get("extract"):
            missing.append({"source": label, "kind": kind,
                            "why": "not extracted yet" if not rec else rec.get("error") or "no extract"})
            continue
        got[kind] = (label, rec)

    def each(field: str) -> list[dict]:
        return [{"source": label, "source_kind": kind, "source_order": i, **x}
                for kind, (label, rec) in got.items() for i, x in enumerate(rec["extract"].get(field) or [])
                if isinstance(x, dict)]

    def plain(items: list[dict]) -> list[dict]:
        return [{k: v for k, v in x.items() if k not in ("source_kind", "source_order")} for x in items]

    people: dict[str, dict] = {}
    for kind, (label, rec) in got.items():
        for p in rec["extract"].get("people") or []:
            name = p.get("name") if isinstance(p.get("name"), str) else json.dumps(p.get("name"))
            people.setdefault(name, {"name": name, "by_source": []})["by_source"].append(
                {"source": label, **{k: v for k, v in p.items() if k != "name"}})

    out = {"incident": number, "sources": [label for label, _ in got.values()], "not_merged": missing,
           "from": {kind: {"stamp": rec.get("stamp"), "made_at": rec.get("made_at")} for kind, (_, rec) in got.items()},
           "manifests": {label: rec["extract"].get("manifest") for label, rec in got.values()},
           "identifiers": plain(each("identifiers")),
           "envelope_fields_found": {label: rec["extract"].get("envelope_fields_found") or [] for label, rec in got.values()},
           "envelope": plain(each("envelope")),
           "people": list(people.values()),
           "signals": plain(_in_order(each("signals"))),
           "events": plain(_in_order(each("events"))),
           "unextracted": plain(each("unextracted")),
           "made_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    lake.put(_key(number, MERGED), json.dumps(out, indent=1) + "\n")
    return out


# ------------------------------------------------------------------ records of the same act, grouped by the model

GROUP_PROMPT = PROMPT.parent / "group.md"
GROUPS = "groups"


def group_model() -> str:
    """Sonnet by default, the user's choice. LORE_GROUP_MODEL overrides it."""
    return config.env("LORE_GROUP_MODEL", "claude-sonnet-5-5")


def _records(merged: dict) -> list[dict]:
    """The merged events as the grouping call sees them, each with a short id of its own (r1, r2, ...) that maps
    back to exactly one record: its source, time, actor, kind and words."""
    return [{"id": f"r{i + 1}", "source": e.get("source"), "at": e.get("at"), "actor": e.get("actor"),
             "entry_kind": e.get("entry_kind"), "says": e.get("says")} for i, e in enumerate(merged.get("events") or [])]


# The reply's shape, enforced by the API (structured output): the model replied with a sentence and a code fence
# around the JSON in four of seven incidents when asked for JSON in words alone.
GROUPS_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["groups"],
                 "properties": {"groups": {"type": "array", "items": {"type": "array", "items": {"type": "string"}}}}}


def _group_call(task: str) -> str:
    m = group_model()
    return json.dumps(gateway.job("group-acts", {"v": 2, "model": m, "task": task}, lambda: gateway.json_call(
        None, task, GROUPS_SCHEMA, max_tokens=MAX_TOKENS, effort="medium", model=m, stream=True)))


def check_groups(groups, records: list[dict]) -> dict:
    """The code checks: every record in exactly one group, no id that is not a record; and, as a warning, any group
    holding two records from the same source (by the prompt's rules, almost always a mistake)."""
    ids = [r["id"] for r in records]
    seen = [x for g in groups if isinstance(g, list) for x in g]
    source = {r["id"]: r["source"] for r in records}
    same = [g for g in groups if isinstance(g, list) and len({source.get(x) for x in g}) < len(g)]
    return {"missing": [i for i in ids if i not in seen], "twice": sorted({x for x in seen if seen.count(x) > 1}),
            "unknown": sorted({x for x in seen if x not in source}, key=str), "same_source_groups": same,
            "groups": len(groups), "records": len(ids),
            "ok": set(seen) == set(ids) and len(seen) == len(ids)}


def group(number: str) -> dict:
    """The merged records of one incident grouped into acts, the whole incident in one call. Kept as
    `incidents/<number>/extracts/groups.json`: the records with their ids (and each one's citations), the groups as
    ids, and the checks; redone only when the merged records, the prompt or the model change."""
    merged = load(number, MERGED)
    if not merged:
        raise ValueError(f"{number} has no merged extract")
    records = _records(merged)
    body = json.dumps(records, indent=1)
    stamp = _hash(body, GROUP_PROMPT.read_text(), group_model())
    have = load(number, GROUPS)
    if have and have.get("stamp") == stamp and not have.get("error"):     # a failed reply is tried again
        return {**have, "reused": True}
    reply = _group_call(GROUP_PROMPT.read_text() + "\n\nTHE RECORDS (group them by their id):\n" + body)
    parsed, error = _parse(reply)
    groups = (parsed or {}).get("groups") if parsed else None
    rec = {"incident": number,
           "records": [{**r, "cite": e.get("cite")} for r, e in zip(records, merged.get("events") or [])],
           "groups": groups, "error": error if parsed is None else (None if isinstance(groups, list) else "no groups list"),
           **({"text": reply} if parsed is None else {}),
           "checks": check_groups(groups, records) if isinstance(groups, list) else None,
           "model": group_model(), "prompt": _hash(GROUP_PROMPT.read_text()), "stamp": stamp,
           "made_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    lake.put(_key(number, GROUPS), json.dumps(rec, indent=1) + "\n")
    return rec


# ------------------------------------------------------------------ the replay: the groups as numbered acts, in code

REPLAY = "replay"


def _offset(number: str):
    """The incident's own clock: the ticket's offset, from when it was opened; None when the ticket gives none."""
    body = lake.get(ingest.key(number))
    opened = json.loads(body).get("opened_at") if body else None
    t = _instant(opened)
    return t.tzinfo if t else None


def replay(number: str) -> dict:
    """The incident as a timeline of acts, by code alone: each group of records becomes one act, numbered in time
    order (its earliest record's time; a tie goes by merged order), carrying every record with its own source, time,
    actor and words. Each act's time is its earliest record's, on the incident's own clock (the ticket's offset),
    so all acts read on one clock; every record keeps its own time as the source gave it. Kept with the sources,
    identifiers, envelope, people and signals as `incidents/<number>/replay.json`: the machine's account."""
    merged, grouped = load(number, MERGED), load(number, GROUPS)
    if not merged or not grouped or not grouped.get("groups"):
        raise ValueError(f"{number} has no merged records or no groups")
    events = merged["events"]
    index = {f"r{i + 1}": i for i in range(len(events))}
    tz = _offset(number)
    acts = []
    for g in grouped["groups"]:
        at_ids = sorted((index[x] for x in g if x in index))
        if not at_ids:
            continue
        recs = [events[i] for i in at_ids]
        times = [t for t in (_instant(r.get("at")) for r in recs) if t is not None]
        first = min(times) if times else None
        acts.append({"_key": (first is None, first or datetime.min.replace(tzinfo=timezone.utc), at_ids[0]),
                     "at": (first.astimezone(tz) if tz else first).isoformat() if first else None,
                     "records": [{"id": f"r{i + 1}", **{k: v for k, v in events[i].items() if k != "untimed"}}
                                 for i in at_ids],
                     "cite": [c for r in recs for c in (r.get("cite") or [])]})
    acts.sort(key=lambda a: a.pop("_key"))
    for n, a in enumerate(acts, 1):
        a["act"] = n
    out = {"incident": number, "clock": str(tz) if tz else None, "manifests": merged.get("manifests"),
           "identifiers": merged.get("identifiers"), "envelope": merged.get("envelope"), "people": merged.get("people"),
           "signals": merged.get("signals"),
           "timeline": [{"act": a["act"], "at": a["at"], "records": a["records"], "cite": a["cite"]} for a in acts],
           "made_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    lake.put(_key(number, REPLAY), json.dumps(out, indent=1) + "\n")
    return out


# ------------------------------------------------------------------ the render: the replay for people, by the model

RENDER_PROMPT = PROMPT.parent / "render.md"
# The guardrails and the render both read the replay first, identically, then their own instructions: the replay is
# cached by the first and read from the cache by the second.
REPLAY_END = "\n\n=== END OF THE REPLAY ===\n\n"


def _replay_core(rep: dict) -> str:
    """The replay as the guardrails, the forks and the render read it: everything but its own guardrails and forks
    and when it was made."""
    return json.dumps({k: v for k, v in rep.items() if k not in ("made_at", "stamp", "guardrails", "forks")}, indent=1)
RENDER = "render"
ABSENCE = re.compile(r"\b(not recorded|not stated|not given|unknown|none recorded|no reason|n/?a)\b", re.I)


def render_model() -> str:
    """Sonnet by default. LORE_RENDER_MODEL overrides it."""
    return config.env("LORE_RENDER_MODEL", "claude-sonnet-5-5")


def _render_call(task: str) -> str:
    m = render_model()

    def make() -> dict:
        text, stop = gateway.call(None, gateway.cached(task, REPLAY_END), m, MAX_TOKENS, {"effort": "medium"}, stream=True)
        if stop == "refusal":
            raise RuntimeError("model refused the request")
        if stop == "max_tokens":
            raise RuntimeError(f"reply cut off at max_tokens={MAX_TOKENS}")
        return {"text": text}
    return gateway.job("render-incident", {"v": 1, "model": m, "task": task}, make)["text"]


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def check_render(text: str, timeline: list[dict]) -> dict:
    """The code checks on the table: one row per act, in order; each row's citations belong to its act; no words of
    absence in why or result; and the narrative's length."""
    lines = text.splitlines()
    rows = [_cells(l) for l in lines if l.strip().startswith("|")]
    head = [c.lower().strip("`") for c in rows[0]] if rows else []
    body = [r for r in rows[1:] if not all(set(c) <= set(":- ") for c in r)]
    col = {h: i for i, h in enumerate(head)}
    acts = {a["act"]: set(a["cite"]) for a in timeline}
    numbers, foreign, absence = [], [], []
    for r in body:
        get = lambda h: r[col[h]] if h in col and col[h] < len(r) else ""   # noqa: E731
        try:
            n = int(get("#").strip("` "))
        except ValueError:
            n = None
        numbers.append(n)
        cites = {c.strip(" `") for c in re.split(r"[,;<>]|br/?", get("cite")) if c.strip(" `")}
        if n in acts and cites - acts[n]:
            foreign.append({"act": n, "not_its_own": sorted(cites - acts[n])})
        for h in ("why", "result"):
            if ABSENCE.search(get(h)):
                absence.append({"act": n, "column": h, "text": get(h)})
    after = "\n".join(l for l in lines if not l.strip().startswith("|")).strip()
    expected = [a["act"] for a in timeline]
    return {"columns": head, "rows": len(body), "acts": len(expected), "in_order": numbers == expected,
            "missing": [n for n in expected if n not in numbers], "extra": [n for n in numbers if n not in acts],
            "foreign_cites": foreign, "absence_words": absence, "narrative_words": len(after.split())}


def _plain(v) -> str | None:
    return v if isinstance(v, str) and v.strip() else None


def guardrails_text(items: list[dict] | None) -> str:
    """The incident's guardrails as people read them, by code from guardrails.json: one line each."""
    lines = []
    for g in items or []:
        acts = ", ".join(f"#{n}" for n in g.get("acts") or [])
        if g.get("kind") == "approval":
            line = f"- **Only with approval:** {g.get('action')}"
            if _plain(g.get("approver")):
                line += f", approved by {g['approver']}"
            if _plain(g.get("condition")):
                line += f"; when “{g['condition']}”"
        else:
            line = f"- **Never:** {g.get('action')}"
        if _plain(g.get("reason")):
            line += f" — “{g['reason']}”"
        lines.append(f"{line} ({g.get('stated_by')}; act {acts})")
    return "\n".join(lines)


FORK_WORD = {"ruled_out": "Ruled out", "declined": "Declined", "held": "Held", "chosen": "Chosen"}


def forks_text(items: list[dict] | None) -> str:
    """The incident's forks as people read them, by code from forks.json: one line each, in the order reached."""
    lines = []
    for f in items or []:
        acts = ", ".join(f"#{n}" for n in f.get("acts") or [])
        line = f"- **{FORK_WORD.get(f.get('kind'), f.get('kind'))}:** {f.get('decision')} — {f.get('taken')}"
        if f.get("set_aside") and f.get("kind") in ("declined", "chosen"):
            line += f"; set aside: {'; '.join(f['set_aside'])}"
        for label, k in (("showed", "showed"), ("reason", "reason"), ("released by", "released_by")):
            if _plain(f.get(k)):
                line += f"; {label} “{f[k]}”"
        lines.append(f"{line} ({f.get('decided_by')}; act {acts})")
    return "\n".join(lines)


def summary_text(text: str, guardrails_: list[dict] | None = None, forks_: list[dict] | None = None) -> str:
    """The render as people read it: the narrative on top, then the incident's guardrails and its forks, then the
    table of acts (the model writes the table first)."""
    lines = text.strip().splitlines()
    table = "\n".join(l for l in lines if l.strip().startswith("|")).strip()
    narrative = "\n".join(l for l in lines if not l.strip().startswith("|")).strip()
    rails, paths = guardrails_text(guardrails_), forks_text(forks_)
    parts = [narrative, f"## Guardrails\n\n{rails}" if rails else "", f"## Forks\n\n{paths}" if paths else "",
             f"## Acts\n\n{table}" if narrative or rails or paths else table]
    return "\n\n".join(p for p in parts if p) + "\n"


def render(number: str) -> dict:
    """The replay as people read it (prompts/summarize/render.md): a table of the acts and a short narrative, for
    reading and, in the expert interview, correcting; each row's number and citations point at one act and its
    records in the replay. The model's reply and the checks are kept as `incidents/<number>/extracts/render.json`;
    what people read, the narrative on top and the table under it, as `incidents/<number>/summary.md`."""
    rep = load(number, REPLAY) or replay(number)
    body = json.dumps({k: v for k, v in rep.items() if k not in ("made_at", "stamp")}, indent=1)   # guardrails too
    stamp = _hash(body, RENDER_PROMPT.read_text(), render_model())
    rails = json.dumps({"guardrails": rep.get("guardrails") or [], "forks": rep.get("forks") or []}, indent=1)
    have = load(number, RENDER)
    if have and have.get("stamp") == stamp and not have.get("error"):
        lake.put(ingest.key(number, "summary.md"), summary_text(have["text"], rep.get("guardrails"), rep.get("forks")))
        return {**have, "reused": True}
    text = _render_call("THE REPLAY:\n" + _replay_core(rep) + REPLAY_END + "THE GUARDRAILS AND FORKS IT CARRIES:\n" + rails
                        + "\n\n" + RENDER_PROMPT.read_text())
    rec = {"incident": number, "text": text, "error": None, "checks": check_render(text, rep["timeline"]),
           "model": render_model(), "prompt": _hash(RENDER_PROMPT.read_text()), "stamp": stamp,
           "made_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    lake.put(_key(number, RENDER), json.dumps(rec, indent=1) + "\n")
    lake.put(ingest.key(number, "summary.md"), summary_text(text, rep.get("guardrails"), rep.get("forks")))
    return rec


# ------------------------------------------------------------------ the guardrails the incident shows, by the model

GUARD_PROMPT = PROMPT.parent / "guardrails.md"
GUARDRAILS = "guardrails"
_GAP = {"type": "object", "additionalProperties": False, "required": ["value", "why"],
        "properties": {"value": {"type": "null"}, "why": {"type": "string"}}}
_TEXT_OR_GAP = {"anyOf": [{"type": "string"}, _GAP]}
GUARDRAILS_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["guardrails"], "properties": {
    "guardrails": {"type": "array", "items": {"type": "object", "additionalProperties": False,
        "required": ["id", "kind", "action", "approver", "condition", "reason", "stated_by", "acts", "cite"],
        "properties": {"id": {"type": "string"}, "kind": {"type": "string", "enum": ["never", "approval"]},
                       "action": {"type": "string"}, "approver": _TEXT_OR_GAP, "condition": _TEXT_OR_GAP,
                       "reason": _TEXT_OR_GAP, "stated_by": {"type": "string"},
                       "acts": {"type": "array", "items": {"type": "integer"}},
                       "cite": {"type": "array", "items": {"type": "string"}}}}}}}


def guard_model() -> str:
    """Sonnet by default. LORE_GUARDRAILS_MODEL overrides it."""
    return config.env("LORE_GUARDRAILS_MODEL", "claude-sonnet-5-5")


def _guard_call(task: str) -> str:
    m = guard_model()
    return json.dumps(gateway.job("incident-guardrails", {"v": 1, "model": m, "task": task}, lambda: gateway.json_call(
        None, gateway.cached(task, REPLAY_END), GUARDRAILS_SCHEMA, max_tokens=MAX_TOKENS, effort="medium", model=m,
        stream=True)))


def check_guardrails(items: list[dict], timeline: list[dict]) -> dict:
    """The code checks: each guardrail rests on acts that exist and cites only what those acts carry; identifiers
    are lowercase, hyphenated and used once; and, as a warning, an approval with no approver."""
    acts = {a["act"]: set(a["cite"]) for a in timeline}
    ids = [g.get("id") for g in items]
    return {"guardrails": len(items),
            "unknown_acts": [{"id": g.get("id"), "acts": [n for n in g.get("acts") or [] if n not in acts]}
                             for g in items if any(n not in acts for n in g.get("acts") or [])],
            "foreign_cites": [{"id": g.get("id"), "not_its_acts": sorted(set(g.get("cite") or [])
                                                                         - set().union(*(acts.get(n, set()) for n in g.get("acts") or [])))}
                              for g in items if set(g.get("cite") or []) - set().union(*(acts.get(n, set()) for n in g.get("acts") or []))],
            "bad_ids": [i for i in ids if not isinstance(i, str) or not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)+", i)],
            "twice": sorted({i for i in ids if ids.count(i) > 1}),
            "approval_without_approver": [g.get("id") for g in items if g.get("kind") == "approval"
                                          and not isinstance(g.get("approver"), str)]}


def guardrails(number: str) -> dict:
    """The guardrails the incident shows (prompts/summarize/guardrails.md), from its replay: what the responders would
    not do, and what they did only once a role approved it, each resting on acts and citing their records. Kept with
    the checks as `incidents/<number>/extracts/guardrails.json`; the replay carries them too."""
    rep = load(number, REPLAY)
    if not rep:
        raise ValueError(f"{number} has no replay")
    body = _replay_core(rep)
    stamp = _hash(body, GUARD_PROMPT.read_text(), guard_model())
    have = load(number, GUARDRAILS)
    if have and have.get("stamp") == stamp and not have.get("error"):
        return {**have, "reused": True}
    parsed, error = _parse(_guard_call("THE REPLAY:\n" + body + REPLAY_END + GUARD_PROMPT.read_text()))
    items = (parsed or {}).get("guardrails")
    if not isinstance(items, list):
        error, items = error or "no guardrails list", None
    rec = {"incident": number, "guardrails": items, "error": error,
           "checks": check_guardrails(items, rep["timeline"]) if items is not None else None,
           "model": guard_model(), "prompt": _hash(GUARD_PROMPT.read_text()), "stamp": stamp,
           "made_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    lake.put(_key(number, GUARDRAILS), json.dumps(rec, indent=1) + "\n")
    return rec


# ------------------------------------------------------------------ the forks of the incident, by the model

FORK_PROMPT = PROMPT.parent / "forks.md"
FORKS = "forks"
FORKS_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["forks"], "properties": {
    "forks": {"type": "array", "items": {"type": "object", "additionalProperties": False,
        "required": ["id", "kind", "decision", "taken", "set_aside", "showed", "reason", "released_by", "decided_by",
                     "acts", "cite"],
        "properties": {"id": {"type": "string"},
                       "kind": {"type": "string", "enum": ["ruled_out", "declined", "held", "chosen"]},
                       "decision": {"type": "string"}, "taken": {"type": "string"},
                       "set_aside": {"type": "array", "items": {"type": "string"}},
                       "showed": _TEXT_OR_GAP, "reason": _TEXT_OR_GAP, "released_by": _TEXT_OR_GAP,
                       "decided_by": {"type": "string"},
                       "acts": {"type": "array", "items": {"type": "integer"}},
                       "cite": {"type": "array", "items": {"type": "string"}}}}}}}


def fork_model() -> str:
    """Sonnet by default. LORE_FORKS_MODEL overrides it."""
    return config.env("LORE_FORKS_MODEL", "claude-sonnet-5-5")


def _fork_call(task: str) -> str:
    m = fork_model()
    return json.dumps(gateway.job("incident-forks", {"v": 1, "model": m, "task": task}, lambda: gateway.json_call(
        None, gateway.cached(task, REPLAY_END), FORKS_SCHEMA, max_tokens=MAX_TOKENS, effort="medium", model=m,
        stream=True)))


def check_forks(items: list[dict], timeline: list[dict]) -> dict:
    """The code checks: each fork rests on acts that exist and cites only what those acts carry; identifiers are
    lowercase, hyphenated and used once; and, as warnings, a
    held fork with nothing recorded as releasing it, a declined or chosen fork naming no alternative, and a fork
    other than held that names what released it."""
    base = check_guardrails(items, timeline)                 # the same act, cite and identifier checks
    return {"forks": len(items), **{k: v for k, v in base.items() if k in ("unknown_acts", "foreign_cites", "bad_ids", "twice")},
            "held_without_release": [f.get("id") for f in items if f.get("kind") == "held" and not isinstance(f.get("released_by"), str)],
            "no_alternative": [f.get("id") for f in items if f.get("kind") in ("declined", "chosen") and not f.get("set_aside")],
            "release_on_other_kind": [f.get("id") for f in items if f.get("kind") != "held" and isinstance(f.get("released_by"), str)]}


def forks(number: str) -> dict:
    """The forks of the incident (prompts/summarize/forks.md), from its replay: where the responders chose between
    paths, which they took and what they set aside, each resting on acts and citing their records. Kept with the
    checks as `incidents/<number>/extracts/forks.json`. Reads the replay as the guardrails and the render do, so the
    replay is read from the prompt cache."""
    rep = load(number, REPLAY)
    if not rep:
        raise ValueError(f"{number} has no replay")
    body = _replay_core(rep)
    stamp = _hash(body, FORK_PROMPT.read_text(), fork_model())
    have = load(number, FORKS)
    if have and have.get("stamp") == stamp and not have.get("error"):
        return {**have, "reused": True}
    parsed, error = _parse(_fork_call("THE REPLAY:\n" + body + REPLAY_END + FORK_PROMPT.read_text()))
    items = (parsed or {}).get("forks")
    if not isinstance(items, list):
        error, items = error or "no forks list", None
    else:                                                    # in the order the incident reached them, by code
        items = sorted(items, key=lambda f: min(f.get("acts") or [10 ** 9]))
    rec = {"incident": number, "forks": items, "error": error,
           "checks": check_forks(items, rep["timeline"]) if items is not None else None,
           "model": fork_model(), "prompt": _hash(FORK_PROMPT.read_text()), "stamp": stamp,
           "made_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    lake.put(_key(number, FORKS), json.dumps(rec, indent=1) + "\n")
    return rec


# ------------------------------------------------------------------ one incident, start to end

def models() -> dict:
    return {"source": model(), "group": group_model(), "guardrails": guard_model(), "forks": fork_model(),
            "render": render_model()}


def stamp_of(number: str) -> str:
    """What an incident's replay is compared on: its sources as ingested, the prompts and the models. No model is
    called; a replay with this stamp is up to date."""
    texts = [source(number, fname) or "" for _, _, fname in SOURCES]
    return _hash(*texts, prompt(), GROUP_PROMPT.read_text(), GUARD_PROMPT.read_text(), FORK_PROMPT.read_text(),
                 RENDER_PROMPT.read_text(), json.dumps(models()))


def run(number: str, progress=None) -> dict:
    """The incident's replay, start to end: each source extracted (one call each), merged in code, its records
    grouped into acts (one call), the replay built in code, and the render (one call) written as summary.md. Each
    step is redone only when what it reads has changed; an up-to-date replay costs nothing. Raises when a source
    could not be extracted, so no replay is ever built with a source missing. Then the guardrails the incident shows
    and its forks (one call each), merged into the replay, so `replay.json` is the one document for the machine.
    Last, the similarity statement from the narrative (one Haiku call), whose vector the similarity search uses."""
    stamp = stamp_of(number)
    have = load(number, REPLAY)
    if have and have.get("stamp") == stamp and lake.get(ingest.key(number, "summary.md")) is not None:
        ingest.restate(number)                        # the similarity statement, if the narrative is newer
        return {**have, "reused": True}
    from concurrent.futures import ThreadPoolExecutor
    from ..observability import telemetry
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(telemetry.carry(lambda s: extract(number, *s)), SOURCES))
    merged = merge(number)
    if merged["not_merged"]:
        raise RuntimeError("a source was not extracted: " + "; ".join(f"{m['kind']}: {m['why']}" for m in merged["not_merged"]))
    g = group(number)
    if g.get("error") or not (g.get("checks") or {}).get("ok"):
        raise RuntimeError(f"the records were not grouped into acts: {g.get('error') or g.get('checks')}")
    rep = replay(number)
    lake.put(_key(number, REPLAY), json.dumps(rep, indent=1) + "\n")
    g = guardrails(number)
    if g.get("error"):
        raise RuntimeError(f"the guardrails were not extracted: {g['error']}")
    rep["guardrails"] = g["guardrails"]               # one document: the replay carries the incident's guardrails
    f = forks(number)
    if f.get("error"):
        raise RuntimeError(f"the forks were not extracted: {f['error']}")
    rep["forks"] = f["forks"]                          # ... and its forks
    rep["stamp"] = stamp
    lake.put(_key(number, REPLAY), json.dumps(rep, indent=1) + "\n")
    render(number)
    ingest.restate(number)                            # last: the similarity statement, from the narrative
    return rep


def replay_text(rep: dict) -> str:
    """An incident's replay as the brief reads it: compact JSON, everything but when it was made."""
    return json.dumps({k: v for k, v in rep.items() if k not in ("made_at", "stamp", "reused")}, separators=(",", ":"),
                      ensure_ascii=False)
