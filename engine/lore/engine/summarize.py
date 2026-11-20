"""Summarize (DESIGN.md, "Ingest", 3): an incident summary per selected incident, then one brief for the group.

Two model passes. Code does plumbing only: it hands each incident's records to the first pass labelled by kind,
hands the summaries to the second pass, splits a large group into fixed-size batches in stored order, and stores
the results. No counting, ordering, clustering or assembly.
"""
from __future__ import annotations

import hashlib
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from .. import config
from ..collection import ingest
from ..storage import lake
from ..observability import telemetry
from . import framework, gateway, incident_types

PROMPTS = Path(__file__).resolve().parents[1] / "prompts" / "summarize"
BRIEFS = "briefs/"                 # in the group's folder: one brief-<time>.json per brief; the newest is the latest
TEXT_SCHEMA = {"type": "object", "additionalProperties": False,
               "properties": {"text": {"type": "string"}}, "required": ["text"]}
# Each record kind, as the prompts name it, and the file it is kept in. Never a product name in a prompt.
KINDS = (("monitoring", "itsi.json"), ("ticket", "ticket.json"), ("paging", "pagerduty.json"), ("chat", "slack.json"))
LORE_FIELDS = ("trigger", "vector")   # what Lore added to the ticket at ingest; not part of the record


def model() -> str:
    return config.env("LORE_SUMMARY_MODEL", "claude-sonnet-5-5")


def brief_model() -> str:
    """The model for the group brief (and its merge): Opus by default, one call per group, because a Sonnet brief
    dropped facts its incident summaries held (a test from the same summaries). LORE_BRIEF_MODEL overrides it."""
    return config.env("LORE_BRIEF_MODEL", "claude-opus-5-5")


def batch_size() -> int:
    return int(config.env("LORE_BRIEF_BATCH", "20"))


def prompt(name: str) -> str:
    return (PROMPTS / f"{name}.md").read_text()


def _hash(*parts: str) -> str:
    return hashlib.sha256("\n\x00".join(parts).encode()).hexdigest()[:12]


def _chat(ch: dict, tz=None) -> str:
    """A chat channel as readable lines: time, who, text (the channel's own users named). Chat keeps epoch
    seconds; they are shown in the incident's own time zone (tz), so all its records read on one clock."""
    names = {u["id"]: u.get("real_name") or u.get("name") for u in ch.get("users", [])}
    names.update({b["id"]: b["name"] for b in ch.get("bots", [])})
    out = [f"channel: #{ch['channel']['name']}; topic: {ch['channel'].get('topic', {}).get('value', '')}"]
    for m in ch.get("messages", []):
        at = datetime.fromtimestamp(float(m["ts"]), tz or timezone.utc).isoformat(timespec="seconds")
        who = m.get("username") or names.get(m.get("user"), m.get("user", ""))
        text = re.sub(r"<@(\w+)>", lambda x: "@" + str(names.get(x.group(1), x.group(1))), m["text"])
        out.append(f"{at} {who}: {text}")
    return "\n".join(out)


def records(number: str) -> str:
    """The incident's records, each labelled by kind, exactly as ingested (the chat made readable)."""
    parts = [f"INCIDENT {number}"]
    ticket = json.loads(lake.get(ingest.key(number)) or "{}")
    tz = datetime.fromisoformat(ticket["opened_at"]).tzinfo if ticket.get("opened_at") else None
    for kind, fname in KINDS:
        body = lake.get(ingest.key(number, fname))
        if body is None:
            parts.append(f"=== {kind.upper()} RECORD: not present ===")
            continue
        rec = json.loads(body)
        if kind == "ticket":
            rec = {k: v for k, v in rec.items() if k not in LORE_FIELDS}
        text = _chat(rec, tz) if kind == "chat" else json.dumps(rec, indent=1)
        parts.append(f"=== {kind.upper()} RECORD ===\n{text}")
    return "\n\n".join(parts)


def _call(system: str | None, task: str, kind: str) -> str:
    if kind == "incident":                      # the incident record: one JSON object, as the prompt shapes it
        return _record_call(task)
    m = brief_model()
    return gateway.job("summarize", {"v": 1, "model": m, "system": system, "task": task}, lambda: gateway.json_call(
        system, task, TEXT_SCHEMA, max_tokens=64000, effort="medium", model=m, stream=True))["text"]


# ------------------------------------------------------------------ first pass: an incident summary
# The summary is a structured record of the incident, one JSON object in the prompt's shape, kept as JSON in
# `record`. When the reply is not JSON, `record` is null, `error` says why, and `text` keeps the reply as written.

def _record_call(task: str) -> str:
    m = model()
    def make() -> dict:
        text, stop = gateway.call(None, task, m, 64000, {"effort": "medium"}, stream=True)
        if stop == "refusal":
            raise RuntimeError("model refused the request")
        if stop == "max_tokens":
            raise RuntimeError("reply cut off at max_tokens=64000")
        return {"text": text}
    return gateway.job("summarize", {"v": 2, "model": m, "task": task}, make)["text"]


def _parse(text: str) -> tuple[dict | None, str | None]:
    try:
        v = json.loads(text)
    except ValueError as e:
        return None, f"not JSON: {e}"
    return (v, None) if isinstance(v, dict) else (None, "not a JSON object")


def summary(number: str) -> dict | None:
    body = lake.get(ingest.key(number, "summary.json"))
    return json.loads(body) if body else None


def stamp_of(number: str) -> str:
    """What an incident's summary is compared on: its records, the prompt and the model."""
    return _hash(records(number), prompt("incident"), model())


def summarize_incident(number: str) -> dict:
    """The incident's summary, redone only when its records, the prompt or the model change."""
    recs = records(number)
    stamp = _hash(recs, prompt("incident"), model())
    have = summary(number)
    if have and have.get("stamp") == stamp:
        return {**have, "reused": True}
    text = _call(None, prompt("incident") + "\n\nTHE RECORDS:\n" + recs, "incident")
    parsed, error = _parse(text)
    rec = {"incident": number, "record": parsed, "error": error, **({"text": text} if parsed is None else {}),
           "model": model(), "prompt": _hash(prompt("incident")),
           "stamp": stamp, "made_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    lake.put(ingest.key(number, "summary.json"), json.dumps(rec, indent=1) + "\n")
    return rec


# ------------------------------------------------------------------ second pass: the group brief

def _summaries_text(items: list[dict]) -> str:
    return "\n\n".join(f"=== INCIDENT {s['incident']} ===\n{summary_text(s)}" for s in items)


def summary_text(s: dict) -> str:
    """An incident summary as the brief reads it: the record as JSON, or the reply as written when it was not JSON
    (and the text of a summary from before the record)."""
    return json.dumps(s["record"], indent=1) if s.get("record") is not None else s.get("text") or s.get("summary", "")


def write_brief(summaries: list[dict], progress=None, note: str | None = None) -> tuple[str, int]:
    """The brief from the summaries, in stored order. A group too large to read at once is briefed in fixed-size
    batches, then the partial briefs are merged by union. `note`, when given, says what the summaries are a part of
    (a large type read through a representative set). Returns the brief and the number of batches."""
    system = "You collate incident summaries into a brief, saying only what the summaries show."
    head = f"\n\nTHE INCIDENTS READ: {note}" if note else ""
    size = batch_size()
    if len(summaries) <= size:
        return _call(system, prompt("brief") + head + "\n\nTHE INCIDENT SUMMARIES:\n" + _summaries_text(summaries), "brief"), 1
    batches = [summaries[i:i + size] for i in range(0, len(summaries), size)]
    partial = []
    for n, b in enumerate(batches, start=1):
        if progress:
            progress(f"writing the brief: batch {n} of {len(batches)}")
        partial.append(_call(system, prompt("brief") + head + "\n\nTHE INCIDENT SUMMARIES:\n" + _summaries_text(b), "brief"))
    if progress:
        progress("merging the batch briefs")
    merged = _call(system, prompt("merge") + "\n\nTHE PARTIAL BRIEFS:\n" +
                   "\n\n".join(f"=== PARTIAL BRIEF {i} ===\n{p}" for i, p in enumerate(partial, start=1)), "merge")
    return merged, len(batches)


def stamp_now() -> str:
    """A UTC time for naming what a build makes: compact, sortable and safe in a key."""
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def brief_names(gid: str) -> list[str]:
    """The group's briefs by name (brief-<time>), newest first."""
    try:
        pfx = incident_types.key(gid, BRIEFS)
    except ValueError:   # no such saved group
        return []
    return sorted((k[len(pfx):-len(".json")] for k in lake.keys(pfx) if k.endswith(".json") and "/" not in k[len(pfx):]),
                  reverse=True)


def brief(gid: str, name: str | None = None) -> dict | None:
    """One of the group's briefs by name, or the newest."""
    names = brief_names(gid)
    if name is None:
        name = names[0] if names else None
    if name is None or name not in names:
        return None
    body = lake.get(incident_types.key(gid, f"{BRIEFS}{name}.json"))
    return json.loads(body) if body else None


def run(group: dict, progress=None) -> dict:
    """Summarize the group's selected incidents that lack a summary, then write its brief into its folder. One run of
    the AI framework: the summaries, then the brief, then storing it."""
    numbers = group["selected"]
    done = {"n": 0}

    def one(n: str) -> dict:
        r = summarize_incident(n)
        done["n"] += 1
        if progress:
            progress(f"summarizing incidents: {done['n']} of {len(numbers)}")
        return r

    def summaries(state: dict) -> dict:
        with ThreadPoolExecutor(max_workers=4) as pool:
            return {"sums": list(pool.map(telemetry.carry(one), numbers))}

    def write(state: dict) -> dict:
        if progress:
            progress("writing the brief")
        text, batches = write_brief(state["sums"], progress)
        return {"text": text, "batches": batches}

    def store(state: dict) -> dict:
        return {"name": store_brief(group, state["sums"], state["text"], state["batches"])["id"]}

    out = framework.run("summarize", [("summaries", summaries), ("brief", write), ("store", store)], {},
                        **{"lore.group": group["id"], "lore.incidents": len(numbers)})
    sums = out["sums"]
    return {"brief": out["name"], "summarized": [s["incident"] for s in sums if not s.get("reused")],
            "reused": [s["incident"] for s in sums if s.get("reused")], "batches": out["batches"]}


def _prompts() -> dict:
    return {k: _hash(prompt(k)) for k in ("incident", "brief", "merge")}


def store_brief(group: dict, sums: list[dict], text: str, batches: int, of: list[str] | None = None) -> dict:
    """Store a brief in the group's folder as brief-<time>.json, with what it was written from: the incidents read,
    and (`of`) all the incidents of the type when only a representative set of them was read."""
    name, taken = f"brief-{stamp_now()}", set(brief_names(group["id"]))
    name = next(n for n in [name] + [f"{name}-{i}" for i in range(2, 100)] if n not in taken)
    rec = {"id": name, "group": group["id"], "label": group.get("label"), "incidents": [s["incident"] for s in sums],
           "brief": text, "batches": batches, "model": brief_model(), "summary_model": model(), "prompts": _prompts(),
           "summaries": {s["incident"]: s["stamp"] for s in sums},
           "made_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    if of is not None and list(of) != rec["incidents"]:
        rec["of"] = list(of)
    lake.put(incident_types.key(group["id"], f"{BRIEFS}{name}.json"), json.dumps(rec, indent=1) + "\n")
    return rec


def current_brief(group: dict, stamps: dict[str, str]) -> dict | None:
    """The group's newest brief, when it was written from exactly these incidents (all the group's selected ones,
    read whole or through a representative set) and these summaries of the ones read (by stamp), with today's prompts
    and models: writing it again would read the same, so it is used as it is."""
    b = brief(group["id"])
    if b and (b.get("of") or b["incidents"]) == group["selected"] and b.get("summaries") == stamps and b.get("prompts") == _prompts() \
            and b.get("model") == brief_model() and b.get("summary_model") == model():
        return b
    return None
