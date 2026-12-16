"""Incidents: find one in the lake and bring its records together from every source. Two reads, nothing written;
reviewers and administrators see them. The first step toward replays and runbooks (architecture, section 23).

incident_list_tickets lists the ServiceNow incident tickets in the lake, newest first. incident_get_records takes
one ticket and follows the ids the records themselves carry: the ticket's correlation id names the ITSI episode,
its pagerduty_incident id names the PagerDuty incident, and the PagerDuty incident's conference bridge names the
Slack channel. Each of the four comes back found or missing, in one shape: who, when, a few facts, and a timeline
of entries (work notes and comments, notable events and activity, log entries, messages) paged by limit and offset.
Two more records come from the wiki: the runbook page for the incident's service as it stood when the ticket was
opened (its version history as the timeline, the page text as a fact, so a reader sees how old it was and what it
said), and the post-mortem written for the ticket, when the team wrote one. Both are found through the wiki's index
by label, each read by the file the index names, which the pull built from the page's number and title; a service
with no runbook page or an incident nobody reviewed is a missing record.

Every id read from a record is untrusted data: it is checked against the shape its system uses before it becomes a
key, and a link that is absent, malformed, or points at nothing in the lake is a missing record, not an error.
The lake's source area is read only; nothing here copies or writes."""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone

from pydantic import BaseModel, ConfigDict, Field

from ...shared.context import RequestContext
from ...shared.errors import OperationError
from ...shared.lake import Lake
from ..ports.objectstore import ObjectStore
from ..registry import NamedError, Operation, OutputBudget

# Where each kind of record is comes from the lake file (an incidents entry per dataset). Which entry holds the tickets,
# which the episodes and so on is this reader's own table for now, by the entry's source and dataset: the record
# mapping, when it comes, will put that on the entry too. An entry the file does not have reads as nothing there.
ROLES = {"tickets": ("servicenow", "incidents"), "episodes": ("itsi", "episodes"), "pages": ("pagerduty", "incidents"),
         "channels": ("slack", "channels"), "wiki": ("confluence", "pages")}


class Paths:
    """The prefix of each record kind in the lake, from the lake file; "" where the file lists no such dataset."""

    def __init__(self, lake: Lake):
        for role, (source, dataset) in ROLES.items():
            e = lake.find(source, dataset)
            setattr(self, role, e.prefix if e is not None and e.kind == "incidents" else "")

    tickets: str
    episodes: str
    pages: str
    channels: str
    wiki: str

# the shape each system's id takes; anything else is never used as a key
TICKET_ID = re.compile(r"^INC\d{7,10}$")
EPISODE_ID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
PAGE_ID = re.compile(r"^[A-Z0-9]{7,14}$")
CHANNEL_ID = re.compile(r"^[CG][A-Z0-9]{8,12}$")
WIKI_FILE = re.compile(r"^\d{6,12}-[a-z0-9-]{1,80}\.json$")   # the pull names a page by its number and title


class ListIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    limit: int = Field(default=50, ge=1, le=200, description="How many tickets to return, newest first; the total is reported.")
    offset: int = Field(default=0, ge=0, description="How many to skip, for the next page; the total is reported.")


class TicketRow(BaseModel):
    number: str
    opened_at: str
    resolved_at: str
    state: str
    priority: str
    short_description: str
    service: str                # the ticket's configuration item, by display name
    assignment_group: str
    replay: str = ""            # the replay's status (proposed, approved, rejected), or "" when none is written


class TicketsOut(BaseModel):
    total: int
    offset: int = 0
    tickets: list[TicketRow]


class RecordsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    number: str = Field(description="The ServiceNow incident number, as listed by incident_list_tickets, such as INC0010005.")
    limit: int = Field(default=50, ge=1, le=500, description="How many timeline entries to return per record.")
    offset: int = Field(default=0, ge=0, description="How many timeline entries to skip per record, for the next page.")


class Fact(BaseModel):
    name: str
    value: str


class Entry(BaseModel):
    at: str
    by: str
    text: str


class Record(BaseModel):
    source: str                 # servicenow, itsi, pagerduty, slack, runbook, postmortem
    found: bool
    note: str                   # when not found: why (no link, malformed id, not in the lake)
    key: str                    # the lake key read, "" when nothing was
    id: str
    title: str
    status: str
    started: str
    ended: str
    people: list[str]
    facts: list[Fact]
    entries: list[Entry]        # the page of the timeline asked for
    entries_total: int


class RecordsOut(BaseModel):
    number: str
    missing: list[str]          # the sources with no record found
    records: list[Record]       # ticket, episode, page, channel, runbook, post-mortem, in that order


def _read(store: ObjectStore, key: str) -> dict | None:
    body = store.get(key)
    if body is None:
        return None
    try:
        data = json.loads(body)
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def _s(value) -> str:
    return value if isinstance(value, str) else ("" if value is None else str(value))


def _row(t: dict) -> TicketRow:
    ci = t.get("cmdb_ci")
    return TicketRow(number=_s(t.get("number")), opened_at=_s(t.get("opened_at")), resolved_at=_s(t.get("resolved_at")),
                     state=_s(t.get("state")), priority=_s(t.get("priority")),
                     short_description=_s(t.get("short_description")),
                     service=_s(ci.get("display_value")) if isinstance(ci, dict) else _s(ci),
                     assignment_group=_s(t.get("assignment_group")))


def list_tickets(sources: ObjectStore, lake: Lake, workspace: ObjectStore | None = None):
    at = Paths(lake)

    def run(ctx: RequestContext, inp: ListIn) -> TicketsOut:
        from . import replays
        status = replays.statuses(workspace) if workspace is not None else {}
        rows = []
        for info in (sources.list(at.tickets) if at.tickets else []):
            t = _read(sources, info.key)
            if t is not None:
                rows.append(_row(t).model_copy(update={"replay": status.get(_s(t.get("number")), "")}))
        rows.sort(key=lambda r: r.opened_at, reverse=True)
        return TicketsOut(total=len(rows), offset=inp.offset, tickets=rows[inp.offset:inp.offset + inp.limit])
    return run


def _missing(source: str, note: str) -> Record:
    return Record(source=source, found=False, note=note, key="", id="", title="", status="", started="", ended="",
                  people=[], facts=[], entries=[], entries_total=0)


def _found(source: str, key: str, id: str, title: str, status: str, started: str, ended: str, people: list[str],
           facts: list[tuple[str, str]], entries: list[Entry], inp: RecordsIn) -> Record:
    entries.sort(key=lambda e: e.at)
    return Record(source=source, found=True, note="", key=key, id=id, title=title, status=status, started=started,
                  ended=ended, people=[p for p in dict.fromkeys(people) if p],
                  facts=[Fact(name=n, value=v) for n, v in facts if v],
                  entries=entries[inp.offset:inp.offset + inp.limit], entries_total=len(entries))


def _follow(sources: ObjectStore, source: str, prefix: str, shape: re.Pattern, id) -> tuple[Record | None, dict | None]:
    """The record an id names, or the missing record saying why not."""
    if not prefix:
        return _missing(source, "the lake file lists no dataset of these records"), None
    if not id:
        return _missing(source, "the record before it carries no link"), None
    if not isinstance(id, str) or not shape.match(id):
        return _missing(source, "the link's id is not in the shape this system uses"), None
    data = _read(sources, prefix + id + ".json")
    if data is None:
        return _missing(source, f"{id} is not in the lake"), None
    return None, data


def _ticket(key: str, t: dict, inp: RecordsIn) -> Record:
    entries = [Entry(at=_s(n.get("at")), by=_s(n.get("by")), text=_s(n.get("text")))
               for n in list(t.get("work_notes") or []) + list(t.get("comments") or []) if isinstance(n, dict)]
    entries += [Entry(at=_s(a.get("at")), by=_s(a.get("by")), text=f"{_s(a.get('field'))}: {_s(a.get('to'))}".strip(": "))
                for a in t.get("activity") or [] if isinstance(a, dict)]
    ci = t.get("cmdb_ci")
    service = _s(ci.get("display_value")) if isinstance(ci, dict) else _s(ci)
    facts = [("priority", _s(t.get("priority"))), ("service", service), ("assignment group", _s(t.get("assignment_group"))),
             ("category", _s(t.get("category"))), ("close code", _s(t.get("close_code"))),
             ("problem", _s(t.get("problem_id"))), ("caused by", _s(t.get("caused_by"))),
             ("close notes", _s(t.get("close_notes")))]
    return _found("servicenow", key, _s(t.get("number")), _s(t.get("short_description")), _s(t.get("state")),
                  _s(t.get("opened_at")), _s(t.get("resolved_at")),
                  [_s(t.get("assigned_to")), _s(t.get("resolved_by"))], facts, entries, inp)


def _episode(key: str, e: dict, inp: RecordsIn) -> Record:
    entries = [Entry(at=_s(n.get("time")), by=_s(n.get("source")), text=_s(n.get("title")))
               for n in e.get("notable_events") or [] if isinstance(n, dict)]
    entries += [Entry(at=_s(a.get("time")), by=_s(a.get("by")), text=f"{_s(a.get('action'))}: {_s(a.get('detail'))}".strip(": "))
                for a in e.get("activity") or [] if isinstance(a, dict)]
    kpis = sorted({_s(n.get("kpi_title")) for n in e.get("notable_events") or [] if isinstance(n, dict)} - {""})
    facts = [("severity", _s(e.get("severity"))), ("service", _s(e.get("service"))),
             ("entities", ", ".join(_s(x) for x in e.get("entities") or [])), ("kpis", ", ".join(kpis)),
             ("events", _s(e.get("event_count"))), ("policy", _s(e.get("aggregation_policy")))]
    return _found("itsi", key, _s(e.get("episode_id")), _s(e.get("title")), _s(e.get("status")),
                  _s(e.get("first_event_time")), _s(e.get("last_event_time")), [], facts, entries, inp)


def _summary(value) -> str:
    return _s(value.get("summary")) if isinstance(value, dict) else _s(value)


def _page(key: str, p: dict, inp: RecordsIn) -> Record:
    entries = [Entry(at=_s(l.get("created_at")), by=_summary(l.get("agent")), text=_s(l.get("summary")))
               for l in p.get("log_entries") or [] if isinstance(l, dict)]
    people = [_summary(a.get("assignee")) for a in p.get("assignments") or [] if isinstance(a, dict)]
    facts = [("urgency", _s(p.get("urgency"))), ("priority", _summary(p.get("priority"))),
             ("service", _summary(p.get("service"))), ("escalation policy", _summary(p.get("escalation_policy"))),
             ("number", _s(p.get("incident_number")))]
    return _found("pagerduty", key, _s(p.get("id")), _s(p.get("title")), _s(p.get("status")),
                  _s(p.get("created_at")), _s(p.get("resolved_at")), people, facts, entries, inp)


def _when(ts) -> str:
    try:
        return datetime.fromtimestamp(float(ts), tz=timezone.utc).isoformat(timespec="seconds")
    except (TypeError, ValueError):
        return _s(ts)


def _channel(key: str, c: dict, inp: RecordsIn) -> Record:
    channel = c.get("channel") if isinstance(c.get("channel"), dict) else {}
    names = {_s(u.get("id")): _s(u.get("real_name") or u.get("name")) for u in c.get("users") or [] if isinstance(u, dict)}
    names.update({_s(b.get("id")): _s(b.get("name")) for b in c.get("bots") or [] if isinstance(b, dict)})
    entries = []
    for m in c.get("messages") or []:
        if not isinstance(m, dict) or m.get("subtype") == "channel_join":
            continue
        by = names.get(_s(m.get("user"))) or _s(m.get("username")) or names.get(_s(m.get("bot_id"))) or _s(m.get("user"))
        entries.append(Entry(at=_when(m.get("ts")), by=by, text=_s(m.get("text"))))
    people = [names[u] for u in channel.get("members") or [] if isinstance(u, str) and u in names and not u.startswith("B")]
    topic = channel.get("topic") if isinstance(channel.get("topic"), dict) else {}
    purpose = channel.get("purpose") if isinstance(channel.get("purpose"), dict) else {}
    facts = [("topic", _s(topic.get("value"))), ("purpose", _s(purpose.get("value"))), ("messages", str(len(entries)))]
    return _found("slack", key, _s(channel.get("id")), "#" + _s(channel.get("name")), "",
                  entries[0].at if entries else _when(channel.get("created")), entries[-1].at if entries else "",
                  people, facts, entries, inp)


def _pages(sources: ObjectStore, prefix: str) -> list[tuple[str, dict]]:
    """The wiki's pages as the pull left them: (key, page) for each file in the shape the pull writes, with labels."""
    if not prefix:
        return []
    out = []
    for info in sources.list(prefix):
        file = info.key[len(prefix):]
        if not WIKI_FILE.match(file):
            continue                                # not a page file; never read
        page = _read(sources, info.key)
        if page is not None and isinstance(page.get("labels"), list):
            out.append((info.key, page))
    return out


def _labels(page: dict) -> set[str]:
    return {_s(x).lower() for x in page.get("labels") or []}


def _versions(page: dict) -> list[dict]:
    history = page.get("history") if isinstance(page.get("history"), dict) else {}
    vs = [v for v in history.get("versions") or [] if isinstance(v, dict)]
    return sorted(vs, key=lambda v: _s(v.get("when")))


def _editor(v: dict) -> str:
    by = v.get("by")
    return _s(by.get("displayName")) if isinstance(by, dict) else _s(by)


def _age(when: str, at: str) -> str:
    try:
        days = (datetime.fromisoformat(at) - datetime.fromisoformat(when)).days
    except ValueError:
        return ""
    return f"{days} days" if days < 60 else f"{days // 30} months"


def _runbook(key: str, page: dict, opened: str, inp: RecordsIn) -> Record:
    """The runbook as it stood when the ticket was opened: the last version edited before then."""
    vs = _versions(page)
    then = [v for v in vs if _s(v.get("when")) <= opened] or vs[:1]
    v = then[-1] if then else {}
    entries = [Entry(at=_s(x.get("when")), by=_editor(x), text=f"v{_s(x.get('number'))}: {_s(x.get('message'))}".rstrip(": "))
               for x in vs]
    space = page.get("space") if isinstance(page.get("space"), dict) else {}
    facts = [("version at the time", f"v{_s(v.get('number'))}" if v else ""), ("edited", _s(v.get("when"))[:10]),
             ("edited by", _editor(v) if v else ""), ("age at the incident", _age(_s(v.get("when")), opened) if v else ""),
             ("space", _s(space.get("key"))), ("labels", ", ".join(_s(x) for x in page.get("labels") or [])),
             ("body", _s(v.get("body")))]
    return _found("runbook", key, _s(page.get("id")), _s(page.get("title")),
                  f"v{_s(v.get('number'))}, unchanged since {_s(v.get('when'))[:10]}" if v else "",
                  _s(v.get("when")), "", [_editor(x) for x in vs], facts, entries, inp)


def _postmortem(key: str, page: dict, inp: RecordsIn) -> Record:
    vs = _versions(page)
    labels = [_s(x) for x in page.get("labels") or []]
    status = next((x for x in labels if x in ("draft", "final")), "")
    entries = [Entry(at=_s(x.get("when")), by=_editor(x), text=_s(x.get("message"))) for x in vs]
    space = page.get("space") if isinstance(page.get("space"), dict) else {}
    body = page.get("body") if isinstance(page.get("body"), dict) else {}
    storage = body.get("storage") if isinstance(body.get("storage"), dict) else {}
    facts = [("status", status), ("space", _s(space.get("key"))), ("labels", ", ".join(labels)),
             ("body", _s(storage.get("value")))]
    return _found("postmortem", key, _s(page.get("id")), _s(page.get("title")), status,
                  _s(vs[0].get("when")) if vs else "", _s(vs[-1].get("when")) if len(vs) > 1 else "",
                  [_editor(x) for x in vs], facts, entries, inp)


def _knowledge(sources: ObjectStore, at: Paths, t: dict, e: dict | None, inp: RecordsIn) -> list[Record]:
    """The runbook for the incident's service and the post-mortem for the ticket, by the labels the pages carry."""
    pages = _pages(sources, at.wiki)
    names = set()
    ci = t.get("cmdb_ci")
    names.add((_s(ci.get("display_value")) if isinstance(ci, dict) else _s(ci)).lower())
    if e:
        names.add(_s(e.get("service")).lower())
        names.update(_s(x).lower() for x in e.get("entities") or [])
    names.discard("")
    run = next(((k, p) for k, p in pages if "runbook" in _labels(p) and names & _labels(p)), None)
    runbook = (_runbook(run[0], run[1], _s(t.get("opened_at")), inp) if run
               else _missing("runbook", "no runbook page names this incident's service" if at.wiki
                             else "the lake file lists no wiki pages"))
    number = _s(t.get("number")).lower()
    pm = next(((k, p) for k, p in pages if "postmortem" in _labels(p) and number in _labels(p)), None)
    postmortem = (_postmortem(pm[0], pm[1], inp) if pm
                  else _missing("postmortem", "nobody wrote a post-mortem for this ticket" if at.wiki
                                else "the lake file lists no wiki pages"))
    return [runbook, postmortem]


def ticket_key(lake: Lake, number: str) -> str:
    """The lake key of a ticket, or "" when the lake file lists no tickets."""
    at = Paths(lake)
    return at.tickets + number + ".json" if at.tickets else ""


def get_records(sources: ObjectStore, lake: Lake):
    at = Paths(lake)

    def run(ctx: RequestContext, inp: RecordsIn) -> RecordsOut:
        if not TICKET_ID.match(inp.number):
            raise OperationError("bad_number", f"{inp.number} is not a ServiceNow incident number; they look like INC0010005.")
        key = ticket_key(lake, inp.number)
        t = _read(sources, key) if key else None
        if t is None:
            raise OperationError("no_such_ticket", f"{inp.number} is not in the lake's incident tickets.")
        records = [_ticket(key, t, inp)]
        miss, e = _follow(sources, "itsi", at.episodes, EPISODE_ID, t.get("correlation_id"))
        records.append(miss or _episode(at.episodes + _s(e.get("episode_id")) + ".json", e, inp))
        pd_link = t.get("pagerduty_incident") if isinstance(t.get("pagerduty_incident"), dict) else {}
        miss, p = _follow(sources, "pagerduty", at.pages, PAGE_ID, pd_link.get("id"))
        records.append(miss or _page(at.pages + _s(p.get("id")) + ".json", p, inp))
        bridge = (p or {}).get("conference_bridge") if isinstance((p or {}).get("conference_bridge"), dict) else {}
        slack = bridge.get("slack_channel") if isinstance(bridge.get("slack_channel"), dict) else {}
        miss, c = _follow(sources, "slack", at.channels, CHANNEL_ID, slack.get("id"))
        records.append(miss or _channel(at.channels + _s(slack.get("id")) + ".json", c, inp))
        records += _knowledge(sources, at, t, e, inp)
        return RecordsOut(number=inp.number, missing=[r.source for r in records if not r.found], records=records)
    return run


# The tickets listing's description, written with the owner on 2026-12-16 to Anthropic's guidance for tool descriptions.
LIST_TICKETS_DESCRIPTION = """\
Lists the incident tickets, newest first. Returns tickets only; an incident's other records, from every source the lake names, come with incident_get_records for that ticket. Parameters: limit (1 to 200, default 50) and offset for the next page; the total is always reported.

Returns the total count and, for each ticket: number, opened time, resolved time, state and priority as the source records them, short description, service, assignment group, and replay status (proposed, approved or rejected, or blank if no replay has been written). A replay is one model run over the incident's records with the owner's prompt, written as a proposal that a person approves or rejects. Returns the newest 50 by default; use offset for more.

When to use:
- The user asks which incidents exist or which have been replayed.
- The user wants to choose an incident to replay. incident_create_replay takes the ticket number from this result.
- The user describes a problem and wants the matching incident. Match on short description and service in the result; page by offset if the first page has no match.
- The user asks for "incidents data" by name. Incidents are not loaded into the graph, so use this tool rather than explore_search_entities.

What it does not do: it does not return a ticket's full details or a replay's content. Use incident_get_records for the details and incident_get_replay for the replay.

In your reply, give the total and the first few tickets. If the user asked about replays, also say how many have one.

If the user asks about sources or data and it is unclear whether they mean inventory or incidents data, ask which before calling any tool. Incidents data is this tool; inventory data is explore_list_inventory."""


def operations(sources: ObjectStore, lake: Lake, workspace: ObjectStore | None = None) -> list[Operation]:
    return [
        Operation(
            name="incident_list_tickets",
        leads_to=('incident_get_records', 'incident_list_replays', 'incident_get_replay', 'incident_run_replay'),
            version=1,
            group="Incidents",
            description=(LIST_TICKETS_DESCRIPTION),
            input_model=ListIn,
            output_model=TicketsOut,
            output_budget=OutputBudget(limit=200),
            kind="read",
            risk_tier="direct",
            audit_event="tickets_read",
            display_hint="tickets",
            handler=list_tickets(sources, lake, workspace),
        ),
        Operation(
            name="incident_get_records",
        leads_to=('incident_run_replay', 'incident_get_replay'),
            version=1,
            group="Incidents",
            description=("Returns one incident's records from every source, following the ids the records carry: the "
                         "ServiceNow ticket, the ITSI episode it was raised from, the PagerDuty incident, and the "
                         "Slack channel the response ran in, then the runbook page for its service as it stood when "
                         "the ticket was opened, with its version history and age, and the post-mortem written for it;"
                         " each found or missing with why, and each with who, when, a few facts and its timeline of "
                         "entries paged by limit and offset. Use when the user names or picks an incident and wants to"
                         " know what happened, what the runbook said, whether it was followed, or what the review "
                         "found: answer from the records, name a source whose record is missing, and where the "
                         "runbook, the post-mortem and the channel disagree, say so plainly. For what happened step by"
                         " step, the replay is the better read when one exists."),
            input_model=RecordsIn,
            output_model=RecordsOut,
            output_budget=OutputBudget(limit=500),
            kind="read",
            risk_tier="direct",
            audit_event="incident_read",
            display_hint="incident",
            errors=(NamedError("bad_number", "Not a ServiceNow incident number."),
                    NamedError("no_such_ticket", "No incident ticket with that number is in the lake.")),
            handler=get_records(sources, lake),
        ),
    ]
