"""Ingest: pull and link. Find the source's tickets opened since a date (new, updated or unchanged against the
incidents zone); each chosen one is copied as it is into its incident's folder (storage/incidents.py) and its links
followed: the ITSI episode, the PagerDuty incident and the Slack channel. The tickets pulled are the batch, which the
panel shows. The replay of each pulled incident is the engine's (engine/incident_graph.py)."""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

from ..observability import telemetry
from ..storage import graph, incidents, lake
from . import itsi, pagerduty, servicenow, slack

log = logging.getLogger("lore.collection")
PULL = "pull.json"         # in inputs/: each link followed from the ticket, by what, found or not, and when
BATCH = "ingest/batch.json"   # the tickets of the last pull: what the panel shows
SOURCES = {"servicenow": {"label": "ServiceNow", "list": servicenow.list_incidents}}


def source_range(source: str = "servicenow") -> dict:
    """The earliest and latest opened dates the source holds, to start the date picker."""
    recs = SOURCES[source]["list"]("0000-01-01", "9999-12-31")
    dates = [r["opened_at"][:10] for r in recs]
    return {"from": min(dates) if dates else "", "to": max(dates) if dates else "", "tickets": len(recs)}


def _trigger(number: str) -> str | None:
    """The short description of the incident's Trigger, from its graph; None until the graph is made."""
    body = lake.get(incidents.key(number, "graph.json"))
    if body is None:
        return None
    try:
        nodes = json.loads(body).get("nodes") or []
    except ValueError:
        return None
    t = next((n for n in nodes if n.get("type") == "Trigger"), None)
    return (t or {}).get("short_description")


def _pull_record(number: str) -> dict:
    body = lake.get(incidents.key(number, PULL))
    return json.loads(body) if body else {"links": []}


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
            lake.put(incidents.key(number, f"{name}.json"), json.dumps(rec, indent=1) + "\n", data_date=dates[name](rec))
            entry.update(found=True, key=incidents.key(number, f"{name}.json"))
        links.append(entry)
        return rec

    fetch("itsi", "ITSI", ticket.get("correlation_id"), "correlation_id", itsi.get_episode)
    page = fetch("pagerduty", "PagerDuty", (ticket.get("pagerduty_incident") or {}).get("id"), "pagerduty_incident",
                 lambda i: pagerduty.with_users(pagerduty.get_incident(i)))
    channel_id = ((page or {}).get("conference_bridge") or {}).get("slack_channel", {}).get("id")
    fetch("slack", "Slack", channel_id, "the PagerDuty incident's Slack channel", slack.get_channel)
    pulled = {"incident": number, "made_at": now, "ticket": incidents.key(number), "links": links}
    lake.put(incidents.key(number, PULL), json.dumps(pulled, indent=1) + "\n")
    return pulled


# ------------------------------------------------------------------ the pull

def _compare(source: str, opened_from: str) -> list[tuple[dict, str]]:
    """The source's tickets opened since the date, each with its status against the incidents zone: new; updated
    (later sys_updated_on in the source than the copy, or the copy not replayed yet); unchanged."""
    if source not in SOURCES:
        raise ValueError(f"unknown source {source}")
    if not opened_from:
        raise ValueError("choose a from date")
    out = []
    for rec in SOURCES[source]["list"](opened_from, "9999-12-31"):
        have = lake.get(incidents.key(rec["number"]))
        if have is None:
            status = "new"
        else:
            copy = json.loads(have)
            later = (rec.get("sys_updated_on") or "") > (copy.get("sys_updated_on") or "")
            stale = lake.get(incidents.key(rec["number"], "replay.md")) is None   # not replayed yet
            status = "updated" if later or stale else "unchanged"
        out.append((rec, status))
    return out


def find(source: str, opened_from: str) -> list[dict]:
    """What a pull from that date would bring: each ticket with its status. Nothing is copied."""
    return [{"number": r["number"], "opened_at": r["opened_at"], "short_description": r.get("short_description"),
             "status": st} for r, st in _compare(source, opened_from)]


def pull(source: str, opened_from: str, numbers: list[str] | None = None, progress=None) -> dict:
    """Copy the selected new or updated tickets (all of them if no selection is given), as they are, each with its
    linked records. One span; counts of what was found and what failed."""
    with telemetry.span("lore.collection.pull", **{"lore.source": source, "lore.opened_from": opened_from}) as s:
        result = _pull(source, opened_from, numbers, progress)
        for k in ("new", "updated", "unchanged", "failed", "unlinked"):
            s.set_attribute(f"lore.{k}", len(result[k]))
    for k in ("new", "updated", "unchanged"):
        telemetry.count("lore.collection.records", len(result[k]), description="tickets seen by a pull",
                        **{"lore.source": source, "lore.status": k})
    for k in ("failed", "unlinked"):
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
    new, updated, unlinked = [], [], []
    for n, (rec, status) in enumerate(todo, start=1):
        out = dict(rec)                                    # the ticket exactly as pulled
        lake.put(incidents.key(rec["number"]), json.dumps(out) + "\n", data_date=rec["opened_at"])
        if progress:
            progress(n, len(todo), "pulling")
        man = link(rec)
        missing = [x["record"] for x in man["links"] if not x["found"]]
        if missing:
            unlinked.append(f"{rec['number']}: {', '.join(missing)}")
        (new if status == "new" else updated).append(rec["number"])
    result = {"source": source, "from": opened_from, "new": new, "updated": updated, "unchanged": unchanged,
              "not_selected": skipped, "failed": failed, "unlinked": unlinked, "pulled_at": now}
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
        body = lake.get(incidents.key(number))
        if body is None:
            continue
        rec = json.loads(body)
        man = _pull_record(number)
        rows.append({"number": number, **{k: rec.get(k) for k in ("opened_at", "short_description", "cmdb_ci",
                                                                  "priority", "state")},
                     "cmdb_ci": (rec.get("cmdb_ci") or {}).get("display_value") if isinstance(rec.get("cmdb_ci"), dict)
                     else rec.get("cmdb_ci"),
                     "trigger": _trigger(number), "key": incidents.key(number), "folder": incidents.folder(number),
                     "summarized": incidents.replayed(number),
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

def remove(numbers: list[str]) -> dict:
    """Delete the chosen incidents whole (every record in their folder) and drop them from the batch. The source is
    never touched, so a removed incident can be pulled again."""
    removed, unindexed = [], []
    for n in numbers:
        if "/" in n or ".." in n or not n:
            raise ValueError(f"bad incident number {n!r}")
        ks = lake.keys(incidents.folder(n))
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
