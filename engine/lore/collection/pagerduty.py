"""The faux PagerDuty (DESIGN.md, "Ingest", "The faux sources").

For the demo, PagerDuty is a folder in the lake, `sources/pagerduty/incidents/<id>.json`, behind a small API
that answers what the real one would: get one incident. Each record holds the incident and its log entries.
Built by code from the incident's response facts (data/faux/<id>.json) and its ServiceNow record, so the two
agree on people and times; the notes and status updates are the same ones synced into ServiceNow.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta

from .. import config
from ..storage import lake
from . import estate, servicenow, slack

PREFIX = "sources/pagerduty/incidents/"
FAUX = config.ROOT / "data" / "faux"
PRIORITY = {"1": "P1", "2": "P2", "3": "P3", "4": "P4"}
# The incidents name the team they asked for in their own words; the archetype's team each means. A label that names a
# person is a request to that person. Labels not here page no policy (kept, as real records keep such things).
TEAM_OF = {"dba": "dba", "dba on call": "dba", "database engineering": "dba", "database": "dba",
           "database engineer": "dba", "risk-platform": "fraud-eng", "payments-api dev": "payments-platform"}


def _user(name: str) -> dict:
    """A person as PagerDuty refers to them: their user, with the same id as the estate's PagerDuty feed."""
    p = estate.person(slack._person(name))
    return p["pagerduty"] if p else {"summary": name}


def _targets(label: str) -> list[dict]:
    """Who a responder request pages: the team's escalation policy, or the person it names."""
    team = TEAM_OF.get(label.strip().lower())
    if team:
        ep = estate.paging_for(team).get("escalation_policy")
        return [ep] if ep else []
    p = estate.person(label.split()[0]) if label.strip() else None
    return [p["pagerduty"]] if p else []


def get_incident(incident_id: str) -> dict | None:
    body = lake.get(f"{PREFIX}{incident_id}.json")
    return json.loads(body) if body else None


def get_user(user_id: str) -> dict | None:
    """GET /users/{id}: served from the estate's PagerDuty feed, as the same account answers both."""
    return estate.pagerduty_user(user_id)


def with_users(rec: dict | None) -> dict | None:
    """The incident with every user it refers to fetched in full (GET /users/{id}), as a pull does to get who they
    are: the log entries carry only PagerDuty's own reference."""
    if rec is None:
        return None
    ids = list(dict.fromkeys(re.findall(r"'id': '(P[A-Z0-9]+)', 'type': 'user_reference'", str(rec))))
    return {**rec, "users": [u for u in map(get_user, ids) if u]}


def _sn_note(sn: dict, starts: str) -> str | None:
    return next((n["at"] for n in sn["work_notes"] if n["by"] == "PagerDuty integration" and n["text"].startswith(starts)), None)


def incident(incident_id: str) -> dict:
    fx = json.loads((FAUX / f"{incident_id}.json").read_text())
    sn = servicenow.record(incident_id)
    alert = json.loads((config.RECORDS_DIR / "incidents" / incident_id / "alert.json").read_text())
    pd = fx["pagerduty"]
    triggered = _sn_note(sn, f"PagerDuty incident #{pd['number']}")
    acked = next(a for a in sn["activity"] if a["field"] == "assigned_to")
    oncall = acked["to"]
    group = sn["assignment_group"]
    paging = estate.paging_for(group)
    channel = slack.channel_ref(incident_id)
    log = [
        {"type": "trigger_log_entry", "created_at": triggered, "agent": "ServiceNow integration",
         "summary": f"Triggered through the ServiceNow integration from {sn['number']}"},
        {"type": "notify_log_entry", "created_at": (datetime.fromisoformat(triggered) + timedelta(seconds=2)).isoformat(),
         "agent": "PagerDuty", "summary": f"Notified {oncall} ({group} primary on-call) by push and SMS",
         "user": _user(oncall), **paging},
        {"type": "annotate_log_entry", "created_at": (datetime.fromisoformat(triggered) + timedelta(seconds=3)).isoformat(),
         "agent": "Slack integration", "summary": f"Incident channel #{channel['name']} created"},
        {"type": "acknowledge_log_entry", "created_at": acked["at"], "agent": _user(oncall),
         "summary": f"Acknowledged by {oncall}"},
    ]
    for note in sn["work_notes"]:
        t = note["text"]
        if note["by"] == "PagerDuty integration" and t.startswith("Responder request:"):
            label = t.replace("Responder request: ", "").split(" on-call added")[0]
            log.append({"type": "responder_request_log_entry", "created_at": note["at"], "agent": _user(oncall),
                        "summary": t.replace("Responder request: ", "Responders requested: ").rstrip("."),
                        "responder_request_targets": _targets(label)})
        elif note["by"] == "PagerDuty integration" and "accepted the responder request" in t:
            log.append({"type": "responder_accept_log_entry", "created_at": note["at"], "agent": _user(t.split(" (")[0]),
                        "summary": t.rstrip(".")})
        elif note["by"] not in ("PagerDuty integration", "Splunk ITSI integration") and not t.startswith("Declared SEV"):
            log.append({"type": "annotate_log_entry", "created_at": note["at"], "agent": _user(note["by"]),
                        "summary": f"Note added: {t}"})
        elif t.startswith("Declared SEV"):
            log.append({"type": "priority_change_log_entry", "created_at": note["at"], "agent": _user(note["by"]),
                        "summary": f"Priority changed to {PRIORITY[sn['priority'][:1]]}"})
    for c in sn.get("comments", []):
        log.append({"type": "status_update_log_entry", "created_at": c["at"], "agent": _user(c["by"]),
                    "summary": f"Status update: {c['text']}"})
    log.append({"type": "resolve_log_entry", "created_at": sn["resolved_at"], "agent": _user(sn["resolved_by"]),
                "summary": f"Resolved by {sn['resolved_by']}"})
    log.sort(key=lambda e: e["created_at"])
    for n, e in enumerate(log, start=1):
        e["id"] = f"R{pd['id'][1:]}{n:02d}"
    return {
        "id": pd["id"],
        "incident_number": pd["number"],
        "title": alert["title"],
        "description": sn["description"],
        "service": estate.pagerduty_service(alert["service"]) or {"summary": alert["service"]},
        "escalation_policy": paging.get("escalation_policy") or {"summary": f"{group} escalation"},
        "urgency": "high" if sn["priority"][:1] in "12" else "low",
        "priority": {"summary": PRIORITY[sn["priority"][:1]]},
        "status": "resolved",
        "created_at": triggered,
        "acknowledged_at": acked["at"],
        "resolved_at": sn["resolved_at"],
        "assignments": [{"assignee": _user(oncall), "at": acked["at"]}],
        "external_references": [{"system": "ServiceNow", "number": sn["number"]}],
        "conference_bridge": {"slack_channel": channel},
        "log_entries": log,
    }


def seed() -> dict:
    done = []
    for d in sorted(p for p in (config.RECORDS_DIR / "incidents").iterdir() if (FAUX / f"{p.name}.json").exists()):
        inc = incident(d.name)
        where = lake.put(f"{PREFIX}{inc['id']}.json", json.dumps(inc, indent=1) + "\n", data_date=inc["created_at"])
        done.append(inc["id"])
    return {"incidents": len(done), "at": where.rsplit("/", 1)[0] if done else None}
