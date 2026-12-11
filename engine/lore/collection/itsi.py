"""The faux ITSI (DESIGN.md, "Ingest", "The faux sources").

For the demo, ITSI is a folder in the lake, `sources/itsi/episodes/<episode id>.json`, behind a small API that
answers what the real one would: get one episode. Each episode holds the episode itself, its notable events,
and its activity. Built by code from the incident's KPI readings (data/faux/<id>.itsi.json, extracted once from
the telemetry), the estate archetype's ITSI KPIs and thresholds (data/records/estate/payments.yaml, the same ITSI
the estate is fed from, so each event carries the KPI and service ids of a Signal in the estate), the alert, and the
incident's ServiceNow record (so the two sources agree on times).
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta

from .. import config
from . import estate, servicenow, source

PREFIX = "sources/itsi/episodes/"
FAUX = config.FAUX_DIR
LEVELS = ["normal", "medium", "high", "critical"]
WINDOW_BEFORE = timedelta(minutes=30)   # notable events this long before the alert belong to the episode


def kpis() -> dict[tuple[str, str], dict]:
    """ITSI's KPIs by (what it monitors, field), with their ids: the estate archetype's."""
    return estate.itsi_kpis()


def level(kpi: dict, value: float) -> str | None:
    """The severity of a reading under the KPI's thresholds (higher is worse); None for a KPI with none set."""
    set_ = [n for n in ("critical", "high", "medium") if n in kpi]
    if not set_ or kpi.get("direction") == "down":
        return None
    for name in set_:
        if value >= kpi[name]:
            return name
    return "normal"


def _ids(k: dict, entity: str) -> dict:
    """The ids an event carries: ITSI's service and KPI, and the entity's CMDB sys_id (an entity info field ITSI
    fills when entities are imported from the CMDB)."""
    ci = estate.cmdb_ci(entity)
    return {"itsi_service_id": k["service_id"], "itsi_kpi_id": k["kpi_id"], **({"cmdb_ci": ci["value"]} if ci else {})}


# ------------------------------------------------------------------ the faux API

def get_episode(episode_id: str) -> dict | None:
    return source.read(PREFIX, episode_id)


# ------------------------------------------------------------------ making the faux environment

def notable_events(readings: list[dict], kp: dict, start: datetime, end: datetime) -> list[dict]:
    """A notable event each time a thresholded KPI changes severity on an entity, within the window. A KPI
    starts at normal; returning to normal is an event too."""
    current: dict[tuple, str] = {}
    out = []
    for r in sorted(readings, key=lambda r: r["at"]):
        k = kp.get((r["entity"], r["kpi"]))
        lv = level(k, r["value"]) if k else None
        if lv is None:
            continue
        key = (r["entity"], r["kpi"])
        was = current.get(key, "normal")
        current[key] = lv
        at = datetime.fromisoformat(r["at"])
        if lv == was or not (start <= at <= end):
            continue
        threshold = k[lv] if lv != "normal" else min(k[n] for n in ("medium", "high", "critical") if n in k)
        verb = "back to normal" if lv == "normal" else f"{lv}: at or above {threshold}{k['unit']}"
        out.append({"time": r["at"], "source": "ITSI KPI threshold", "entity": r["entity"], "kpi": r["kpi"],
                    "kpi_title": k["title"], "value": r["value"], "unit": k["unit"], "threshold": threshold,
                    "severity": lv, "title": f"{r['entity']} {k['title']} {r['value']:g}{k['unit']} ({verb})",
                    **_ids(k, r["entity"])})
    return out


def episode(incident_id: str) -> dict:
    d = config.RECORDS_DIR / "incidents" / incident_id
    alert = json.loads((d / "alert.json").read_text())
    rd = json.loads((FAUX / f"{incident_id}.itsi.json").read_text())["readings"]
    sn = servicenow.record(incident_id)
    linked = "no_episode" not in source.links(incident_id)   # a hand-raised ticket never pointed at the episode
    kp = kpis()
    fired = datetime.fromisoformat(alert["at"])
    resolved = datetime.fromisoformat(sn.get("resolved_at") or sn.get("closed_at") or source.meta(incident_id).get("end") or alert["at"])
    events = notable_events(rd, kp, fired - WINDOW_BEFORE, resolved + timedelta(minutes=30))
    # The correlation search that fired: the event the aggregation policy acted on (it opened the ticket).
    trigger_sev = max((e["severity"] for e in events if e["time"] <= alert["at"] or abs(
        (datetime.fromisoformat(e["time"]) - fired).total_seconds()) <= 60), key=LEVELS.index, default="high")
    k = kp[(alert["entity"], alert["kpi"])]   # the KPI the alert fired on
    events.append({"time": alert["at"], "source": alert["source"], "entity": alert["entity"], "kpi": alert["kpi"],
                   "kpi_title": k["title"], "value": None, "unit": k.get("unit", ""), "threshold": None,
                   "severity": trigger_sev, "title": f"{alert['title']}: {alert['details']}", **_ids(k, alert["entity"])})
    events.sort(key=lambda e: e["time"])
    eid = servicenow.episode_id(incident_id)
    for n, e in enumerate(events, start=1):
        e["event_id"] = f"{eid[:8]}-{n:03d}"
    severity = max((e["severity"] for e in events), key=LEVELS.index)
    ack = next((a["at"] for a in sn["activity"] if a["field"] == "assigned_to"), None)
    first = events[0]["time"]
    activity = [{"time": first, "by": "ITSI", "action": "created",
                 "detail": f"episode created by aggregation policy \"{alert['service']} service health\""}]
    if linked:
        activity += [
            {"time": sn["opened_at"], "by": "Splunk Add-on for ServiceNow", "action": "ticket created",
             "detail": f"ServiceNow incident {sn['number']}"},
            {"time": ack, "by": "ServiceNow sync", "action": "status", "detail": "New -> In Progress"},
            {"time": sn.get("resolved_at"), "by": "ServiceNow sync", "action": "status", "detail": "In Progress -> Resolved"},
            {"time": sn.get("closed_at"), "by": "ServiceNow sync", "action": "status", "detail": "Resolved -> Closed"},
        ]
        activity = [a for a in activity if a["time"]]
    return {
        "episode_id": eid,
        "title": alert["title"],
        "description": alert["details"],
        "severity": severity,
        "status": "Closed",
        "service": alert["service"],
        "entities": sorted({e["entity"] for e in events}),
        "aggregation_policy": f"{alert['service']} service health",
        "first_event_time": first,
        "last_event_time": events[-1]["time"],
        "event_count": len(events),
        "tickets": [{"system": "ServiceNow", "number": sn["number"]}] if linked else [],
        "notable_events": events,
        "activity": sorted(activity, key=lambda a: a["time"]),
    }


def seed() -> dict:
    """Write every demo incident's ITSI episode into the faux ITSI in the lake."""
    ids = [i for i in source.incidents(".itsi.json") if source.alert(i)]   # a monitor caught it, and its readings exist
    return source.seed(PREFIX, "episodes", ids, episode,
                       lambda ep: ep["episode_id"], lambda ep: ep["first_event_time"])
