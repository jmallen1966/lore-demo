"""The faux ServiceNow (DESIGN.md, "Ingest", "The faux ServiceNow").

For the demo, ServiceNow is a folder in the lake, `sources/servicenow/incidents/<number>.json`, behind a
small API that answers what the real one would: the tickets opened between two dates, and one ticket.
Swapping in the real ServiceNow later replaces only this module's two read functions.
"""
from __future__ import annotations

import json
import re
import uuid
from datetime import date, datetime, timedelta

from .. import config
from ..storage import lake

PREFIX = "sources/servicenow/incidents/"
EPISODE_NAMESPACE = uuid.UUID("6f1c2a3e-1d2b-4c5d-9e8f-7a6b5c4d3e2f")   # fixed, so episode ids are stable


# ------------------------------------------------------------------ the faux API

def list_incidents(opened_from: date | str, opened_to: date | str) -> list[dict]:
    """The tickets opened on or between two dates (inclusive), oldest first."""
    lo, hi = str(opened_from)[:10], str(opened_to)[:10]
    out = []
    for key in lake.keys(PREFIX):
        rec = json.loads(lake.get(key) or "null")
        if rec and lo <= rec["opened_at"][:10] <= hi:
            out.append(rec)
    return sorted(out, key=lambda r: r["opened_at"])


def get_incident(number: str) -> dict | None:
    body = lake.get(f"{PREFIX}{number}.json")
    return json.loads(body) if body else None


# ------------------------------------------------------------------ making the faux environment

def episode_id(incident_id: str) -> str:
    """The ITSI episode id for a demo incident: a GUID, as ITSI's are, stable for the incident."""
    return str(uuid.uuid5(EPISODE_NAMESPACE, incident_id))


FACTS = config.ROOT / "data" / "faux"
PRIORITY_OF = {"SEV1": "1 - Critical", "SEV2": "2 - High", "SEV3": "3 - Moderate", "SEV4": "4 - Low"}
ITSI_DEFAULT_PRIORITY = "3 - Moderate"   # what the integration opens with, before the team sets severity


def _when(base: datetime, hms: str) -> str:
    """A clock time from the facts, on the incident's day; past midnight if it is well before the opening."""
    h, m, s = (int(x) for x in (hms.split(":") + ["0"])[:3])
    t = base.replace(hour=h, minute=m, second=s)
    if (base - t) > timedelta(hours=12):
        t += timedelta(days=1)
    return t.isoformat()


def _person(name: str) -> str:
    return re.sub(r"\s*\(.*\)$", "", name or "").strip()


def record(incident_id: str) -> dict:
    """A demo incident's full ServiceNow record: its ticket, what the ITSI integration writes on a ticket it
    opens (the episode in `description` and `correlation_id`), and, when the incident's response facts exist
    (data/faux/<id>.json), its work notes, additional comments and activity history."""
    d = config.RECORDS_DIR / "incidents" / incident_id
    ticket = json.loads((d / "ticket.json").read_text())
    ep = json.loads((d / "alert.json").read_text())
    description = "\n".join([
        f"ITSI episode: {ep['title']}",
        f"Service: {ep['service']}",
        f"Source: {ep['source']}",
        f"First event: {ep['at']}",
        f"Details: {ep['details']}",
    ])
    out = {}
    for k, v in ticket.items():
        out[k] = v
        if k == "short_description":
            out["description"] = description
    out["correlation_id"] = episode_id(incident_id)
    out["correlation_display"] = "Splunk ITSI"
    f = FACTS / f"{incident_id}.json"
    if f.exists():   # what the PagerDuty integration writes on the ticket it is linked to
        pd = json.loads(f.read_text())["pagerduty"]
        out["pagerduty_incident"] = {"id": pd["id"], "number": pd["number"]}
    if f.exists():
        sev = json.loads(f.read_text())["declared"]["severity"]
        if sev in PRIORITY_OF:   # the team's declared severity sets the priority
            out["priority"] = PRIORITY_OF[sev]
        chat = [json.loads(x) for x in (d / "chat.jsonl").read_text().splitlines() if x.strip()]
        out.update(_journal(json.loads(f.read_text()), out, ep, chat))
    from . import estate   # estate builds on the archetype only; imported here to keep the faux sources apart
    ci = estate.cmdb_ci(out.get("cmdb_ci") or "")
    if ci:   # a reference, as the Table API returns it with display values
        out["cmdb_ci"] = ci
    # ServiceNow stamps every record with when it last changed.
    times = [out.get(k) for k in ("opened_at", "resolved_at", "closed_at")] + \
            [x["at"] for k in ("work_notes", "comments", "activity") for x in out.get(k, [])]
    out["sys_updated_on"] = max(t for t in times if t)
    return out


def _journal(fx: dict, t: dict, ep: dict, chat: list[dict]) -> dict:
    """Work notes, comments and activity history, built by code from the response facts and the ticket.
    The ITSI integration opens the ticket seconds after the episode, and PagerDuty triggers right after,
    always before the first acknowledgement: `opened_at` is set here to match."""
    episode = datetime.fromisoformat(ep["at"])
    at = lambda hms: _when(episode, hms)   # noqa: E731
    plus = lambda iso, sec: (datetime.fromisoformat(iso) + timedelta(seconds=sec)).isoformat()   # noqa: E731
    pd = fx["pagerduty"]
    group = t["assignment_group"]
    # A ServiceNow or PagerDuty entry is always by a user. Where the records name only a team, it is the
    # on-call who first responded in the chat (the first person to speak after the alert).
    people = {_person(m["author"]) for m in chat if m.get("role") and m.get("role") != "bot"}
    first = next((_person(m["author"]) for m in chat
                  if m.get("role") and m.get("role") != "bot" and m["at"] >= ep["at"]), _person(t["assigned_to"]))
    who = lambda name: _person(name) if _person(name) in people else first   # noqa: E731
    ack, decl = fx["acknowledged"], fx["declared"]
    ack_at, ack_by = at(ack["at"]), who(ack["by"])
    decl = dict(decl, by=who(decl["by"]))
    fx = dict(fx, engineer_notes=[dict(n, by=who(n["by"])) for n in fx["engineer_notes"]],
              status_updates=[dict(n, by=who(n["by"])) for n in fx["status_updates"]],
              responders_added=[dict(r, by=who(r["by"]) if r["by"] else "") for r in fx["responders_added"]])
    ack_dt = datetime.fromisoformat(ack_at)
    triggered = episode + timedelta(seconds=25)
    if triggered >= ack_dt:
        triggered = max(episode + timedelta(seconds=2), ack_dt - timedelta(seconds=10))
    opened = max(episode + timedelta(seconds=1), triggered - timedelta(seconds=15))
    t["opened_at"] = opened.isoformat()

    notes = [
        {"at": plus(t["opened_at"], 1), "by": "Splunk ITSI integration",
         "text": f"Incident created from ITSI episode \"{ep['title']}\" (episode {t['correlation_id']}). "
                 f"Service: {ep['service']}."},
        {"at": triggered.isoformat(), "by": "PagerDuty integration",
         "text": f"PagerDuty incident #{pd['number']} ({pd['id']}) triggered on {group}. Notifying the {group} on-call."},
        {"at": ack_at, "by": "PagerDuty integration", "text": f"Acknowledged in PagerDuty by {ack_by}."},
    ]
    if decl["severity"] != "none":
        notes.append({"at": at(decl["at"]), "by": _person(decl["by"]),
                      "text": f"Declared {decl['severity']}. Priority set to {PRIORITY_OF[decl['severity']]}."})
    for r in fx["responders_added"]:
        if not r["at"]:   # joined the channel without a page: not a PagerDuty event
            continue
        notes.append({"at": at(r["at"]), "by": "PagerDuty integration",
                      "text": f"Responder request: {r['team']} on-call added"
                              f"{' by ' + _person(r['by']) if r['by'] else ''}."})
        if r["joined"] and r["joined_at"]:
            notes.append({"at": at(r["joined_at"]), "by": "PagerDuty integration",
                          "text": f"{_person(r['joined'])} ({r['team']}) accepted the responder request."})
    notes += [{"at": at(n["at"]), "by": _person(n["by"]), "text": n["text"]} for n in fx["engineer_notes"]]
    notes.append({"at": t["resolved_at"], "by": "PagerDuty integration",
                  "text": f"PagerDuty incident #{pd['number']} resolved by {_person(t['resolved_by'])}."})
    notes.sort(key=lambda n: n["at"])

    comments = ([{"at": at(u["at"]), "by": _person(u["by"]), "text": u["text"]} for u in fx["status_updates"]]
                if t["priority"][:1] in "12" else [])

    final_priority = t["priority"]
    first_priority = ITSI_DEFAULT_PRIORITY if decl["severity"] != "none" and final_priority != ITSI_DEFAULT_PRIORITY \
        else final_priority
    act = [{"at": t["opened_at"], "by": "Splunk ITSI integration", "field": "created", "from": "",
            "to": f"state New; priority {first_priority}; assignment group {group}; CI {t['cmdb_ci']}"},
           {"at": ack_at, "by": "PagerDuty integration", "field": "assigned_to", "from": "", "to": ack_by},
           {"at": ack_at, "by": "PagerDuty integration", "field": "state", "from": "New", "to": "In Progress"}]
    if first_priority != final_priority:
        act.append({"at": at(decl["at"]), "by": _person(decl["by"]), "field": "priority",
                    "from": first_priority, "to": final_priority})
    if t.get("assigned_to") and t["assigned_to"] != ack_by:
        act.append({"at": plus(t["resolved_at"], -60), "by": t["assigned_to"], "field": "assigned_to",
                    "from": ack_by, "to": t["assigned_to"]})
    if t.get("caused_by"):
        act.append({"at": plus(t["resolved_at"], -30), "by": _person(t["resolved_by"]), "field": "caused_by",
                    "from": "", "to": t["caused_by"]})
    if t.get("problem_id"):
        act.append({"at": plus(t["resolved_at"], 30), "by": _person(t["resolved_by"]), "field": "problem_id",
                    "from": "", "to": t["problem_id"]})
    act += [{"at": t["resolved_at"], "by": _person(t["resolved_by"]), "field": "state", "from": "In Progress",
             "to": "Resolved"},
            {"at": t["resolved_at"], "by": _person(t["resolved_by"]), "field": "close_code", "from": "",
             "to": t["close_code"]},
            {"at": t["closed_at"], "by": "system", "field": "state", "from": "Resolved", "to": "Closed"}]
    act.sort(key=lambda a: a["at"])
    return {"work_notes": notes, "comments": comments, "activity": act}


def seed() -> dict:
    """Write every demo incident's ServiceNow record into the faux ServiceNow in the lake."""
    root = config.RECORDS_DIR / "incidents"
    written = []
    for d in sorted(p for p in root.iterdir() if (p / "ticket.json").exists()):
        rec = record(d.name)
        where = lake.put(f"{PREFIX}{rec['number']}.json", json.dumps(rec, indent=1) + "\n", data_date=rec["opened_at"])
        written.append(rec["number"])
    return {"tickets": len(written), "first": written[:1], "at": where.rsplit("/", 1)[0] if written else None,
            "made_at": datetime.now().isoformat(timespec="seconds")}
