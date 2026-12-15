"""explore_get_about: what Lore is, for the person who has just opened the panel and asks. Words only, no numbers:
the headline and the paragraph are the user's; the kinds of source and what each gives are the same at every client,
and the one line that varies, which sources this lake holds, is read from the lake. Counts, loads and what waits on a
person are other tools' answers; this page is not a status page."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from ...shared.context import RequestContext
from ..ports.objectstore import ObjectStore
from ..registry import Operation

HEADLINE = "A living view of your estate, from your records and your people's knowledge."
PARAGRAPH = ("Lore joins the records your company already keeps, the system list, monitoring, paging, chat and the "
             "wiki, into one picture of the estate, and keeps it current as the sources change. It also captures what "
             "only people know: what was tried, what held, what to check first, written down from each incident and "
             "kept with the system it belongs to. People ask it in their own words; so can other systems. Anything "
             "that would change what Lore knows is proposed by the assistant and decided by a person.")
KINDS = [("System inventory", "systems, services and who owns them", ("servicenow", "backstage")),
         ("Monitoring", "alerts and what they measure", ("itsi", "splunk", "datadog")),
         ("Paging", "who was paged, and when", ("pagerduty", "opsgenie")),
         ("Chat", "the conversation during an incident", ("slack", "teams")),
         ("Wiki", "runbooks and post-mortems", ("confluence",)),
         ("People system", "people, their managers and organisations", ("workday",))]
NAMES = {"servicenow": "ServiceNow", "backstage": "Backstage", "itsi": "Splunk ITSI", "splunk": "Splunk",
         "datadog": "Datadog", "pagerduty": "PagerDuty", "opsgenie": "Opsgenie", "slack": "Slack", "teams": "Teams",
         "confluence": "Confluence", "workday": "Workday"}
SOURCES_NOTE = "Taken as they are. Lore reads them; it never writes back."
HOLDS = [("Systems and services", "what runs, what it depends on, and what breaks if it fails"),
         ("Teams and people", "who owns what, and whether a person has confirmed it"),
         ("Incidents", "the records from every source, and what happened step by step"),
         ("Runbooks", "what to do when a known problem fires"),
         ("Lessons", "what people learned from each incident, kept with the system it belongs to")]
HOLDS_NOTE = "One picture: what depends on what, who looks after it, what happened, what was learned."
ASKS = ["What depends on the payments service, and what breaks if it goes down?",
        "Who owns the order database, and has anyone confirmed that?",
        "What happened in INC0010002, and what did the runbook say to do?",
        "What is still open from last week?",
        "How do I load a new source?"]
ASKS_NOTE = "Ask in your own words. The answer appears here; the chat says what you are looking at."
DECIDES = "The assistant finds and proposes. A person decides, with a button."
DECIDES_NOTE = "Nothing Lore knows changes until someone says yes."


class AboutIn(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Kind(BaseModel):
    kind: str               # a kind of source, the same at every client
    gives: str              # what it gives Lore, in plain nouns


class Holding(BaseModel):
    what: str               # the noun, plural
    detail: str             # one line on what that gives a person


class AboutOut(BaseModel):
    headline: str
    paragraph: str
    kinds: list[Kind]
    here: list[str]         # the sources this lake holds, by their plain names
    sources_note: str
    holds: list[Holding]
    holds_note: str
    asks: list[str]
    asks_note: str
    decides: str
    decides_note: str


def _lake_sources(sources: ObjectStore) -> list[str]:
    seen: list[str] = []
    for o in sources.list(""):
        name = o.key.split("/", 1)[0]
        if name and name not in seen:
            seen.append(name)
    return seen


def get_about(sources: ObjectStore):
    def run(ctx: RequestContext, inp: AboutIn) -> AboutOut:
        return AboutOut(
            headline=HEADLINE, paragraph=PARAGRAPH,
            kinds=[Kind(kind=k, gives=g) for k, g, _ in KINDS],
            here=[NAMES.get(s, s) for s in _lake_sources(sources)], sources_note=SOURCES_NOTE,
            holds=[Holding(what=w, detail=d) for w, d in HOLDS], holds_note=HOLDS_NOTE,
            asks=list(ASKS), asks_note=ASKS_NOTE, decides=DECIDES, decides_note=DECIDES_NOTE)
    return run


def explore_get_about(sources: ObjectStore) -> Operation:
    return Operation(
        name="explore_get_about",
        version=1,
        group="Explore",
        loading="core",
        description=("What Lore is, in plain words: the headline and a paragraph, the kinds of source it reads and "
                     "what each gives, which sources this installation has, what it holds, five things to ask, and "
                     "who decides. Words only, no numbers. For when someone asks what Lore is, what it is for, what "
                     "it can do, or for help getting started. Not for a question about a particular thing, a "
                     "source's contents, a count, a load, what the workspace holds or the tools: search, the "
                     "profile, the count, the workspace read and the status answer those."),
        input_model=AboutIn,
        output_model=AboutOut,
        kind="read",
        risk_tier="direct",
        audit_event="about_read",
        display_hint="about",
        handler=get_about(sources),
    )
