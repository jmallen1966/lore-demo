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
from datetime import datetime, timedelta, timezone

from .. import config
from . import estate, servicenow, source

PREFIX = "sources/slack/channels/"
BOT = {"id": "B0PAGERDTY", "name": "PagerDuty"}


def _id(prefix: str, seed: str) -> str:
    return prefix + hashlib.sha256(seed.encode()).hexdigest()[:9].upper()


def _ts(iso: str) -> str:
    return f"{datetime.fromisoformat(iso).timestamp():.6f}"


def channel_ref(incident_id: str) -> dict | None:
    """The incident channel's id and name, as PagerDuty creates it: inc-<PagerDuty number>-<title>. Where nobody was
    paged the on-call made it by hand, inc-<ticket number>-<title>; a person may have renamed it since (the meta's
    channel_name); None when no channel was kept."""
    lk = source.links(incident_id)
    if "no_channel" in lk:
        return None
    d = config.RECORDS_DIR / "incidents" / incident_id
    alert = source.alert(incident_id)
    ticket = json.loads((d / "ticket.json").read_text())
    slug = re.sub(r"[^a-z0-9]+", "-", (alert["title"] if alert else ticket["short_description"]).lower()).strip("-")[:40].strip("-")
    fx = source.facts(incident_id) if "no_page" not in lk else None
    name = f"inc-{fx['pagerduty']['number']}-{slug}" if fx else f"inc-{ticket['number'].lower()}-{slug}"
    if "renamed_channel" in lk:
        name = source.meta(incident_id).get("channel_name") or name
    return {"id": _id("C", incident_id), "name": name}


def channel_created(ch: dict) -> str:
    """When a channel was created, as an ISO time (Slack keeps epoch seconds)."""
    return datetime.fromtimestamp(ch["channel"]["created"], timezone.utc).isoformat()


def opened_priority(sn: dict) -> str:
    """The priority the ticket was opened at (its first activity entry), as the page shows it when triggered."""
    created = next((a["to"] for a in sn.get("activity", []) if a.get("field") == "created"), "")
    m = re.search(r"priority (\d)", created)
    return m.group(1) if m else sn["priority"][:1]


def get_channel(channel_id: str) -> dict | None:
    return source.read(PREFIX, channel_id)


def channel(incident_id: str) -> dict:
    d = config.RECORDS_DIR / "incidents" / incident_id
    chat = [json.loads(x) for x in (d / "chat.jsonl").read_text().splitlines() if x.strip()]
    lk = source.links(incident_id)
    fx = source.facts(incident_id) if "no_page" not in lk else None   # None: nobody was paged, a person made the channel
    sn = servicenow.record(incident_id)
    ref = channel_ref(incident_id)
    alert = source.alert(incident_id)
    service = alert["service"] if alert else (sn["cmdb_ci"]["display_value"] if isinstance(sn["cmdb_ci"], dict) else sn["cmdb_ci"])
    pd = fx["pagerduty"] if fx else None
    humans = [m for m in chat if m.get("role") and m["role"] != "bot"]
    bots = [m for m in chat if m.get("role") == "bot"]
    if pd:
        triggered = next(n["at"] for n in sn["work_notes"]
                         if n["by"] == "PagerDuty integration" and n["text"].startswith(f"PagerDuty incident #{pd['number']}"))
        created = datetime.fromisoformat(triggered) + timedelta(seconds=3)
    else:
        created = datetime.fromisoformat((humans or chat)[0]["at"]) - timedelta(seconds=2)
    if humans and datetime.fromisoformat(humans[0]["at"]) <= created:
        created = datetime.fromisoformat(humans[0]["at"]) - timedelta(seconds=2)

    people: dict[str, dict] = {}
    for m in humans:
        name = source.person(m["author"])
        if name in people:
            continue
        who = estate.person(name)   # single sign-on: the enterprise's email and title, as every other tool has them
        people[name] = ({"id": _id("U", who["email"]), "name": who["email"].split("@")[0], "real_name": who["name"],
                         "profile": {"real_name": who["name"], "display_name": name, "title": who["title"],
                                     "email": who["email"]}}
                        if who else {"id": _id("U", name), "name": name.lower(), "real_name": name,
                                     "profile": {"real_name": name, "display_name": name, "title": m["role"]}})
    acked = next(a for a in sn["activity"] if a["field"] == "assigned_to")
    messages = []
    if pd:
        messages.append({"type": "message", "subtype": "bot_message", "bot_id": BOT["id"], "username": BOT["name"],
                         "ts": _ts(created.isoformat()),
                         "text": f":rotating_light: Incident #{pd['number']} triggered: {sn['short_description']}\n"
                                 f"Service: {service} | Priority: P{opened_priority(sn)} | ServiceNow: {sn['number']}"})
    joined: set[str] = set()
    by_at: dict[str, str] = {}   # a chat line's time -> its ts, so a reply finds its thread
    for m in sorted(humans + bots, key=lambda m: m["at"]):
        ts = _ts(m["at"])
        by_at.setdefault(m["at"], ts)
        if m.get("role") == "bot":
            if pd and alert and alert["title"] in m["text"]:
                continue   # the alert itself: the PagerDuty post above carries it
            msg = {"type": "message", "subtype": "bot_message", "bot_id": _id("B", m["author"]), "username": m["author"],
                   "ts": ts, "text": m["text"]}
        else:
            name = source.person(m["author"])
            u = people[name]
            if name not in joined:
                joined.add(name)
                messages.append({"type": "message", "subtype": "channel_join", "user": u["id"],
                                 "ts": _ts((datetime.fromisoformat(m["at"]) - timedelta(seconds=1)).isoformat()),
                                 "text": f"<@{u['id']}> has joined the channel"})
            msg = {"type": "message", "user": u["id"], "ts": ts, "text": m["text"]}
        if m.get("thread_of") and m["thread_of"] in by_at:   # a reply in a thread, as the export marks it
            msg["thread_ts"] = by_at[m["thread_of"]]
        messages.append(msg)
    for msg in messages:   # a thread's parent carries its own ts as thread_ts and how many replied
        replies = [r for r in messages if r.get("thread_ts") == msg["ts"] and r is not msg]
        if replies:
            msg["thread_ts"] = msg["ts"]
            msg["reply_count"] = len(replies)
    if pd:
        messages.append({"type": "message", "subtype": "bot_message", "bot_id": BOT["id"], "username": BOT["name"],
                         "ts": _ts((datetime.fromisoformat(acked["at"]) + timedelta(seconds=1)).isoformat()),
                         "text": f":white_check_mark: Incident #{pd['number']} acknowledged by {acked['to']}"})
        if sn.get("resolved_at"):
            messages.append({"type": "message", "subtype": "bot_message", "bot_id": BOT["id"], "username": BOT["name"],
                             "ts": _ts((datetime.fromisoformat(sn["resolved_at"]) + timedelta(seconds=2)).isoformat()),
                             "text": f":large_green_circle: Incident #{pd['number']} resolved by {sn['resolved_by']}"})
    messages.sort(key=lambda x: float(x["ts"]))
    first_user = next((people[source.person(m["author"])]["id"] for m in humans), BOT["id"])
    return {
        "channel": {"id": ref["id"], "name": ref["name"], "created": int(created.timestamp()),
                    "creator": BOT["id"] if pd else first_user,
                    "topic": {"value": f"Incident #{pd['number']} | {sn['short_description']} | {sn['number']}" if pd
                              else f"{sn['short_description']} | {sn['number']}"},
                    "purpose": {"value": f"Response channel for PagerDuty incident #{pd['number']}" if pd
                                else f"Response channel for {sn['number']}"},
                    "members": ([BOT["id"]] if pd else []) + [u["id"] for u in people.values()]},
        "users": list(people.values()),
        "bots": [BOT] if pd else [],
        "messages": messages,
    }


def seed() -> dict:
    """Write every demo incident's Slack channel into the faux Slack in the lake."""
    return source.seed(PREFIX, "channels", source.incidents(without="no_channel"), channel,
                       lambda ch: ch["channel"]["id"], channel_created)
