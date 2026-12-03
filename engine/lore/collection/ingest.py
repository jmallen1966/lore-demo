"""Ingest (DESIGN.md, "Ingest: replaying flows into the lake").

1. Pull and link, one step: find the source's tickets opened since a date (new, updated or unchanged against the
   incidents zone); each ticked one is copied as it is into its incident's folder and its links followed: the ITSI
   episode, the PagerDuty incident and the Slack channel. Then each gets its graph, its replay, and its statement
   and vector, indexed for the similarity search (engine/incident_graph.py). The tickets pulled are the batch, which the panel shows.
2. Incident types (not built yet).
"""
from __future__ import annotations

import hashlib
import json
import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from .. import config
from ..engine import gateway
from ..observability import telemetry
from ..storage import embed, graph, lake
from . import itsi, pagerduty, servicenow, slack

log = logging.getLogger("lore.collection")
INCIDENTS = "incidents/"   # one folder per incident: inputs/ (as pulled) and replay/ (what Lore made from them)
PULL = "pull.json"         # in inputs/: each link followed from the ticket, by what, found or not, and when
MADE = ("replay.json", "similarity.json", "graph.json", "replay.md")   # what Lore makes, kept in replay/; everything else is an input
MADE_KINDS = ("suggestion-", "match-", "review-")   # the merge's records, one per time made (runbook_merge.py), also in replay/
BATCH = "ingest/batch.json"   # the tickets of the last pull: what the panel shows
SOURCES = {"servicenow": {"label": "ServiceNow", "list": servicenow.list_incidents}}


def source_range(source: str = "servicenow") -> dict:
    """The earliest and latest opened dates the source holds, to start the date picker."""
    recs = SOURCES[source]["list"]("0000-01-01", "9999-12-31")
    dates = [r["opened_at"][:10] for r in recs]
    return {"from": min(dates) if dates else "", "to": max(dates) if dates else "", "tickets": len(recs)}


# ------------------------------------------------------------------ the fingerprint: the similarity statement

def _hash(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()[:12]


SIM = "similarity.json"   # Lore's fingerprint of an incident, in its replay/ folder; the inputs stay as pulled


def fingerprint(number: str) -> dict:
    """What the similarity search finds the incident by, kept in `incidents/<number>/replay/similarity.json`: the statement
    the model wrote from its replay (`statement`: the fields and the one line made from them), and that line's
    vector (`vector`). Empty until the incident is replayed."""
    body = lake.get(key(number, SIM))
    return json.loads(body) if body else {}


def _save_fingerprint(number: str, fp: dict) -> None:
    lake.put(key(number, SIM), json.dumps(fp) + "\n")


def _has_fingerprint(rec: dict) -> bool:
    return bool(rec.get("vector", {}).get("values"))


def folder(number: str) -> str:
    return f"{INCIDENTS}{number}/"


def key(number: str, name: str = "ticket.json") -> str:
    """Where one of the incident's files is kept: what Lore made from it in replay/, everything else (the ticket,
    each linked record, pull.json) in inputs/, so a new source is one more file in inputs/."""
    made = name in MADE or name.startswith(MADE_KINDS)
    return f"{folder(number)}{'replay' if made else 'inputs'}/{name}"


def _summarized(number: str) -> bool:
    """Whether the incident's replay for people has been written."""
    return lake.get(key(number, "replay.md")) is not None


def _trigger(number: str) -> str | None:
    """The short description of the incident's Trigger, from its graph; None until the graph is made."""
    body = lake.get(key(number, "graph.json"))
    if body is None:
        return None
    try:
        nodes = json.loads(body).get("nodes") or []
    except ValueError:
        return None
    t = next((n for n in nodes if n.get("type") == "Trigger"), None)
    return (t or {}).get("short_description")


def _merged_into(number: str) -> str:
    """The runbook the incident was merged into, from its graph's `merged` block; empty while it is queued."""
    body = lake.get(key(number, "graph.json"))
    try:
        return ((json.loads(body) if body else {}).get("merged") or {}).get("runbook") or ""
    except ValueError:
        return ""


def _pull_record(number: str) -> dict:
    body = lake.get(key(number, PULL))
    return json.loads(body) if body else {"links": []}


# Whether each incident is in the graph index: the app's own bookkeeping, kept in the local database, not the lake.
_INDEXED = """CREATE TABLE IF NOT EXISTS graph_index (number TEXT PRIMARY KEY, indexed INTEGER, error TEXT, at TEXT)"""


def _mark_indexed(number: str, ok: bool, why: str | None) -> None:
    from ..storage.db import get_index
    db = get_index()
    db.execute(_INDEXED)
    db.execute("INSERT OR REPLACE INTO graph_index (number, indexed, error, at) VALUES (?, ?, ?, ?)",
               (number, int(ok), why, datetime.now(timezone.utc).isoformat(timespec="seconds")))


def _indexed(number: str) -> tuple[bool, str | None]:
    from ..storage.db import get_index
    db = get_index()
    db.execute(_INDEXED)
    row = db.one("SELECT indexed, error FROM graph_index WHERE number = ?", (number,))
    return (bool(row["indexed"]), row["error"]) if row else (False, None)


def _forget_indexed(number: str) -> None:
    from ..storage.db import get_index
    db = get_index()
    db.execute(_INDEXED)
    db.execute("DELETE FROM graph_index WHERE number = ?", (number,))


# ------------------------------------------------------------------ following the links

def link(ticket: dict) -> dict:
    """Follow the ticket's ids to its other records and write each into the incident's folder: the ITSI episode by
    correlation_id, the PagerDuty incident by pagerduty_incident, the Slack channel from the PagerDuty incident.
    A link that cannot be followed is recorded, never fatal. Returns the pull record, kept as inputs/pull.json."""
    number = ticket["number"]
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    links = []

    dates = {"itsi": lambda r: r.get("first_event_time"), "pagerduty": lambda r: r.get("created_at"),
             "slack": slack.channel_created}

    def fetch(name: str, source: str, rec_id: str | None, via: str, getter) -> dict | None:
        entry = {"record": name, "source": source, "id": rec_id, "via": via, "fetched_at": now}
        with telemetry.span(f"lore.collection.fetch {name}", **{"lore.source": source, "lore.via": via}) as s:
            rec = getter(rec_id) if rec_id else None
            s.set_attribute("lore.found", rec is not None)
        telemetry.count("lore.collection.links", description="links followed from tickets",
                        **{"lore.source": source, "lore.found": rec is not None})
        if rec is None:
            entry.update(found=False, reason=f"no {via} on the record" if not rec_id else f"{source} has no record {rec_id}")
        else:
            lake.put(key(number, f"{name}.json"), json.dumps(rec, indent=1) + "\n", data_date=dates[name](rec))
            entry.update(found=True, key=key(number, f"{name}.json"))
        links.append(entry)
        return rec

    fetch("itsi", "ITSI", ticket.get("correlation_id"), "correlation_id", itsi.get_episode)
    page = fetch("pagerduty", "PagerDuty", (ticket.get("pagerduty_incident") or {}).get("id"), "pagerduty_incident",
                 pagerduty.get_incident)
    channel_id = ((page or {}).get("conference_bridge") or {}).get("slack_channel", {}).get("id")
    fetch("slack", "Slack", channel_id, "the PagerDuty incident's Slack channel", slack.get_channel)
    pulled = {"incident": number, "made_at": now, "ticket": key(number), "links": links}
    lake.put(key(number, PULL), json.dumps(pulled, indent=1) + "\n")
    return pulled


# ------------------------------------------------------------------ 1. pull and fingerprint

def _compare(source: str, opened_from: str) -> list[tuple[dict, str]]:
    """The source's tickets opened since the date, each with its status against the incidents zone: new; updated
    (later sys_updated_on in the source than the copy, or the copy has no fingerprint yet); unchanged."""
    if source not in SOURCES:
        raise ValueError(f"unknown source {source}")
    if not opened_from:
        raise ValueError("choose a from date")
    out = []
    for rec in SOURCES[source]["list"](opened_from, "9999-12-31"):
        have = lake.get(key(rec["number"]))
        if have is None:
            status = "new"
        else:
            copy = json.loads(have)
            fp = fingerprint(rec["number"])
            later = (rec.get("sys_updated_on") or "") > (copy.get("sys_updated_on") or "")
            stale = (not _has_fingerprint(fp) or not _indexed(rec["number"])[0]
                     or lake.get(key(rec["number"], "replay.md")) is None)   # not replayed yet
            status = "updated" if later or stale else "unchanged"
        out.append((rec, status))
    return out


def find(source: str, opened_from: str) -> list[dict]:
    """What a pull from that date would bring: each ticket with its status. Nothing is copied."""
    return [{"number": r["number"], "opened_at": r["opened_at"], "short_description": r.get("short_description"),
             "status": st} for r, st in _compare(source, opened_from)]


def pull(source: str, opened_from: str, numbers: list[str] | None = None, progress=None) -> dict:
    """Copy the selected new or updated tickets (all of them if no selection is given), as they are, and fingerprint
    each in the same pass. A fingerprint is kept when its stamp is unchanged; one that fails leaves the ticket
    pulled without a fingerprint, retried on the next pull. One span; counts of what was found and what failed."""
    with telemetry.span("lore.collection.pull", **{"lore.source": source, "lore.opened_from": opened_from}) as s:
        result = _pull(source, opened_from, numbers, progress)
        for k in ("new", "updated", "unchanged", "failed", "unlinked", "unindexed", "unsummarized"):
            s.set_attribute(f"lore.{k}", len(result[k]))
    for k in ("new", "updated", "unchanged"):
        telemetry.count("lore.collection.records", len(result[k]), description="tickets seen by a pull",
                        **{"lore.source": source, "lore.status": k})
    for k in ("failed", "unlinked", "unindexed", "unsummarized"):
        if result[k]:
            telemetry.count("lore.collection.problems", len(result[k]), description="tickets a pull could not finish",
                            **{"lore.source": source, "lore.problem": k})
            log.warning("pull from %s: %d %s", source, len(result[k]), k)
    return result


def _pull(source: str, opened_from: str, numbers: list[str] | None, progress) -> dict:
    chosen = set(numbers) if numbers is not None else None
    todo, unchanged, skipped = [], [], []
    for rec, status in _compare(source, opened_from):
        if status == "unchanged":
            unchanged.append(rec["number"])
        elif chosen is not None and rec["number"] not in chosen:
            skipped.append(rec["number"])
        else:
            todo.append((rec, status))
    failed: list[str] = []
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    new, updated, unlinked, unindexed = [], [], [], []
    for n, (rec, status) in enumerate(todo, start=1):
        out = dict(rec)                                    # the ticket exactly as pulled
        lake.put(key(rec["number"]), json.dumps(out) + "\n", data_date=rec["opened_at"])
        if progress:
            progress(n, len(todo), "pulling")
        man = link(rec)
        missing = [x["record"] for x in man["links"] if not x["found"]]
        if missing:
            unlinked.append(f"{rec['number']}: {', '.join(missing)}")
        (new if status == "new" else updated).append(rec["number"])
    # Last in the pass: each pulled incident's graph, its replay, then its statement and vector, from the records.
    from ..engine import incident_graph
    pulled = new + updated
    unsummarized: list[str] = []
    count = {"n": 0}

    def summ(number: str) -> None:
        try:
            ok, why = incident_graph.run(number)
            if not ok:
                unindexed.append(f"{number}: {why}")
        except Exception as e:   # never fatal: shown, and made again on the next pull
            unsummarized.append(f"{number}: {type(e).__name__}: {e}"[:200])
        count["n"] += 1
        if progress:
            progress(count["n"], len(pulled), "replaying")

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(telemetry.carry(summ), pulled))
    placed: dict = {}
    result = {"source": source, "from": opened_from, "new": new, "updated": updated, "unchanged": unchanged,
              "not_selected": skipped, "failed": failed, "unlinked": unlinked, "unindexed": unindexed,
              "unsummarized": unsummarized, "placed": placed, "pulled_at": now}
    lake.put(BATCH, json.dumps({"pulled_at": now, "from": opened_from, "numbers": new + updated}, indent=1))
    return result


def batch() -> dict:
    """The last pull: when, from which date, and its tickets."""
    body = lake.get(BATCH)
    return json.loads(body) if body else {"pulled_at": None, "from": None, "numbers": []}


def tickets() -> list[dict]:
    """The batch's tickets, each with its Trigger from its graph."""
    rows = []
    for number in batch()["numbers"]:
        body = lake.get(key(number))
        if body is None:
            continue
        rec = json.loads(body)
        man = _pull_record(number)
        rows.append({"number": number, **{k: rec.get(k) for k in ("opened_at", "short_description", "cmdb_ci",
                                                                  "priority", "state")},
                     "trigger": _trigger(number), "key": key(number), "folder": folder(number),
                     "summarized": _summarized(number),
                     "holds": ["ticket"] + [x["record"] for x in man["links"] if x.get("found")],
                     "missing": [x["record"] for x in man["links"] if not x.get("found")]})
    return sorted(rows, key=lambda r: r.get("opened_at") or "")


def forget_batch() -> dict:
    """Forget the last pull's batch once it has been read. The incidents themselves stay as they are."""
    had = lake.get(BATCH) is not None
    if had:
        lake.delete(BATCH)
    return {"forgotten": had}


# ------------------------------------------------------------------ removing chosen incidents

def ingested() -> list[dict]:
    """Every incident in the incidents zone, oldest first."""
    numbers = sorted({k[len(INCIDENTS):].split("/", 1)[0] for k in lake.keys(INCIDENTS) if "/" in k[len(INCIDENTS):]})
    rows = []
    for n in numbers:
        rec = json.loads(lake.get(key(n)) or "{}")
        rows.append({"number": n, "opened_at": rec.get("opened_at"), "short_description": rec.get("short_description")})
    return sorted(rows, key=lambda r: r.get("opened_at") or "")


def remove(numbers: list[str]) -> dict:
    """Delete the chosen incidents whole (every record in their folder) and drop them from the batch. The source is
    never touched, so a removed incident can be pulled again."""
    removed, unindexed = [], []
    for n in numbers:
        if "/" in n or ".." in n or not n:
            raise ValueError(f"bad incident number {n!r}")
        ks = lake.keys(f"{INCIDENTS}{n}/")
        for k in ks:
            lake.delete(k)
        _forget_indexed(n)
        try:
            graph.get().delete(n)
        except Exception as e:   # the lake wins; Rebuild index removes it later
            unindexed.append(f"{n}: {type(e).__name__}")
        if ks:
            removed.append(n)
    b = batch()
    if b["pulled_at"] and set(b["numbers"]) & set(removed):
        b["numbers"] = [n for n in b["numbers"] if n not in removed]
        if b["numbers"]:
            lake.put(BATCH, json.dumps(b, indent=1))
        else:   # nothing left of the last pull: forget it
            lake.delete(BATCH)
    return {"removed": removed, "graph_errors": unindexed}


# ------------------------------------------------------------------ the graph index

def index(rec: dict, fp: dict | None = None) -> tuple[bool, str | None]:
    """Write an incident's node and vector to the graph, from its ticket and its fingerprint. Never fatal: the lake
    is the record, and an incident not indexed now is indexed on the next pull or by Rebuild index."""
    fp = fp if fp is not None else fingerprint(rec["number"])
    if not _has_fingerprint(fp):
        return False, "no fingerprint"
    node = {"number": rec["number"], "folder": folder(rec["number"]), "opened_at": rec.get("opened_at"),
            "short_description": rec.get("short_description"),
            "statement": (fp.get("statement") or {}).get("text", ""), "signature": "",
            "runbook": _merged_into(rec["number"]), "vector": fp["vector"]["values"]}
    try:
        graph.get().upsert(node)
        return True, None
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"[:200]


# ---------------------------------------------------------------- the statement the similarity search uses

STATEMENT_PROMPT = Path(__file__).resolve().parents[1] / "prompts" / "ingest" / "statement.md"


def statement_model() -> str:
    """Haiku by default. LORE_STATEMENT_MODEL overrides it."""
    return config.env("LORE_STATEMENT_MODEL", "claude-haiku-5-5")


STATEMENT_SCHEMA = {"type": "object", "additionalProperties": False,
                    "required": ["symptom", "entities", "signals", "cause", "action"],
                    "properties": {"symptom": {"type": "string"}, "entities": {"type": "array", "items": {"type": "string"}},
                                   "signals": {"type": "array", "items": {"type": "string"}}, "cause": {"type": "string"},
                                   "action": {"type": "string"}}}


def _restate_call(task: str) -> dict:
    from ..engine import gateway
    m = statement_model()
    return gateway.job("statement", {"v": 2, "model": m, "task": task}, lambda: gateway.json_call(
        None, task, STATEMENT_SCHEMA, max_tokens=2000, effort="low", model=m))


def statement_text(f: dict) -> str:
    """The statement's fields as one line, the text the vector is built from and the tables show:
    symptom · entities · signals · cause · action, empty ones left out."""
    parts = [f.get("symptom"), ", ".join(f.get("entities") or []), ", ".join(f.get("signals") or []), f.get("cause"),
             f.get("action")]
    return " · ".join(p.strip() for p in parts if isinstance(p, str) and p.strip())


def restate(number: str) -> dict | None:
    """The incident's similarity statement (prompts/ingest/statement.md): short strings the model writes from its
    replay (symptom, entities, signals, cause, action), joined into one line, and that line's vector, kept in
    similarity.json and in the graph, so the similarity search, the likeness slider and the catalogue all work from
    it. Redone only when the replay, the prompt or the model changes; None while the incident has no replay."""
    from ..engine import source_extract
    rep = source_extract.load(number, source_extract.REPLAY)
    body = lake.get(key(number))
    if not rep or not body:
        return None
    rec, fp = json.loads(body), fingerprint(number)
    replay = json.dumps({k: v for k, v in rep.items() if k not in source_extract.NOT_FOR_MODELS}, indent=1)
    st = _hash({"replay": replay, "prompt": STATEMENT_PROMPT.read_text(), "model": statement_model(),
                "embed_model": embed.model_name()})
    have = fp.get("statement") or {}
    if have.get("stamp") == st and (fp.get("vector") or {}).get("from") == "similarity statement":
        return have
    fields = _restate_call(STATEMENT_PROMPT.read_text() + "\n\nTHE REPLAY:\n" + replay)
    text = statement_text(fields)
    values = embed.embed([text])[0]
    fp = {"statement": {"text": text, "fields": fields, "from": "the replay", "model": statement_model(),
                        "prompt": _hash(STATEMENT_PROMPT.read_text()), "stamp": st,
                        "made_at": datetime.now(timezone.utc).isoformat(timespec="seconds")},
          "vector": {"model": embed.model_name(), "dimension": len(values),
                     "values": [round(float(x), 6) for x in values], "from": "similarity statement"}}
    _save_fingerprint(number, fp)
    ok, why = index(rec, fp)
    _mark_indexed(number, ok, why)
    return fp["statement"]


@telemetry.traced("lore.storage.reindex incidents")
def rebuild_index() -> dict:
    """Rewrite every incident node from the lake."""
    graph.get().clear_incidents()
    done, skipped = [], []
    for row in ingested():
        n = row["number"]
        rec = json.loads(lake.get(key(n)) or "{}")
        ok, why = index(rec)
        _mark_indexed(n, ok, why)
        (done if ok else skipped).append(n if ok else f"{n}: {why}")
    return {"indexed": done, "skipped": skipped}
