"""Summarize (DESIGN.md, "Ingest", 3): one brief for a group, from its incidents' replays.

Each incident's replay (source_extract.run: every source extracted, merged, grouped into acts, with its
summary for people) is the machine's account of it; the brief reads the replays. Code does plumbing only: it hands the
replays to the brief, splits a large group into fixed-size batches in stored order, and stores the result. No
counting, ordering, clustering or assembly.
"""
from __future__ import annotations

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from .. import config
from ..storage import lake
from ..observability import telemetry
from . import framework, gateway, incident_types, source_extract

PROMPTS = Path(__file__).resolve().parents[1] / "prompts" / "summarize"
BRIEFS = "briefs/"                 # in the group's folder: one brief-<time>.json per brief; the newest is the latest
TEXT_SCHEMA = {"type": "object", "additionalProperties": False,
               "properties": {"text": {"type": "string"}}, "required": ["text"]}


def brief_model() -> str:
    """The model for the group brief (and its merge): Opus by default, one call per group, because a Sonnet brief
    dropped facts its incident summaries held (a test from the same summaries). LORE_BRIEF_MODEL overrides it."""
    return config.env("LORE_BRIEF_MODEL", "claude-opus-5-5")


def batch_size() -> int:
    """Replays per brief call: 8 by default, since a replay runs to about 15,000 tokens. LORE_BRIEF_BATCH overrides."""
    return int(config.env("LORE_BRIEF_BATCH", "8"))


def prompt(name: str) -> str:
    return (PROMPTS / f"{name}.md").read_text()


def _hash(*parts: str) -> str:
    return hashlib.sha256("\n\x00".join(parts).encode()).hexdigest()[:12]


def _call(system: str | None, task: str, kind: str) -> str:
    m = brief_model()
    return gateway.job("summarize", {"v": 1, "model": m, "system": system, "task": task}, lambda: gateway.json_call(
        system, task, TEXT_SCHEMA, max_tokens=64000, effort="medium", model=m, stream=True))["text"]


def replay(number: str) -> dict:
    """The incident's replay, brought up to date (source_extract.run; nothing is redone when it is current)."""
    return source_extract.run(number)


# ------------------------------------------------------------------ second pass: the group brief

def _summaries_text(items: list[dict]) -> str:
    return "\n\n".join(f"=== INCIDENT {r['incident']} ===\n{source_extract.replay_text(r)}" for r in items)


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
    """Bring the group's selected incidents' replays up to date, then write its brief into its folder. One run of
    the AI framework: the replays, then the brief, then storing it."""
    numbers = group["selected"]
    done = {"n": 0}

    def one(n: str) -> dict:
        r = replay(n)
        done["n"] += 1
        if progress:
            progress(f"replaying incidents: {done['n']} of {len(numbers)}")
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
    return {k: _hash(prompt(k)) for k in ("brief", "merge")}


def store_brief(group: dict, sums: list[dict], text: str, batches: int, of: list[str] | None = None) -> dict:
    """Store a brief in the group's folder as brief-<time>.json, with what it was written from: the incidents read,
    and (`of`) all the incidents of the type when only a representative set of them was read."""
    name, taken = f"brief-{stamp_now()}", set(brief_names(group["id"]))
    name = next(n for n in [name] + [f"{name}-{i}" for i in range(2, 100)] if n not in taken)
    rec = {"id": name, "group": group["id"], "label": group.get("label"), "incidents": [s["incident"] for s in sums],
           "brief": text, "batches": batches, "model": brief_model(), "replay_models": source_extract.models(),
           "prompts": _prompts(), "replays": {s["incident"]: s["stamp"] for s in sums},
           "made_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    if of is not None and list(of) != rec["incidents"]:
        rec["of"] = list(of)
    lake.put(incident_types.key(group["id"], f"{BRIEFS}{name}.json"), json.dumps(rec, indent=1) + "\n")
    return rec


def current_brief(group: dict, stamps: dict[str, str]) -> dict | None:
    """The group's newest brief, when it was written from exactly these incidents (all the group's selected ones,
    read whole or through a representative set) and these replays of the ones read (by stamp), with today's prompts
    and models: writing it again would read the same, so it is used as it is."""
    b = brief(group["id"])
    if b and (b.get("of") or b["incidents"]) == group["selected"] and b.get("replays") == stamps and b.get("prompts") == _prompts() \
            and b.get("model") == brief_model() and b.get("replay_models") == source_extract.models():
        return b
    return None
