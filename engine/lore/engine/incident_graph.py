"""Per incident, the last thing a pull does: its replay (data/graph/.../process.md, "Runbooks built on the estate").

The replay: one call writes what happened, step by step, from the incident's records exactly as pulled
(prompts/replay/write.md). Kept as `incidents/<number>/replay/replay.md`. The incident graph is no longer made
(matching is by the Signal the alert fired on); `statement` and `statement_text` read an old graph for the merge engine
until it goes.

Opus by default, the user's choice.
"""
from __future__ import annotations

from pathlib import Path

from .. import config
from ..collection import ingest
from ..storage import lake
from . import gateway

PROMPTS = Path(__file__).resolve().parents[1] / "prompts"
REPLAY_PROMPT = PROMPTS / "replay" / "write.md"
# Each record: its kind, as the prompts name it, and the file it is kept in.
RECORDS = (("ticket", "ticket.json"), ("monitoring", "itsi.json"), ("paging", "pagerduty.json"), ("chat", "slack.json"))
REPLAY = "replay.md"
RECORDS_MARK = "\n\n=== THE INCIDENT'S RECORDS ===\n\n"
MAX_TOKENS = 64000


def replay_model() -> str:
    """Opus by default. LORE_REPLAY_MODEL overrides it."""
    return config.env("LORE_REPLAY_MODEL", "claude-opus-5-5")


def records(number: str) -> str:
    """The incident's records exactly as pulled, each under its kind; a record not pulled is left out."""
    parts = []
    for kind, fname in RECORDS:
        body = lake.get(ingest.key(number, fname))
        if body is not None:
            parts.append(f"--- the {kind} record ({fname}) ---\n{body.strip()}")
    if not parts:
        raise ValueError(f"{number}: no records pulled")
    return "\n\n".join(parts)


def _call(kind: str, model: str, task: str) -> str:
    """One model call: the reply as written."""
    def make() -> dict:
        # the instructions come first and are the same for every incident: cached
        text, stop = gateway.call(None, gateway.cached(task, RECORDS_MARK), model, MAX_TOKENS, {"effort": "medium"},
                                  stream=True)
        if stop == "refusal":
            raise RuntimeError("model refused the request")
        if stop == "max_tokens":
            raise RuntimeError(f"reply cut off at max_tokens={MAX_TOKENS}")
        return {"text": text}
    return gateway.job(kind, {"v": 1, "model": model, "task": task}, make)["text"]


def write_replay(number: str) -> str:
    """The replay, from the incident's records, kept in the lake."""
    task = REPLAY_PROMPT.read_text() + RECORDS_MARK + records(number)
    text = _call("incident-replay", replay_model(), task).strip() + "\n"
    lake.put(ingest.key(number, REPLAY), text)
    return text


def _label(n: dict) -> str:
    return n.get("title") or n.get("name") or n.get("short_description") or n.get("id", "")


def statement(g: dict) -> dict:
    """The statement's fields, from the graph's own labels: the Trigger; the services affected, the one the Trigger is
    ON, those it IMPACTS and each with a Signal on an IF edge (a service only checked and ruled out is left out); and the conditions,
    each IF edge's Signal and condition."""
    nodes = {n.get("id"): n for n in g.get("nodes") or []}
    edges = g.get("edges") or []
    trigger = next((n for n in nodes.values() if n.get("type") == "Trigger"), {})
    owner = {e["to"]: e["from"] for e in edges if e.get("type") == "HAS"}   # Signal -> its Service
    services: list[str] = []
    conditions: list[str] = []

    def add(xs: list[str], x: str | None) -> None:
        if x and x not in xs:
            xs.append(x)
    for kind in ("ON", "IMPACTS"):
        for e in edges:
            if e.get("type") == kind:
                add(services, _label(nodes.get(e["to"], {})))
    for e in edges:
        if e.get("type") == "IF":
            sig = nodes.get(e["from"], {})
            add(services, _label(nodes.get(owner.get(e["from"]), {})) if owner.get(e["from"]) else None)
            add(conditions, f"{_label(sig)} {e.get('condition') or ''}".strip())
    return {"trigger": trigger.get("short_description") or "", "services": services, "conditions": conditions}


def statement_text(f: dict) -> str:
    """The fields as one line, the text the vector is made from."""
    parts = [f["trigger"]]
    if f["services"]:
        parts.append("affected: " + ", ".join(f["services"]))
    if f["conditions"]:
        parts.append("conditions: " + "; ".join(f["conditions"]))
    return " · ".join(p for p in parts if p)


def run(number: str) -> tuple[bool, str | None]:
    """The replay for one incident. Returns (True, None) once it is written."""
    write_replay(number)
    return True, None
