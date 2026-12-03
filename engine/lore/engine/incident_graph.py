"""Per incident, after the pull: the incident's graph, its replay, then its statement and vector (data/graph/.../process.md).

1. The graph: one call maps the incident's records, exactly as pulled, into nodes and edges of the runbook graph
   schema (prompts/graph/map.md, with prompts/graph/schema.yaml in it). Kept as `incidents/<number>/replay/graph.json`.
2. The replay: one call writes what happened, in prose, for people, from the records and the graph, using the
   graph's names (prompts/replay/write.md). Kept as `incidents/<number>/replay/replay.md`. Nothing waits on it.
3. The statement: what the similarity search finds the incident by, built by code from the graph's own labels (its
   Trigger, the services affected, the conditions), and its vector. Kept in `incidents/<number>/replay/similarity.json`,
   the record, and indexed in FalkorDB, where Capture's similarity search runs.

Both are Opus by default, the user's choice.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from .. import config
from ..collection import ingest
from ..storage import embed, lake
from . import gateway

PROMPTS = Path(__file__).resolve().parents[1] / "prompts"
GRAPH_PROMPT = PROMPTS / "graph" / "map.md"
SCHEMA = PROMPTS / "graph" / "schema.yaml"
REPLAY_PROMPT = PROMPTS / "replay" / "write.md"
# Each record: its kind, as the prompts name it, and the file it is kept in.
RECORDS = (("ticket", "ticket.json"), ("monitoring", "itsi.json"), ("paging", "pagerduty.json"), ("chat", "slack.json"))
GRAPH = "graph.json"
REPLAY = "replay.md"
RECORDS_MARK = "\n\n=== THE INCIDENT'S RECORDS ===\n\n"
MAX_TOKENS = 64000


def graph_model() -> str:
    """Opus by default. LORE_GRAPH_MODEL overrides it."""
    return config.env("LORE_GRAPH_MODEL", "claude-opus-5-5")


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


def _json(text: str) -> dict:
    """The reply as a JSON object; a code fence around it is allowed."""
    t = text.strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else ""
        t = t.rsplit("```", 1)[0]
    v = json.loads(t)
    if not isinstance(v, dict):
        raise ValueError("graph reply is not a JSON object")
    return v


def build_graph(number: str) -> dict:
    """Step 1: the incident's graph, from its records, kept in the lake."""
    prompt = GRAPH_PROMPT.read_text().replace("<schema.yaml>", SCHEMA.read_text())
    g = _json(_call("incident-graph", graph_model(), prompt + RECORDS_MARK + records(number)))
    old = lake.get(ingest.key(number, GRAPH))
    old = json.loads(old) if old else {}
    prev = old.get("merged") or old.get("previous_merge")
    if prev:   # made again after a merge: back in the queue; the next merge takes the old one out of its runbook first
        g["previous_merge"] = prev
    lake.put(ingest.key(number, GRAPH), json.dumps(g, indent=1) + "\n")
    return g


def write_replay(number: str, g: dict) -> str:
    """Step 2: the replay for people, from the records and the graph, kept in the lake."""
    task = (REPLAY_PROMPT.read_text() + RECORDS_MARK + records(number)
            + "\n\n=== THE INCIDENT'S GRAPH ===\n\n" + json.dumps(g, indent=1))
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


def index_statement(number: str, g: dict) -> tuple[bool, str | None]:
    """Step 3: the statement and its vector, kept in similarity.json and indexed in FalkorDB. The vector is made again
    only when the text or the embedding model changes. Indexing is never fatal: an incident not indexed now is
    indexed on the next pull or by Rebuild index."""
    fields = statement(g)
    text = statement_text(fields)
    stamp = hashlib.sha256(json.dumps([text, embed.model_name()]).encode()).hexdigest()[:12]
    fp = ingest.fingerprint(number)
    if (fp.get("statement") or {}).get("stamp") != stamp:
        values = embed.embed([text])[0]
        fp = {"statement": {"text": text, "fields": fields, "from": "the graph", "stamp": stamp,
                            "made_at": datetime.now(timezone.utc).isoformat(timespec="seconds")},
              "vector": {"model": embed.model_name(), "dimension": len(values),
                         "values": [round(float(x), 6) for x in values], "from": "the statement"}}
        ingest._save_fingerprint(number, fp)
    ok, why = ingest.index(json.loads(lake.get(ingest.key(number)) or "{}"), fp)
    ingest._mark_indexed(number, ok, why)
    return ok, why


def run(number: str) -> tuple[bool, str | None]:
    """The three steps for one incident: the graph, the replay from it, then its statement and vector. Returns whether
    it is in the search index, and why not."""
    g = build_graph(number)
    write_replay(number, g)
    return index_statement(number, g)
