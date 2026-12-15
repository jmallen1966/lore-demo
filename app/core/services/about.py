"""explore_get_about: what Lore is, for the person who has just opened the panel and asks. The headline and the
paragraph are the user's words; the numbers are live, so the page says what Lore holds right now, not in general.
The sources are the lake's, each with its newest load; the proposals waiting are the person's own pending actions
and the match proposals nobody has decided. The status tool keeps the tool list for whoever asks about tools."""
from __future__ import annotations

from datetime import datetime, timezone

from pydantic import BaseModel, ConfigDict

from ...shared.context import RequestContext
from ..dispatcher.pending import PendingActions
from ..ports.graph import GraphStore, Scope
from ..ports.objectstore import ObjectStore
from ..registry import Operation

HEADLINE = "A living view of your estate, from your records and your people's knowledge."
PARAGRAPH = ("Lore joins the records your company already keeps, the system list, monitoring, paging, chat and the "
             "wiki, into one picture of the estate, and keeps it current as the sources change. It also captures what "
             "only people know: what was tried, what held, what to check first, written down from each incident and "
             "kept with the system it belongs to. People ask it in their own words; so can other systems. Anything "
             "that would change what Lore knows is proposed by the assistant and decided by a person.")
ASKS = ["What depends on the payments service, and what breaks if it goes down?",
        "Who owns the order database, and has anyone confirmed that?",
        "What happened in INC0010002, and what did the runbook say to do?",
        "What is still open from last week?",
        "How do I load a new source?"]
DECIDES = "The assistant finds and proposes. A person decides, with a button."
DECIDES_NOTE = "Nothing Lore knows changes until someone says yes."
GIVES = {"servicenow": "systems, services, owners; incidents", "itsi": "alerts and what they measure",
         "pagerduty": "who was paged, when", "slack": "incident chat", "confluence": "runbooks, post-mortems",
         "workday": "people, their managers and organisations"}


class AboutIn(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Source(BaseModel):
    name: str
    gives: str              # what it gives Lore, in plain nouns
    loaded: str             # the newest load's UTC time, or blank when nothing of it has reached the graph


class Holding(BaseModel):
    count: int
    what: str               # the noun, plural: systems and services; teams and people; incidents; runbooks; lessons
    detail: str             # one line of depth: from how many sources, how many confirmed, how many replayed


class AboutOut(BaseModel):
    headline: str
    paragraph: str
    as_of: str              # when this was read, UTC
    last_load: str          # the newest load across every source, or blank
    sources: list[Source]
    holds: list[Holding]
    asks: list[str]
    decides: str
    decides_note: str
    waiting: int            # proposals waiting on this person: their pending actions and the undecided matches


def _loads(workspace: ObjectStore) -> dict[str, str]:
    """Each source's newest run id, which is the UTC time the run started."""
    newest: dict[str, str] = {}
    for o in workspace.list("loads/"):
        parts = o.key.split("/")
        if o.key.endswith("/run.json") and len(parts) == 5:
            newest[parts[1]] = max(newest.get(parts[1], ""), parts[3])
    return newest


def _lake_sources(sources: ObjectStore) -> list[str]:
    seen: list[str] = []
    for o in sources.list(""):
        name = o.key.split("/", 1)[0]
        if name and name not in seen:
            seen.append(name)
    return seen


def get_about(sources: ObjectStore, workspace: ObjectStore, graph: GraphStore, pending: PendingActions | None):
    def run(ctx: RequestContext, inp: AboutIn) -> AboutOut:
        from . import replays
        from .review import _all as proposals
        from .work import _confirmations
        scope = Scope(ctx.client_id, ctx.scope)
        tally = graph.tally(scope)
        count = {t: sum(x.kinds.values()) for t, x in tally.items()}
        loads = _loads(workspace)
        confirmed = len(_confirmations(workspace))
        tickets = sum(1 for o in sources.list("servicenow/incidents/") if o.key.endswith(".json"))
        replayed = len(replays.statuses(workspace))
        services = tally.get("Service")
        holds = [
            Holding(count=count.get("Service", 0), what="systems and services",
                    detail=f"from {len(services.sources)} sources" if services and services.sources else "none loaded yet"),
            Holding(count=count.get("Contact", 0), what="teams and people",
                    detail=f"{confirmed} confirmed by a person" if confirmed else "none confirmed yet"),
            Holding(count=tickets, what="incidents",
                    detail=f"{replayed} replayed step by step" if replayed else "none replayed yet"),
            Holding(count=count.get("Trigger", 0), what="runbooks", detail="generic, one per problem"),
            Holding(count=(tally["Knowledge"].kinds.get("lesson", 0) if "Knowledge" in tally else 0), what="lessons",
                    detail="captured from incidents"),
        ]
        waiting = sum(1 for p in proposals(workspace) if p.status == "proposed")
        if pending is not None:
            waiting += len(pending.mine(ctx.user_id))
        return AboutOut(
            headline=HEADLINE, paragraph=PARAGRAPH,
            as_of=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), last_load=max(loads.values(), default=""),
            sources=[Source(name=s, gives=GIVES.get(s, "records"), loaded=loads.get(s, "")) for s in _lake_sources(sources)],
            holds=holds, asks=list(ASKS), decides=DECIDES, decides_note=DECIDES_NOTE, waiting=waiting)
    return run


def explore_get_about(sources: ObjectStore, workspace: ObjectStore, graph: GraphStore,
                      pending: PendingActions | None = None) -> Operation:
    return Operation(
        name="explore_get_about",
        version=1,
        group="Explore",
        loading="core",
        description=("What Lore is, in plain words, with what it holds right now: the headline and a paragraph, the "
                     "sources with their last load, counts of systems, people, incidents, runbooks and lessons, five "
                     "things to ask, and how many proposals wait on the person. For when someone asks what Lore is, "
                     "what it is for, what it can do, or for help getting started. Not for a question about a "
                     "particular thing, a source's contents, what the workspace holds or the tools: search, the "
                     "profile, the workspace read and the status answer those."),
        input_model=AboutIn,
        output_model=AboutOut,
        kind="read",
        risk_tier="direct",
        audit_event="about_read",
        display_hint="about",
        handler=get_about(sources, workspace, graph, pending),
    )
