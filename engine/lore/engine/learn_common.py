"""What both halves of Learn read and write: the replay as it stands, the estate as the AI and the screen see it, and
the decisions people make, kept in one global store (`learn/decisions/decision-<UTC>.json`). learn.py walks the
replay's steps; references.py verifies its referenced names (things first, then steps)."""
from __future__ import annotations

import json
from datetime import datetime, timezone

from .. import config
from ..storage import estate_graph, incidents, lake

PROMPTS = config.PROMPTS_DIR / "learn"
MARK = "\n\n=== THE INCIDENT ===\n\n"
SPECIAL = ("new", "none")           # a pick that is not a node: new on the estate, or not on it
DECISIONS = "learn/decisions/"
CHOICES = {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["key", "label"],
                                      "properties": {"key": {"type": "string"}, "label": {"type": "string"}}}}


def now() -> datetime:
    return datetime.now(timezone.utc)


def stamp(fine: bool = False) -> str:
    return now().strftime("%Y%m%dT%H%M%S%fZ" if fine else "%Y%m%dT%H%M%SZ")


def learn_dir(number: str) -> str:
    """Where the AI's work on an incident is kept, beside its replay."""
    return f"{incidents.folder(number)}replay/learn/"


def replay_text(number: str) -> str | None:
    """The newest replay: a confirmed version if there is one, else the one the pull wrote."""
    versions = sorted(k for k in lake.keys(f"{incidents.folder(number)}replay/") if k.rsplit("/", 1)[-1].startswith("replay-"))
    return lake.get(versions[-1]) if versions else lake.get(incidents.key(number, "replay.md"))


# ------------------------------------------------------------------ the estate, as the AI and the screen see it

def estate() -> dict:
    """The live estate: its nodes by id, and each Signal's service (from HAS)."""
    g = estate_graph.get().read()
    nodes = {n["id"]: n for n in g["nodes"] if n.get("state") != "gone"}
    on = {e["to"]: e["from"] for e in g["edges"] if e["type"] == "HAS" and e["from"] in nodes}
    return {"nodes": nodes, "on": on}


def label(n: dict, est: dict) -> str:
    """A node as a person reads it: type · kind, name, and for a Signal the service it is on."""
    t = n["type"] + (f" · {n['kind']}" if n.get("kind") else "")
    svc = est["nodes"].get(est["on"].get(n["id"], ""), {}).get("name")
    return f"{t} \"{n.get('name', n['id'])}\"" + (f" on {svc}" if svc else "")


def aliases(n: dict) -> list[str]:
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
        al = aliases(n)
        lines.append(f"{n['id']} | {label(n, est)}" + (f" | also called: {', '.join(al)}" if al else ""))
    return "\n".join(lines)


# ------------------------------------------------------------------ the decisions: one global store

def decisions() -> list[dict]:
    """Every decision people have made, oldest first."""
    return [json.loads(lake.get(k)) for k in sorted(lake.keys(DECISIONS)) if k.endswith(".json")]


def write_decision(d: dict) -> dict:
    """One decision kept, stamped with when."""
    d = {**d, "at": now().isoformat(timespec="seconds")}
    lake.put(f"{DECISIONS}decision-{stamp(fine=True)}.json", json.dumps(d, indent=1) + "\n")
    return d
