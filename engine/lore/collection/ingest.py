"""Ingest (DESIGN.md, "Ingest: replaying flows into the lake").

1. Pull, fingerprint and link, one step: find the source's tickets opened since a date (new, updated or unchanged
   against the incidents zone); each ticked one is copied as it is into its incident's folder, fingerprinted in
   the same pass (a trigger statement from the opening fields only, names masked first, and its vector), and its
   links followed: the ITSI episode, the PagerDuty incident and the Slack channel. The tickets pulled are the
   batch, which the panel shows.
2. Incident types (not built yet).
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import yaml

from .. import config
from ..engine import gateway
from ..observability import telemetry
from ..storage import embed, graph, lake
from . import itsi, pagerduty, servicenow, slack

log = logging.getLogger("lore.collection")
INCIDENTS = "incidents/"   # one folder per incident: ticket.json, itsi.json, pagerduty.json, slack.json, manifest.json
BATCH = "ingest/batch.json"   # the tickets of the last pull: what the panel shows
SOURCES = {"servicenow": {"label": "ServiceNow", "list": servicenow.list_incidents}}


def source_range(source: str = "servicenow") -> dict:
    """The earliest and latest opened dates the source holds, to start the date picker."""
    recs = SOURCES[source]["list"]("0000-01-01", "9999-12-31")
    dates = [r["opened_at"][:10] for r in recs]
    return {"from": min(dates) if dates else "", "to": max(dates) if dates else "", "tickets": len(recs)}


# ------------------------------------------------------------------ the fingerprint

OPENING_FIELDS = ("short_description", "description", "cmdb_ci", "category", "priority")
PROMPT = Path(__file__).resolve().parents[1] / "prompts" / "ingest" / "trigger.md"
SIGNALS = yaml.safe_load((config.SEED_DIR / "team.yaml").read_text())["signals"]
TRIGGER_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "properties": {"problem": {"type": "string"}, "fired": {"type": "string"}, "observed": {"type": "string"},
                   "asset_kind": {"type": "string"},
                   "signals": {"type": "array", "items": {"type": "string", "enum": SIGNALS}},
                   "early_symptoms": {"type": "string"}},
    "required": ["problem", "fired", "observed", "asset_kind", "signals", "early_symptoms"],
}


def trigger_model() -> str:
    return config.env("LORE_TRIGGER_MODEL", "claude-haiku-5-5")


def prompt() -> str:
    return PROMPT.read_text().replace("{signals}", ", ".join(SIGNALS))


def _hash(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()[:12]


def statement(t: dict) -> str:
    """The trigger statement, assembled by code from the model's fields, always in the same order and form."""
    parts = [f"Fired: {t['fired'].rstrip('.')}.", f"Asset: {t['asset_kind'].rstrip('.')}."]
    if t["signals"]:
        parts.append(f"Signals: {', '.join(t['signals'])}.")
    if t["observed"]:
        parts.append(f"Observed: {t['observed'].rstrip('.')}.")
    if t["early_symptoms"]:
        parts.append(f"Early symptoms: {t['early_symptoms'].rstrip('.')}.")
    return " ".join(parts)


SIGNATURE_VERSION = 1   # how the signature is made; part of the stamp, so a change redoes every fingerprint


def started(rec: dict) -> dict:
    """How the incident started, for people: the kind of problem as a headline and what fired, as the model wrote
    them at ingest (the statement keeps everything)."""
    f = (rec.get("trigger") or {}).get("fields") or {}
    return {"problem": f.get("problem") or None, "fired": f.get("fired") or None}


def signature(t: dict) -> str:
    """What the vector is built from: the kind of problem, the asset kind and the signals, in a fixed form, with any
    numbers removed. Readings, observations and symptoms stay out: they are specific to each incident."""
    def clean(x: str) -> str:
        x = re.sub(r"[-+]?\d[\d.,]*\s*(%|ms|s|/s|/min)?", "", x or "")
        return re.sub(r"\s+", " ", x).strip(" .,;:-").lower()
    parts = [clean(t.get("problem", "")), clean(t.get("asset_kind", "")), ", ".join(t.get("signals") or [])]
    return " · ".join(p for p in parts if p)


def masked(opening: dict) -> dict:
    """The opening fields with the names the ticket itself gives (its CI, and the service and monitor the episode
    names) replaced by placeholders, so the statement describes kinds, never names."""
    names = {}
    if opening.get("cmdb_ci"):
        names[opening["cmdb_ci"]] = "[the CI]"
    for line in (opening.get("description") or "").splitlines():
        for label, ph in (("Service:", "[the service]"), ("Source:", "[the monitor]")):
            if line.startswith(label) and line[len(label):].strip():
                names.setdefault(line[len(label):].strip(), ph)
    out = {}
    for k, v in opening.items():
        if isinstance(v, str):
            for name in sorted(names, key=len, reverse=True):
                v = re.sub(rf"(?<![\w-]){re.escape(name)}(?![\w-])", names[name], v)
        out[k] = v
    return out


def _trigger(opening: dict) -> dict:
    """The model's fields for one ticket; replies are cached on their input, so re-running costs nothing."""
    task = prompt() + "\n\nTHE TICKET'S OPENING FIELDS:\n" + json.dumps(masked(opening), indent=1)
    return gateway.job("ingest", {"v": 1, "model": trigger_model(), "task": task}, lambda: gateway.json_call(
        "You describe how incidents started, for similarity search.", task, TRIGGER_SCHEMA, max_tokens=32000,
        effort="medium", model=trigger_model(), stream=True))


def stamp(opening: dict) -> str:
    """What a fingerprint depends on: the opening fields, the prompt and both models."""
    return _hash({"opening": opening, "prompt": prompt(), "trigger_model": trigger_model(),
                  "embed_model": embed.model_name(), "signature": SIGNATURE_VERSION})


def _has_fingerprint(rec: dict) -> bool:
    return bool(rec.get("vector", {}).get("values"))


def key(number: str, name: str = "ticket.json") -> str:
    return f"{INCIDENTS}{number}/{name}"


# ------------------------------------------------------------------ following the links

def link(ticket: dict) -> dict:
    """Follow the ticket's ids to its other records and write each into the incident's folder: the ITSI episode by
    correlation_id, the PagerDuty incident by pagerduty_incident, the Slack channel from the PagerDuty incident.
    A link that cannot be followed is recorded, never fatal. Returns the manifest."""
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
    manifest = {"incident": number, "made_at": now, "ticket": key(number), "links": links}
    lake.put(key(number, "manifest.json"), json.dumps(manifest, indent=1) + "\n")
    return manifest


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
            later = (rec.get("sys_updated_on") or "") > (copy.get("sys_updated_on") or "")
            man = json.loads(lake.get(key(rec["number"], "manifest.json")) or "{}")
            recipe = stamp({f: rec.get(f) for f in OPENING_FIELDS})   # a fingerprint made another way is stale
            stale = (not _has_fingerprint(copy) or not man.get("indexed", False)
                     or (copy.get("trigger") or {}).get("stamp") != recipe
                     or lake.get(key(rec["number"], "replay.json")) is None)   # not replayed yet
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

    def fields(item):
        rec, status = item
        opening = {f: rec.get(f) for f in OPENING_FIELDS}
        st = stamp(opening)
        before = lake.get(key(rec["number"]))
        prev = json.loads(before) if before else {}
        if prev.get("trigger", {}).get("stamp") == st and _has_fingerprint(prev):
            return rec, status, st, prev["trigger"]["fields"], prev["vector"]["values"]
        try:
            return rec, status, st, _trigger(opening), None
        except Exception as e:  # reported; the ticket is still pulled
            failed.append(f"{rec['number']}: {type(e).__name__}: {e}")
            return rec, status, st, None, None

    done = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        for n, r in enumerate(pool.map(telemetry.carry(fields), todo), start=1):
            done.append(r)
            if progress:
                progress(n, len(todo), "pulling")
    to_embed = [r for r in done if r[3] is not None and r[4] is None]
    vectors = dict(zip((r[0]["number"] for r in to_embed), embed.embed([signature(r[3]) for r in to_embed]))) \
        if to_embed else {}
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    new, updated, unlinked, unindexed = [], [], [], []
    for rec, status, st, t, kept in done:
        out = dict(rec)
        values = kept or vectors.get(rec["number"])
        if t is not None and values is not None:
            out["trigger"] = {"statement": statement(t), "signature": signature(t), "fields": t, "read": list(OPENING_FIELDS),
                              "model": trigger_model(), "prompt": _hash(prompt()), "stamp": st, "made_at": now}
            out["vector"] = {"model": embed.model_name(), "dimension": len(values),
                             "values": [round(x, 6) for x in values]}
        lake.put(key(rec["number"]), json.dumps(out) + "\n", data_date=rec["opened_at"])
        man = link(rec)
        ok, why = index(out)
        man.update(indexed=ok, index_error=why)
        lake.put(key(rec["number"], "manifest.json"), json.dumps(man, indent=1) + "\n")
        if not ok:
            unindexed.append(f"{rec['number']}: {why}")
        missing = [x["record"] for x in man["links"] if not x["found"]]
        if missing:
            unlinked.append(f"{rec['number']}: {', '.join(missing)}")
        (new if status == "new" else updated).append(rec["number"])
    # Last in the pass: replay each pulled incident from the records just gathered (redone only if they changed).
    from ..engine import source_extract
    pulled = new + updated
    unsummarized: list[str] = []
    count = {"n": 0}

    def summ(number: str) -> None:
        try:
            source_extract.run(number)
        except Exception as e:   # never fatal: shown, and replayed on the next pull
            unsummarized.append(f"{number}: {type(e).__name__}: {e}"[:200])
        count["n"] += 1
        if progress:
            progress(count["n"], len(pulled), "replaying")

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(telemetry.carry(summ), pulled))
    # Then each pulled incident joins every incident type it is close enough to (never fatal: shown).
    placed: dict = {}
    try:
        from ..engine import catalogue
        placed = catalogue.place(pulled)["added"] if pulled else {}
    except Exception as e:
        unsummarized.append(f"placing in types: {type(e).__name__}: {e}"[:200])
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
    """The batch's tickets with their trigger statements."""
    rows = []
    for number in batch()["numbers"]:
        body = lake.get(key(number))
        if body is None:
            continue
        rec = json.loads(body)
        man = json.loads(lake.get(key(number, "manifest.json")) or '{"links": []}')
        rows.append({"number": number, **{k: rec.get(k) for k in ("opened_at", "short_description", "cmdb_ci",
                                                                  "priority", "state")},
                     "statement": rec.get("trigger", {}).get("statement"), "key": key(number),
                     **started(rec),
                     "folder": f"{INCIDENTS}{number}/",
                     "indexed": bool(man.get("indexed")), "index_error": man.get("index_error"),
                     "summarized": lake.get(key(number, "summary.md")) is not None,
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

def index(rec: dict) -> tuple[bool, str | None]:
    """Write an incident's node and vector to the graph. Never fatal: the lake is the record, and an incident
    not indexed now is indexed on the next pull or by Rebuild index."""
    if not _has_fingerprint(rec):
        return False, "no fingerprint"
    node = {"number": rec["number"], "folder": f"{INCIDENTS}{rec['number']}/", "opened_at": rec.get("opened_at"),
            "short_description": rec.get("short_description"), "statement": rec["trigger"]["statement"],
            "signature": rec["trigger"].get("signature", ""),
            "vector": rec["vector"]["values"]}
    try:
        graph.get().upsert(node)
        return True, None
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"[:200]


@telemetry.traced("lore.storage.reindex incidents")
def rebuild_index() -> dict:
    """Rewrite every incident node from the lake."""
    graph.get().clear_incidents()
    done, skipped = [], []
    for row in ingested():
        n = row["number"]
        rec = json.loads(lake.get(key(n)) or "{}")
        ok, why = index(rec)
        man = json.loads(lake.get(key(n, "manifest.json")) or "{}")
        if man:
            man.update(indexed=ok, index_error=why)
            lake.put(key(n, "manifest.json"), json.dumps(man, indent=1) + "\n")
        (done if ok else skipped).append(n if ok else f"{n}: {why}")
    return {"indexed": done, "skipped": skipped}
