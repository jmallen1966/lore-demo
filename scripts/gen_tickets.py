"""Add a ServiceNow incident record (ticket.json) with its disposition to each demo incident.

One-off data enrichment (DESIGN.md, "Ingest"): a real incident package holds the ServiceNow ticket and how
it was closed; the demo had only a header. Each ticket is written from that incident's own ITSI episode
(alert.json), timeline and Slack chat, nothing else: never the answer key (decisions.json), the
generator's summary in meta.json, the runbook or the seed. Text fields are drafted by a model as the
resolving engineer would write them; numbers, ids and times are set by code.

    .venv/bin/python scripts/gen_tickets.py            # every incident without a ticket.json
    .venv/bin/python scripts/gen_tickets.py INC-004    # just these (overwrites)
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "engine"))
from lore import llm  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent / "data" / "records" / "incidents"
MODEL = "claude-sonnet-5-5"

CLOSE_CODES = ["Solution provided", "Workaround provided", "Resolved by change", "No resolution provided"]
SCHEMA = {
    "type": "object", "additionalProperties": False,
    "properties": {
        "short_description": {"type": "string"},
        "priority": {"type": "string", "enum": ["1 - Critical", "2 - High", "3 - Moderate", "4 - Low"]},
        "category": {"type": "string", "enum": ["Database", "Software", "Network", "Hardware"]},
        "cmdb_ci": {"type": "string"},
        "assignment_group": {"type": "string"},
        "assigned_to": {"type": "string"},
        "resolved_by": {"type": "string"},
        "resolved_at": {"type": "string"},
        "close_code": {"type": "string", "enum": CLOSE_CODES},
        "close_notes": {"type": "string"},
        "problem_raised": {"type": "boolean"},
        "problem_short_description": {"type": "string"},
        "caused_by_change": {"type": "boolean"},
    },
    "required": ["short_description", "priority", "category", "cmdb_ci", "assignment_group", "assigned_to",
                 "resolved_by", "resolved_at", "close_code", "close_notes", "problem_raised",
                 "problem_short_description", "caused_by_change"],
}

SYSTEM = """You write the ServiceNow incident record for a past incident, as the engineers closed it, from
that incident's own records: the monitoring episode that opened the ticket, the incident timeline and the
incident's chat channel. Use only what those records show. Never add a fact they do not contain, never
state a cause nobody in the records stated, and never judge how the team performed."""

TASK = """Fill in the ticket:
- short_description: the ticket's title as monitoring or the team would phrase it, at most 12 words.
- priority: from the impact the records show (customer-facing errors or failed payments: 1 or 2; no
  customer impact: 3 or 4).
- category, cmdb_ci (the configuration item the ticket is about, named as in the records),
  assignment_group (the team that resolved it, as the records name it, else the owning team of the CI if
  the records name it), assigned_to and resolved_by (people named in the chat; resolved_by is who
  declared it resolved or recovered).
- resolved_at: HH:MM:SS when someone declared it resolved or recovered.
- close_code, exactly one of:
    Solution provided: the records show the cause itself was fixed and nothing on it remains open;
    Workaround provided: the impact was removed but the cause remains open or may recur;
    Resolved by change: a change (a rollback or a deploy) removed the impact;
    No resolution provided: nobody remediated; it cleared on its own and the team watched.
- close_notes: what the resolving engineer writes on closing, 2 to 4 sentences, plain ticket style:
  what was observed, what was done (or that nothing was done), and the state it was left in, including any
  follow-up the records state (a vendor ticket, a planned follow-up with another team). Facts only from
  the records.
- problem_raised: true only if the records state a follow-up on the cause is still open; then
  problem_short_description says what, else "".
- caused_by_change: true only if the records show a recent change (a deploy) was rolled back to fix it.

THE MONITORING EPISODE:
{alert}

THE TIMELINE:
{timeline}

THE CHAT:
{chat}"""


def _at(base: datetime, hms: str) -> datetime:
    """A clock time on the incident's day; past midnight if it falls more than 12 hours before the alert."""
    h, m, s = (int(x) for x in (hms.split(":") + ["0"])[:3])
    t = base.replace(hour=h, minute=m, second=s)
    return t + timedelta(days=1) if (base - t) > timedelta(hours=12) else t


def ticket(inc: str) -> dict:
    d = ROOT / inc
    alert = json.loads((d / "alert.json").read_text())
    timeline = json.loads((d / "timeline.json").read_text())
    chat = [json.loads(x) for x in (d / "chat.jsonl").read_text().splitlines() if x.strip()]
    t = lambda xs: "\n".join(f"{x['at'][11:19]} {x.get('author', '')}{' (' + x['role'] + ')' if x.get('role') else ''}"  # noqa: E731
                             f"{': ' if x.get('author') else ''}{x['text']}" for x in xs)
    out = llm.json_call(SYSTEM, TASK.format(alert=json.dumps(alert, indent=1), timeline=t(timeline), chat=t(chat)),
                        SCHEMA, max_tokens=32000, effort="medium", model=MODEL, stream=True)
    n = int(inc.split("-")[1])
    opened = datetime.fromisoformat(alert["at"]) + timedelta(minutes=1)   # the episode opens the ticket
    resolved = _at(datetime.fromisoformat(alert["at"]), out.pop("resolved_at"))
    authors = {x["author"] for x in chat}
    for k in ("assigned_to", "resolved_by"):
        if out[k] not in authors:
            print(f"  {inc}: {k} '{out[k]}' is not a chat author", file=sys.stderr)
    problem = out.pop("problem_raised")
    psd = out.pop("problem_short_description")
    change = out.pop("caused_by_change")
    return {
        "number": f"INC00{10000 + n}", "state": "Closed", "opened_at": opened.isoformat(),
        "opened_by": "ITSI episode (Splunk Add-on for ServiceNow)",
        **{k: out[k] for k in ("short_description", "priority", "category", "cmdb_ci", "assignment_group",
                               "assigned_to", "resolved_by")},
        "resolved_at": resolved.isoformat(), "closed_at": (resolved + timedelta(days=3)).isoformat(),
        "close_code": out["close_code"], "close_notes": out["close_notes"],
        "problem_id": f"PRB00{40000 + n}" if problem else "", "problem_short_description": psd if problem else "",
        "caused_by": f"CHG00{30000 + n} (rolled back)" if change else "",
    }


def main(ids: list[str]) -> None:
    todo = ids or sorted(p.name for p in ROOT.iterdir() if p.is_dir() and not (p / "ticket.json").exists())
    for inc in todo:
        tk = ticket(inc)
        (ROOT / inc / "ticket.json").write_text(json.dumps(tk, indent=1) + "\n")
        print(f"{inc} {tk['number']} {tk['priority']} {tk['close_code']} | {tk['close_notes']}")


if __name__ == "__main__":
    main(sys.argv[1:])
