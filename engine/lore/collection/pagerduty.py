"""The faux PagerDuty (DESIGN.md, "Ingest", "The faux sources").

For the demo, PagerDuty is a folder in the lake, `sources/pagerduty/incidents/<id>.json`, behind a small API
that answers what the real one would: get one incident. Each record holds the incident and its log entries.
Built by code from the incident's response facts (data/faux/<id>.json) and its ServiceNow record, so the two
agree on people and times; the notes and status updates are the same ones synced into ServiceNow.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta

from .. import config
from ..storage import lake
from . import servicenow, slack

PREFIX = "sources/pagerduty/incidents/"
FAUX = config.ROOT / "data" / "faux"
PRIORITY = {"1": "P1", "2": "P2", "3": "P3", "4": "P4"}


def get_incident(incident_id: str) -> dict | None:
    body = lake.get(f"{PREFIX}{incident_id}.json")
    return json.loads(body) if body else None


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
    channel = slack.channel_ref(incident_id)
    log = [
        {"type": "trigger_log_entry", "created_at": triggered, "agent": "ServiceNow integration",
         "summary": f"Triggered through the ServiceNow integration from {sn['number']}"},
        {"type": "notify_log_entry", "created_at": (datetime.fromisoformat(triggered) + timedelta(seconds=2)).isoformat(),
         "agent": "PagerDuty", "summary": f"Notified {oncall} ({group} primary on-call) by push and SMS"},
        {"type": "annotate_log_entry", "created_at": (datetime.fromisoformat(triggered) + timedelta(seconds=3)).isoformat(),
         "agent": "Slack integration", "summary": f"Incident channel #{channel['name']} created"},
        {"type": "acknowledge_log_entry", "created_at": acked["at"], "agent": oncall,
         "summary": f"Acknowledged by {oncall}"},
    ]
    for note in sn["work_notes"]:
        t = note["text"]
        if note["by"] == "PagerDuty integration" and t.startswith("Responder request:"):
            log.append({"type": "responder_request_log_entry", "created_at": note["at"], "agent": oncall,
                        "summary": t.replace("Responder request: ", "Responders requested: ").rstrip(".")})
        elif note["by"] == "PagerDuty integration" and "accepted the responder request" in t:
            log.append({"type": "responder_accept_log_entry", "created_at": note["at"], "agent": t.split(" (")[0],
                        "summary": t.rstrip(".")})
        elif note["by"] not in ("PagerDuty integration", "Splunk ITSI integration") and not t.startswith("Declared SEV"):
            log.append({"type": "annotate_log_entry", "created_at": note["at"], "agent": note["by"],
                        "summary": f"Note added: {t}"})
        elif t.startswith("Declared SEV"):
            log.append({"type": "priority_change_log_entry", "created_at": note["at"], "agent": note["by"],
                        "summary": f"Priority changed to {PRIORITY[sn['priority'][:1]]}"})
    for c in sn.get("comments", []):
        log.append({"type": "status_update_log_entry", "created_at": c["at"], "agent": c["by"],
                    "summary": f"Status update: {c['text']}"})
    log.append({"type": "resolve_log_entry", "created_at": sn["resolved_at"], "agent": sn["resolved_by"],
                "summary": f"Resolved by {sn['resolved_by']}"})
    log.sort(key=lambda e: e["created_at"])
    for n, e in enumerate(log, start=1):
        e["id"] = f"R{pd['id'][1:]}{n:02d}"
    return {
        "id": pd["id"],
        "incident_number": pd["number"],
        "title": alert["title"],
        "description": sn["description"],
        "service": {"summary": alert["service"]},
        "escalation_policy": {"summary": f"{group} escalation"},
        "urgency": "high" if sn["priority"][:1] in "12" else "low",
        "priority": {"summary": PRIORITY[sn["priority"][:1]]},
        "status": "resolved",
        "created_at": triggered,
        "acknowledged_at": acked["at"],
        "resolved_at": sn["resolved_at"],
        "assignments": [{"assignee": oncall, "at": acked["at"]}],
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
