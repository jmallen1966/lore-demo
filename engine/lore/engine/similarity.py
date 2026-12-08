"""The similarity statement: what the similarity search finds an incident by. The model writes short strings from the
incident's replay (prompts/ingest/statement.md: symptom, entities, signals, cause, action); code joins them into one
line and embeds it. The statement and its vector are the incident's fingerprint, kept in
`incidents/<number>/replay/similarity.json` and written to the incident's node in the graph index. Redone only when
the replay, the prompt, the model or the embedding model changes."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

from .. import config
from ..observability import telemetry
from ..storage import embed, graph, incidents, lake
from . import gateway, source_extract

SIM = "similarity.json"
STATEMENT_PROMPT = config.PROMPTS_DIR / "ingest" / "statement.md"
STATEMENT_SCHEMA = {"type": "object", "additionalProperties": False,
                    "required": ["symptom", "entities", "signals", "cause", "action"],
                    "properties": {"symptom": {"type": "string"}, "entities": {"type": "array", "items": {"type": "string"}},
                                   "signals": {"type": "array", "items": {"type": "string"}}, "cause": {"type": "string"},
                                   "action": {"type": "string"}}}


def _hash(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()[:12]


def fingerprint(number: str) -> dict:
    """The incident's statement (`statement`: the fields and the one line made from them) and that line's vector
    (`vector`). Empty until the incident is replayed and restated."""
    body = lake.get(incidents.key(number, SIM))
    return json.loads(body) if body else {}


def statement_text(f: dict) -> str:
    """The statement's fields as one line, the text the vector is built from and the tables show:
    symptom · entities · signals · cause · action, empty ones left out."""
    parts = [f.get("symptom"), ", ".join(f.get("entities") or []), ", ".join(f.get("signals") or []), f.get("cause"),
             f.get("action")]
    return " · ".join(p.strip() for p in parts if isinstance(p, str) and p.strip())


def _merged_into(number: str) -> str:
    """The runbook the incident was merged into, from its graph's `merged` block; empty while it is queued."""
    body = lake.get(incidents.key(number, "graph.json"))
    try:
        return ((json.loads(body) if body else {}).get("merged") or {}).get("runbook") or ""
    except ValueError:
        return ""


def index(rec: dict, fp: dict | None = None) -> tuple[bool, str | None]:
    """Write an incident's node and vector to the graph index, from its ticket and its fingerprint. Never fatal: the
    lake is the record, and an incident not indexed now is indexed on the next pull or by rebuild_index."""
    fp = fp if fp is not None else fingerprint(rec["number"])
    if not (fp.get("vector") or {}).get("values"):
        return False, "no fingerprint"
    node = {"number": rec["number"], "folder": incidents.folder(rec["number"]), "opened_at": rec.get("opened_at"),
            "short_description": rec.get("short_description"),
            "statement": (fp.get("statement") or {}).get("text", ""), "signature": "",
            "runbook": _merged_into(rec["number"]), "vector": fp["vector"]["values"]}
    try:
        graph.get().upsert(node)
        return True, None
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"[:200]


def restate(number: str) -> dict | None:
    """The incident's statement, written again only when its stamp changed; None while the incident has no replay."""
    rep = source_extract.load(number, source_extract.REPLAY)
    rec = incidents.ticket(number)
    if not rep or not rec:
        return None
    fp = fingerprint(number)
    replay = json.dumps({k: v for k, v in rep.items() if k not in source_extract.NOT_FOR_MODELS}, indent=1)
    model = config.model("statement")
    st = _hash({"replay": replay, "prompt": STATEMENT_PROMPT.read_text(), "model": model, "embed_model": embed.model_name()})
    have = fp.get("statement") or {}
    if have.get("stamp") == st and (fp.get("vector") or {}).get("from") == "similarity statement":
        return have
    fields = gateway.ask("statement", STATEMENT_PROMPT.read_text() + "\n\nTHE REPLAY:\n" + replay, schema=STATEMENT_SCHEMA)
    text = statement_text(fields)
    values = embed.embed([text])[0]
    fp = {"statement": {"text": text, "fields": fields, "from": "the replay", "model": model,
                        "prompt": _hash(STATEMENT_PROMPT.read_text()), "stamp": st,
                        "made_at": datetime.now(timezone.utc).isoformat(timespec="seconds")},
          "vector": {"model": embed.model_name(), "dimension": len(values),
                     "values": [round(float(x), 6) for x in values], "from": "similarity statement"}}
    lake.put(incidents.key(number, SIM), json.dumps(fp) + "\n")
    index(rec, fp)
    return fp["statement"]


@telemetry.traced("lore.storage.reindex incidents")
def rebuild_index() -> dict:
    """Rewrite every incident node in the graph index from the lake."""
    graph.get().clear_incidents()
    done, skipped = [], []
    for row in incidents.ingested():
        n = row["number"]
        ok, why = index(incidents.ticket(n) or {})
        (done if ok else skipped).append(n if ok else f"{n}: {why}")
    return {"indexed": done, "skipped": skipped}
