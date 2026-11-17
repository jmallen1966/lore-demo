"""Extract each demo incident's response facts once, for the faux sources to share (DESIGN.md, "How the demo's
faux sources are made").

Who acknowledged the page and when, who declared it and at what severity, which responders were added, the
engineers' work notes on the key moments, and the stakeholder status updates. ServiceNow's work notes and
activity now, and PagerDuty's log later, are all built from these, so the sources agree on people and times.
Read from the incident's own episode, timeline, chat and ticket only (never the answer key). A model writes the
facts; code checks names and times and sets every id.

    .venv/bin/python scripts/gen_source_facts.py INC-004     # these incidents (overwrites)
    .venv/bin/python scripts/gen_source_facts.py             # every incident without facts
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "engine"))
from lore import llm  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RECORDS = ROOT / "data" / "records" / "incidents"
OUT = ROOT / "data" / "faux"
MODEL = "claude-sonnet-5-5"

_AT = {"type": "string"}
_NOTE = {"type": "object", "additionalProperties": False,
         "properties": {"at": _AT, "by": {"type": "string"}, "text": {"type": "string"}},
         "required": ["at", "by", "text"]}
SCHEMA = {
    "type": "object", "additionalProperties": False,
    "properties": {
        "acknowledged": {"type": "object", "additionalProperties": False,
                         "properties": {"at": _AT, "by": {"type": "string"}}, "required": ["at", "by"]},
        "declared": {"type": "object", "additionalProperties": False,
                     "properties": {"at": _AT, "by": {"type": "string"},
                                    "severity": {"type": "string", "enum": ["SEV1", "SEV2", "SEV3", "SEV4", "none"]}},
                     "required": ["at", "by", "severity"]},
        "responders_added": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "properties": {"at": _AT, "team": {"type": "string"}, "joined": {"type": "string"},
                           "joined_at": _AT, "by": {"type": "string"}},
            "required": ["at", "team", "joined", "joined_at", "by"]}},
        "engineer_notes": {"type": "array", "items": _NOTE},
        "status_updates": {"type": "array", "items": _NOTE},
    },
    "required": ["acknowledged", "declared", "responders_added", "engineer_notes", "status_updates"],
}

SYSTEM = """You read one past incident's records (the monitoring episode, the incident timeline, the chat
channel and the ServiceNow ticket) and extract how the response ran, as the tools would have recorded it.
Use only what the records show; never add an event, a person or a reason they do not contain."""

TASK = """Report, with every time as HH:MM:SS taken from the records:
- acknowledged: who acknowledged the page first, and when (the first on-call responder's acknowledgement
  in the chat or timeline).
- declared: when the incident was declared and by whom, and the severity declared (SEV1 to SEV4); if the
  records show no declaration, severity "none" and the time and person of the acknowledgement.
- responders_added: each team paged or added after the first responder (for example a DBA on call): when
  it was paged, the team, who joined from it and when ("" if nobody is shown joining), and who paged it
  ("" if not shown). [] if none.
- engineer_notes: 3 to 6 work notes an engineer would write in the ticket at the key moments (what was
  ruled out, a decision taken or held, an approval asked for or given, the fix, recovery), each at the
  time of that moment, by the person who did it, in terse ticket style, at most 20 words.
- status_updates: 1 or 2 stakeholder updates (what is affected, what is being done), each at a moment the
  records show, by the incident commander if there is one, else the responder; at most 30 words. [] if
  the records show no customer or business impact.

THE MONITORING EPISODE:
{episode}

THE TIMELINE:
{timeline}

THE CHAT:
{chat}

THE SERVICENOW TICKET:
{ticket}"""


def person(name: str) -> str:
    """'Tom (SRE)' and 'Tom' are the same person."""
    return re.sub(r"\s*\(.*\)$", "", name or "").strip()


def pd_ids(incident_id: str) -> dict:
    """The PagerDuty incident's number and id: deterministic, shaped like PagerDuty's."""
    n = int(incident_id.split("-")[1])
    h = base64.b32encode(hashlib.sha256(incident_id.encode()).digest()).decode()
    return {"number": 4800 + n, "id": "Q" + h[:6]}


def facts(incident_id: str) -> dict:
    d = RECORDS / incident_id
    ep = json.loads((d / "alert.json").read_text())
    timeline = json.loads((d / "timeline.json").read_text())
    chat = [json.loads(x) for x in (d / "chat.jsonl").read_text().splitlines() if x.strip()]
    ticket = json.loads((d / "ticket.json").read_text())
    lines = lambda xs: "\n".join(f"{x['at'][11:19]} {person(x.get('author', ''))}{': ' if x.get('author') else ''}{x['text']}"  # noqa: E731
                                 for x in xs)
    out = llm.json_call(SYSTEM, TASK.format(episode=json.dumps(ep, indent=1), timeline=lines(timeline),
                                            chat=lines(chat), ticket=json.dumps(ticket, indent=1)),
                        SCHEMA, max_tokens=32000, effort="medium", model=MODEL, stream=True)
    # Checks: every person is in the chat; every time is a clock time.
    people = {person(m["author"]) for m in chat}
    problems = []

    def check(who: str, where: str) -> None:
        if who and person(who) not in people:
            problems.append(f"{where}: '{who}' is not in the chat")

    check(out["acknowledged"]["by"], "acknowledged")
    check(out["declared"]["by"], "declared")
    for r in out["responders_added"]:
        check(r["joined"], "responder joined")
        check(r["by"], "responder paged by")
    for k in ("engineer_notes", "status_updates"):
        for x in out[k]:
            check(x["by"], k)
    for k, x in [("acknowledged", out["acknowledged"]), ("declared", out["declared"])] + \
            [(k, x) for k in ("engineer_notes", "status_updates", "responders_added") for x in out[k]]:
        for f in ("at", "joined_at"):
            if f in x and x[f] and not re.fullmatch(r"\d{2}:\d{2}(:\d{2})?", x[f]):
                problems.append(f"{k}: bad time {x[f]}")
    return {"incident": incident_id, "model": MODEL, "pagerduty": pd_ids(incident_id), **out, "problems": problems}


def main(ids: list[str]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    todo = ids or sorted(p.name for p in RECORDS.iterdir() if p.is_dir() and not (OUT / f"{p.name}.json").exists())
    for inc in todo:
        f = facts(inc)
        (OUT / f"{inc}.json").write_text(json.dumps(f, indent=1) + "\n")
        print(f"{inc}: ack {f['acknowledged']['by']} {f['acknowledged']['at']}, declared {f['declared']['severity']}, "
              f"{len(f['responders_added'])} responders, {len(f['engineer_notes'])} notes, "
              f"{len(f['status_updates'])} updates, problems {f['problems']}")


if __name__ == "__main__":
    main(sys.argv[1:])
