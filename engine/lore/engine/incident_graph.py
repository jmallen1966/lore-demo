"""A pull, start to end: the tickets copied with their linked records (collection/ingest.py), then each pulled
incident's replay. The replay: one call writes what happened, step by step, from the incident's records exactly as
pulled (prompts/replay/write.md). Kept as `incidents/<number>/replay/replay.md`. The incident graph is no longer made
(matching is by the Signal the alert fired on); `statement` and `statement_text` read an old graph for the merge engine
until it goes."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from .. import config
from ..collection import ingest
from ..observability import telemetry
from ..storage import incidents, lake
from . import gateway

REPLAY_PROMPT = config.PROMPTS_DIR / "replay" / "write.md"
# Each record: its kind, as the prompts name it, and the file it is kept in.
RECORDS = (("ticket", "ticket.json"), ("monitoring", "itsi.json"), ("paging", "pagerduty.json"), ("chat", "slack.json"))
REPLAY = "replay.md"
RECORDS_MARK = "\n\n=== THE INCIDENT'S RECORDS ===\n\n"


def records(number: str) -> str:
    """The incident's records exactly as pulled, each under its kind; a record not pulled is left out."""
    parts = []
    for kind, fname in RECORDS:
        body = lake.get(incidents.key(number, fname))
        if body is not None:
            parts.append(f"--- the {kind} record ({fname}) ---\n{body.strip()}")
    if not parts:
        raise ValueError(f"{number}: no records pulled")
    return "\n\n".join(parts)


def write_replay(number: str) -> str:
    """The replay, from the incident's records, kept in the lake."""
    task = REPLAY_PROMPT.read_text() + RECORDS_MARK + records(number)
    text = gateway.ask("replay", task, mark=RECORDS_MARK).strip() + "\n"
    lake.put(incidents.key(number, REPLAY), text)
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


def pull(source: str, opened_from: str, numbers: list[str] | None = None, progress=None) -> dict:
    """Pull the chosen tickets with their records, then write each pulled incident's replay, four at a time. A replay
    that fails is listed under `unsummarized`, never fatal: it is written on the next pull. `unindexed` is kept for
    the panel; nothing fills it since the incident graph went."""
    result = ingest.pull(source, opened_from, numbers, progress)
    pulled = result["new"] + result["updated"]
    unsummarized: list[str] = []
    count = {"n": 0}

    def replay(number: str) -> None:
        try:
            write_replay(number)
        except Exception as e:   # never fatal: shown, and made again on the next pull
            unsummarized.append(f"{number}: {type(e).__name__}: {e}"[:200])
        count["n"] += 1
        if progress:
            progress(count["n"], len(pulled), "replaying")

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(telemetry.carry(replay), pulled))
    if unsummarized:
        telemetry.count("lore.collection.problems", len(unsummarized), description="tickets a pull could not finish",
                        **{"lore.source": source, "lore.problem": "unsummarized"})
    return {**result, "unsummarized": unsummarized, "unindexed": []}
