"""Replays: what happened in an incident, step by step, written by a model from the incident's records and decided
by a person (architecture, section 23). The model call is not here: a job in the assistant service fetches the
records as text through incident_get_texts, runs the owner's replay prompt once, and files the result through
incident_create_replay. Both are panel-exposed: a model never sees them.

A replay references its sources, it never copies them. incident_get_texts gives each record as the lake holds it
with a manifest row: the key, the store's version of the object, its content hash, its size and the time it was
read; the replay keeps those rows, so a later reader can get the same bytes back and check them. The text the model
wrote is kept whole, as its own markdown file beside the record so a person browsing the lake can read it, and read
back as sections the canvas renders: the title and summary, the timeline table, what is still open, and the names
the records go by. A replay is a proposal: proposed until a reviewer approves or rejects it in the panel. Nothing
here reaches the graph. Records live under workspace/replays/<number>/<stamp>.json, the text at <stamp>.md.

Everything in a record, and everything the model wrote from it, is untrusted text: shown, never followed."""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timedelta, timezone

from pydantic import BaseModel, ConfigDict, Field

from ...shared.context import RequestContext
from ...shared.errors import OperationError
from ...shared.lake import Lake
from ..ports.objectstore import ObjectStore
from ..registry import NamedError, Operation, OutputBudget
from . import incidents

REPLAYS = "replays/"
STAMP = "%Y%m%dT%H%M%SZ"
SECTIONS = ("## Timeline", "## Still open", "## Referenced")


def _now() -> str:
    return datetime.now(timezone.utc).strftime(STAMP)


def _later_than(stamp: str) -> str:
    now = _now()
    if now > stamp:
        return now
    return (datetime.strptime(stamp, STAMP) + timedelta(seconds=1)).strftime(STAMP)


class NumberIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    number: str = Field(description="The ServiceNow incident number, like INC0010005.")


class SourceText(BaseModel):
    source: str
    key: str
    version_id: str             # the store's version of the object; "" when the store keeps none
    sha256: str
    size: int
    read_at: str
    text: str


class TextsOut(BaseModel):
    number: str
    sources: list[SourceText]


class ManifestRow(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: str
    key: str
    version_id: str = ""
    sha256: str
    size: int
    read_at: str


class CreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    number: str = Field(description="The ServiceNow incident number.")
    text: str = Field(min_length=1, description="The replay as the model wrote it: markdown in the prompt's four sections.")
    manifest: list[ManifestRow] = Field(description="One row per record the replay was written from.")
    model: str = Field(description="The model that wrote it.")
    prompt_sha256: str = Field(description="The hash of the prompt text it was written with.")


class Step(BaseModel):
    step: str
    time: str
    kind: str
    what: str


class Reference(BaseModel):
    type: str
    name: str
    id: str
    steps: str


class Replay(BaseModel):
    replay_id: str
    number: str
    status: str                 # proposed, approved or rejected
    created: str
    created_by: str             # the person the job acted for
    model: str
    prompt_sha256: str
    manifest: list[ManifestRow]
    title: str
    summary: str
    timeline: list[Step]
    still_open: list[str]
    referenced: list[Reference]
    decided_by: str = ""
    decided_at: str = ""


class RunIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    number: str = Field(default="", description="One incident's ServiceNow number, like INC0010005; blank with all.")
    all: bool = Field(default=False, description="Every incident ticket in the lake that has no replay yet; with rerun, every ticket.")
    rerun: bool = Field(default=False, description="Write a new replay even where one exists; the latest wins, the old stays in the history.")


class RunOut(BaseModel):
    request_id: str
    numbers: list[str]          # the incidents the job will replay, newest first
    count: int
    skipped: int                # tickets left out: already replayed and no rerun said, or past the cap
    note: str


RUN_CAP = 50
REQUESTS = "jobs/replays/"


class ReplayRow(BaseModel):
    number: str
    status: str
    created: str
    steps: int


class ReplaysOut(BaseModel):
    total: int
    offset: int = 0
    replays: list[ReplayRow]


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _table(block: str, width: int) -> list[list[str]]:
    rows = []
    for line in block.splitlines():
        if not line.lstrip().startswith("|"):
            continue
        cells = _cells(line)
        if len(cells) < width or set("".join(cells)) <= set("-: "):
            continue
        rows.append(cells[:width])
    return rows[1:] if rows else []          # the first row is the header


def parse(text: str) -> dict:
    """The replay's sections, as the prompt lays them out. Raises ValueError when a section is missing."""
    for name in SECTIONS:
        if name not in text:
            raise ValueError(f"no {name} section")
    head, rest = text.split("## Timeline", 1)
    timeline, rest = rest.split("## Still open", 1)
    still, referenced = rest.split("## Referenced", 1)
    lines = [ln.strip() for ln in head.strip().splitlines()]
    title = next((ln[2:].strip() for ln in lines if ln.startswith("# ")), "")
    summary = "\n".join(ln for ln in lines if ln and not ln.startswith("# "))
    return {
        "title": title, "summary": summary,
        "timeline": [Step(step=r[0], time=r[1], kind=r[2], what=r[3]) for r in _table(timeline, 4)],
        "still_open": [re.sub(r"^[-*]\s*", "", ln.strip()) for ln in still.strip().splitlines()
                       if ln.strip() and ln.strip() != "Nothing"],
        "referenced": [Reference(type=r[0], name=r[1], id=r[2], steps=r[3]) for r in _table(referenced, 4)],
    }


def _key(number: str, stamp: str) -> str:
    return f"{REPLAYS}{number}/{stamp}.json"


def _stamps(workspace: ObjectStore, number: str) -> list[str]:
    return sorted(i.key.rsplit("/", 1)[1][:-5] for i in workspace.list(f"{REPLAYS}{number}/") if i.key.endswith(".json"))


def _latest(workspace: ObjectStore, number: str) -> Replay | None:
    stamps = _stamps(workspace, number)
    if not stamps:
        return None
    raw = workspace.get(_key(number, stamps[-1]))
    return Replay.model_validate_json(raw) if raw else None


def statuses(workspace: ObjectStore) -> dict[str, str]:
    """Each replayed incident's latest status, for the tickets list."""
    out: dict[str, str] = {}
    for number in {i.key[len(REPLAYS):].split("/", 1)[0] for i in workspace.list(REPLAYS)}:
        r = _latest(workspace, number)
        if r is not None:
            out[number] = r.status
    return out


def _save(workspace: ObjectStore, r: Replay, text: str | None = None) -> Replay:
    if text is not None:
        workspace.put(f"{REPLAYS}{r.number}/{r.replay_id}.md", text.encode())
    workspace.put(_key(r.number, r.replay_id), json.dumps(r.model_dump()).encode())
    return r


def _has_ticket(sources: ObjectStore, lake: Lake, number: str) -> bool:
    key = incidents.ticket_key(lake, number)
    return bool(key) and sources.get(key) is not None


def _check_number(number: str) -> None:
    if not incidents.TICKET_ID.match(number):
        raise OperationError("bad_number", f"{number} is not a ServiceNow incident number; they look like INC0010005.")


def get_texts(sources: ObjectStore, lake: Lake):
    def run(ctx: RequestContext, inp: NumberIn) -> TextsOut:
        out = incidents.get_records(sources, lake)(ctx, incidents.RecordsIn(number=inp.number, limit=1))
        rows = []
        for r in out.records:
            if not (r.found and r.key):
                continue
            body = sources.get(r.key)
            info = sources.head(r.key)
            if body is None or info is None:
                continue
            rows.append(SourceText(source=r.source, key=r.key, version_id=info.version_id,
                                   sha256=hashlib.sha256(body).hexdigest(), size=len(body),
                                   read_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                   text=body.decode("utf-8", errors="replace")))
        return TextsOut(number=inp.number, sources=rows)
    return run


def create_replay(sources: ObjectStore, workspace: ObjectStore, lake: Lake):
    def run(ctx: RequestContext, inp: CreateIn) -> Replay:
        _check_number(inp.number)
        if not _has_ticket(sources, lake, inp.number):
            raise OperationError("no_such_ticket", f"{inp.number} is not in the lake's incident tickets.")
        try:
            parts = parse(inp.text)
        except ValueError as e:
            raise OperationError("bad_replay", f"The text is not a replay: {e}. It needs a title, a Timeline, "
                                               "Still open and Referenced.") from e
        if not parts["timeline"]:
            raise OperationError("bad_replay", "The text is not a replay: the Timeline table has no rows.")
        r = Replay(replay_id=_later_than(max(_stamps(workspace, inp.number), default="")), number=inp.number,
                   status="proposed", created=_now(), created_by=ctx.user_id, model=inp.model,
                   prompt_sha256=inp.prompt_sha256, manifest=inp.manifest, **parts)
        return _save(workspace, r, inp.text)
    return run


def get_replay(workspace: ObjectStore):
    def run(ctx: RequestContext, inp: NumberIn) -> Replay:
        _check_number(inp.number)
        r = _latest(workspace, inp.number)
        if r is None:
            raise OperationError("no_replay", f"No replay has been written for {inp.number} yet. A reviewer writes "
                                              "one with incident_run_replay.")
        return r
    return run


def list_replays(workspace: ObjectStore):
    def run(ctx: RequestContext, inp: incidents.ListIn) -> ReplaysOut:
        numbers = sorted({i.key[len(REPLAYS):].split("/", 1)[0] for i in workspace.list(REPLAYS)}, reverse=True)
        rows = []
        for n in numbers:
            r = _latest(workspace, n)
            if r is not None:
                rows.append(ReplayRow(number=n, status=r.status, created=r.created, steps=len(r.timeline)))
        return ReplaysOut(total=len(rows), offset=inp.offset, replays=rows[inp.offset:inp.offset + inp.limit])
    return run


def run_replay(sources: ObjectStore, workspace: ObjectStore, lake: Lake):
    """Records who asked for which replays; the assistant service, where the model lives, runs them."""
    def run(ctx: RequestContext, inp: RunIn) -> RunOut:
        if bool(inp.number) == inp.all:
            raise OperationError("invalid_input", "Name one incident number, or say all.")
        have = {i.key[len(REPLAYS):].split("/", 1)[0] for i in workspace.list(REPLAYS)}
        skipped = 0
        if inp.number:
            _check_number(inp.number)
            if not _has_ticket(sources, lake, inp.number):
                raise OperationError("no_such_ticket", f"{inp.number} is not in the lake's incident tickets.")
            if inp.number in have and not inp.rerun:
                raise OperationError("already_replayed", f"{inp.number} already has a replay. Say rerun to write a new one.")
            numbers = [inp.number]
        else:
            tickets = incidents.list_tickets(sources, lake)(ctx, incidents.ListIn(limit=200)).tickets
            numbers = [t.number for t in tickets if inp.rerun or t.number not in have]
            skipped = len(tickets) - len(numbers)
            if not numbers:
                raise OperationError("nothing_to_do", "Every incident ticket already has a replay. Say rerun to write them again.")
            if len(numbers) > RUN_CAP:
                skipped += len(numbers) - RUN_CAP
                numbers = numbers[:RUN_CAP]
        request_id = _later_than(max((i.key[len(REQUESTS):-5] for i in workspace.list(REQUESTS)), default=""))
        workspace.put(f"{REQUESTS}{request_id}.json", json.dumps({
            "request_id": request_id, "numbers": numbers, "rerun": inp.rerun, "requested_by": ctx.user_id,
            "requested_at": _now()}).encode())
        note = (f"{len(numbers)} to write" + (f", {skipped} left out" if skipped else "")
                + ". About a minute each, a few at a time; the tickets table's Replay column fills in as they land.")
        return RunOut(request_id=request_id, numbers=numbers, count=len(numbers), skipped=skipped, note=note)
    return run


def _decide(workspace: ObjectStore, status: str):
    def run(ctx: RequestContext, inp: NumberIn) -> Replay:
        _check_number(inp.number)
        r = _latest(workspace, inp.number)
        if r is None:
            raise OperationError("no_replay", f"No replay has been written for {inp.number} yet.")
        if r.status != "proposed":
            raise OperationError("already_decided", f"The replay of {inp.number} is {r.status}.")
        return _save(workspace, r.model_copy(update={"status": status, "decided_by": ctx.user_id, "decided_at": _now()}))
    return run


def operations(sources: ObjectStore, workspace: ObjectStore, lake: Lake) -> list[Operation]:
    number_errors = (NamedError("bad_number", "Not a ServiceNow incident number."),
                     NamedError("no_such_ticket", "No incident ticket with that number is in the lake."))
    return [
        Operation(
            name="incident_get_texts",
            version=1,
            group="Incidents",
            description=("For the replay job: one incident's records as the lake holds them, each as text with its "
                         "manifest row (key, version, hash, size, time read)."),
            input_model=NumberIn,
            output_model=TextsOut,
            kind="read",
            risk_tier="direct",
            audit_event="incident_texts_read",
            display_hint="",
            exposure="panel",
            errors=number_errors,
            handler=get_texts(sources, lake),
        ),
        Operation(
            name="incident_create_replay",
            version=1,
            group="Incidents",
            description=("For the replay job: files the replay a model wrote for one incident, with the manifest of "
                         "the records it read, as a proposal for a reviewer to decide."),
            input_model=CreateIn,
            output_model=Replay,
            kind="write",
            risk_tier="direct",
            audit_event="replay_created",
            display_hint="replay",
            exposure="panel",
            errors=number_errors + (NamedError("bad_replay", "The text does not have the replay's four sections."),),
            handler=create_replay(sources, workspace, lake),
        ),
        Operation(
            name="incident_get_replay",
            version=1,
            group="Incidents",
            description=("Returns the replay of one incident, the latest written: what happened step by step as a "
                         "numbered timeline (alerts, checks, actions, caveats, rules, calls, results), a summary, what"
                         " the records leave still open, and every name the records use, with its status (proposed, "
                         "approved or rejected), who it was written for and the manifest of the records it was written"
                         " from. Use when the user asks what happened in an incident, what was tried, what held an "
                         "action back, or what is still open; for the raw records use incident_get_records instead. "
                         "When the incident has no replay yet, say so and answer from the records."),
            input_model=NumberIn,
            output_model=Replay,
            kind="read",
            risk_tier="direct",
            audit_event="replay_read",
            display_hint="replay",
            errors=(NamedError("bad_number", "Not a ServiceNow incident number."),
                    NamedError("no_replay", "No replay has been written for that incident yet.")),
            handler=get_replay(workspace),
        ),
        Operation(
            name="incident_list_replays",
        leads_to=('incident_get_replay',),
            version=1,
            group="Incidents",
            description=("Returns which incidents have a replay, newest ticket first: number, status (proposed, "
                         "approved or rejected), when it was written and how many steps it has, with the total. Use "
                         "when the user asks which incidents have been replayed or reviewed."),
            input_model=incidents.ListIn,
            output_model=ReplaysOut,
            output_budget=OutputBudget(limit=200),
            kind="read",
            risk_tier="direct",
            audit_event="replays_listed",
            display_hint="",
            handler=list_replays(workspace),
        ),
        Operation(
            name="incident_run_replay",
            version=1,
            group="Incidents",
            description=("Starts writing the replay of one incident (number), a new one where it exists (rerun), or of"
                         " every incident that has none yet (all; with rerun, every incident, at most 50 a call). Use "
                         "when the user asks to replay, write up or redo an incident, or to replay them all. The model"
                         " runs in the background, about a minute per incident; answer with the count started and that"
                         " each replay lands on its ticket as it finishes."),
            input_model=RunIn,
            output_model=RunOut,
            kind="write",
            risk_tier="direct",
            audit_event="replay_run",
            display_hint="",
            errors=(NamedError("invalid_input", "Name one number or say all, not both."),
                    NamedError("bad_number", "Not a ServiceNow incident number."),
                    NamedError("no_such_ticket", "No incident ticket with that number is in the lake."),
                    NamedError("already_replayed", "That incident has a replay; say rerun for a new one."),
                    NamedError("nothing_to_do", "Every incident already has a replay; say rerun.")),
            handler=run_replay(sources, workspace, lake),
        ),
        Operation(
            name="incident_approve_replay",
            version=1,
            group="Incidents",
            description="A reviewer approves the incident's replay in the panel.",
            input_model=NumberIn,
            output_model=Replay,
            kind="write",
            risk_tier="direct",
            audit_event="replay_approved",
            display_hint="replay",
            exposure="panel",
            errors=(NamedError("no_replay", "No replay to decide."), NamedError("already_decided", "The replay is already decided.")),
            handler=_decide(workspace, "approved"),
        ),
        Operation(
            name="incident_reject_replay",
            version=1,
            group="Incidents",
            description="A reviewer rejects the incident's replay in the panel.",
            input_model=NumberIn,
            output_model=Replay,
            kind="write",
            risk_tier="direct",
            audit_event="replay_rejected",
            display_hint="replay",
            exposure="panel",
            errors=(NamedError("no_replay", "No replay to decide."), NamedError("already_decided", "The replay is already decided.")),
            handler=_decide(workspace, "rejected"),
        ),
    ]
