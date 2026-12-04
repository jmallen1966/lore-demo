"""The faux Slack (DESIGN.md, "Ingest", "The faux sources").

For the demo, Slack is a folder in the lake, `sources/slack/channels/<id>.json`, behind a small API that answers
what the real one would: get one channel with its messages. Each record is in Slack's export shape: the
channel (name, created by PagerDuty, topic, members), its users (each with the enterprise email and title single
sign-on gives them, from the estate archetype), and its messages with user ids and timestamps,
including the PagerDuty bot's posts and members joining. Built by code from the incident's chat, its response
facts and its ServiceNow record.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timedelta

from .. import config
from ..storage import lake
from . import estate

PREFIX = "sources/slack/channels/"
FAUX = config.ROOT / "data" / "faux"
BOT = {"id": "B0PAGERDTY", "name": "PagerDuty"}


def _id(prefix: str, seed: str) -> str:
    return prefix + hashlib.sha256(seed.encode()).hexdigest()[:9].upper()


def _person(name: str) -> str:
    return re.sub(r"\s*\(.*\)$", "", name or "").strip()


def _ts(iso: str) -> str:
    return f"{datetime.fromisoformat(iso).timestamp():.6f}"


def channel_ref(incident_id: str) -> dict:
    """The incident channel's id and name, as PagerDuty creates it: inc-<PagerDuty number>-<title>."""
    fx = json.loads((FAUX / f"{incident_id}.json").read_text())
    alert = json.loads((config.RECORDS_DIR / "incidents" / incident_id / "alert.json").read_text())
    slug = re.sub(r"[^a-z0-9]+", "-", alert["title"].lower()).strip("-")[:40].strip("-")
    return {"id": _id("C", incident_id), "name": f"inc-{fx['pagerduty']['number']}-{slug}"}


def channel_created(ch: dict) -> str:
    """When a channel was created, as an ISO time (Slack keeps epoch seconds)."""
    from datetime import timezone
    return datetime.fromtimestamp(ch["channel"]["created"], timezone.utc).isoformat()


def opened_priority(sn: dict) -> str:
    """The priority the ticket was opened at (its first activity entry), as the page shows it when triggered."""
    created = next((a["to"] for a in sn.get("activity", []) if a.get("field") == "created"), "")
    m = re.search(r"priority (\d)", created)
    return m.group(1) if m else sn["priority"][:1]


def get_channel(channel_id: str) -> dict | None:
    body = lake.get(f"{PREFIX}{channel_id}.json")
    return json.loads(body) if body else None


def channel(incident_id: str) -> dict:
    from . import servicenow
    d = config.RECORDS_DIR / "incidents" / incident_id
    chat = [json.loads(x) for x in (d / "chat.jsonl").read_text().splitlines() if x.strip()]
    fx = json.loads((FAUX / f"{incident_id}.json").read_text())
    sn = servicenow.record(incident_id)
    ref = channel_ref(incident_id)
    pd = fx["pagerduty"]
    triggered = next(n["at"] for n in sn["work_notes"]
                     if n["by"] == "PagerDuty integration" and n["text"].startswith(f"PagerDuty incident #{pd['number']}"))
    humans = [m for m in chat if m.get("role") and m["role"] != "bot"]
    created = datetime.fromisoformat(triggered) + timedelta(seconds=3)
    if humans and datetime.fromisoformat(humans[0]["at"]) <= created:
        created = datetime.fromisoformat(humans[0]["at"]) - timedelta(seconds=2)

    people: dict[str, dict] = {}
    for m in humans:
        name = _person(m["author"])
        if name in people:
            continue
        who = estate.person(name)   # single sign-on: the enterprise's email and title, as every other tool has them
        people[name] = ({"id": _id("U", who["email"]), "name": who["email"].split("@")[0], "real_name": who["name"],
                         "profile": {"real_name": who["name"], "display_name": name, "title": who["title"],
                                     "email": who["email"]}}
                        if who else {"id": _id("U", name), "name": name.lower(), "real_name": name,
                                     "profile": {"real_name": name, "display_name": name, "title": m["role"]}})
    acked = next(a for a in sn["activity"] if a["field"] == "assigned_to")
    messages = [{"type": "message", "subtype": "bot_message", "bot_id": BOT["id"], "username": BOT["name"],
                 "ts": _ts(created.isoformat()),
                 "text": f":rotating_light: Incident #{pd['number']} triggered: {sn['short_description']}\n"
                         f"Service: {json.loads((d / 'alert.json').read_text())['service']} | "
                         f"Priority: P{opened_priority(sn)} | ServiceNow: {sn['number']}"}]
    joined: set[str] = set()
    for m in humans:
        name = _person(m["author"])
        u = people[name]
        if name not in joined:
            joined.add(name)
            messages.append({"type": "message", "subtype": "channel_join", "user": u["id"],
                             "ts": _ts((datetime.fromisoformat(m["at"]) - timedelta(seconds=1)).isoformat()),
                             "text": f"<@{u['id']}> has joined the channel"})
        messages.append({"type": "message", "user": u["id"], "ts": _ts(m["at"]), "text": m["text"]})
    messages.append({"type": "message", "subtype": "bot_message", "bot_id": BOT["id"], "username": BOT["name"],
                     "ts": _ts((datetime.fromisoformat(acked["at"]) + timedelta(seconds=1)).isoformat()),
                     "text": f":white_check_mark: Incident #{pd['number']} acknowledged by {acked['to']}"})
    messages.append({"type": "message", "subtype": "bot_message", "bot_id": BOT["id"], "username": BOT["name"],
                     "ts": _ts((datetime.fromisoformat(sn["resolved_at"]) + timedelta(seconds=2)).isoformat()),
                     "text": f":large_green_circle: Incident #{pd['number']} resolved by {sn['resolved_by']}"})
    messages.sort(key=lambda x: float(x["ts"]))
    return {
        "channel": {"id": ref["id"], "name": ref["name"], "created": int(created.timestamp()),
                    "creator": BOT["id"],
                    "topic": {"value": f"Incident #{pd['number']} | {sn['short_description']} | {sn['number']}"},
                    "purpose": {"value": f"Response channel for PagerDuty incident #{pd['number']}"},
                    "members": [BOT["id"]] + [u["id"] for u in people.values()]},
        "users": list(people.values()),
        "bots": [BOT],
        "messages": messages,
    }


def seed() -> dict:
    done = []
    for d in sorted(p for p in (config.RECORDS_DIR / "incidents").iterdir() if (FAUX / f"{p.name}.json").exists()):
        ch = channel(d.name)
        where = lake.put(f"{PREFIX}{ch['channel']['id']}.json", json.dumps(ch, indent=1) + "\n",
                         data_date=channel_created(ch))
        done.append(ch["channel"]["name"])
    return {"channels": len(done), "at": where.rsplit("/", 1)[0] if done else None}
