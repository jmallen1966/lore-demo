"""explore_get_about: what Lore is, for the person who has just opened the panel and asks. Words only, no numbers
and nothing read from a store: the headline and the paragraph are the user's; the kinds of source and what each gives
are the same at every client. Counts, loads, which sources this lake holds and what waits on a person are other
tools' answers; this page is not a status page."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from ...shared.context import RequestContext
from ..registry import Operation

HEADLINE = "A living view of your estate, from your records and your people's knowledge."
PARAGRAPH = ("Lore joins the records your company already keeps, the system list, monitoring, paging, chat and the "
             "wiki, into one picture of the estate, and keeps it current as the sources change. It also captures what "
             "only people know: what was tried, what held, what to check first, written down from each incident and "
             "kept with the system it belongs to. People ask it in their own words; so can other systems. Anything "
             "that would change what Lore knows is proposed by the assistant and decided by a person.")
KINDS = [("System inventory", "systems, services and who owns them"),
         ("Service catalogue", "services as their teams declare them, with owners and dependencies"),
         ("Infrastructure as code", "what is deployed, where, and how it is wired together"),
         ("Monitoring", "alerts and what they measure"),
         ("Paging", "who was paged, and when"),
         ("Chat", "the conversation during an incident"),
         ("Wiki", "runbooks and post-mortems"),
         ("People system", "people, their managers and organisations")]
SOURCES_NOTE = "Taken as they are. Lore reads them; it never writes back."
HOLDS = [("Systems and services", "what runs, what it depends on, and what breaks if it fails"),
         ("Teams and people", "who owns what, and whether a person has confirmed it"),
         ("Incidents", "the records from every source, and what happened step by step"),
         ("Runbooks", "what to do when a known problem fires"),
         ("Lessons", "what people learned from each incident, kept with the system it belongs to")]
HOLDS_NOTE = "One picture: what depends on what, who looks after it, what happened, what was learned."
DELIVERS = ["Answers in plain words, to people and to other systems: what runs, who owns it, how it connects.",
            "The blast radius: what depends on a service, and what breaks if it fails.",
            "Every incident replayed step by step from its records, with what was tried and what held it back.",
            "Runbooks that stay true, corrected by what each incident taught, kept with the system they belong to.",
            "One picture across your sources, kept current, with every change decided by a person."]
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
    sources_note: str
    holds: list[Holding]
    holds_note: str
    delivers: list[str]     # what a person gets from Lore, one line each
    decides: str
    decides_note: str


def get_about():
    def run(ctx: RequestContext, inp: AboutIn) -> AboutOut:
        return AboutOut(
            headline=HEADLINE, paragraph=PARAGRAPH,
            kinds=[Kind(kind=k, gives=g) for k, g in KINDS], sources_note=SOURCES_NOTE,
            holds=[Holding(what=w, detail=d) for w, d in HOLDS], holds_note=HOLDS_NOTE,
            delivers=list(DELIVERS), decides=DECIDES, decides_note=DECIDES_NOTE)
    return run


def explore_get_about() -> Operation:
    return Operation(
        name="explore_get_about",
        version=1,
        group="Explore",
        loading="core",
        description=("What Lore is, in plain words: the headline and a paragraph, the kinds of source it reads and "
                     "what each gives, what it holds, what it delivers, and who decides. Words only, no numbers. For when someone asks what Lore is, what it is for, what "
                     "it can do, or for help getting started. Not for a question about a particular thing, a "
                     "source's contents, a count, a load, what the workspace holds or the tools: search, the "
                     "profile, the count, the workspace read and the status answer those."),
        input_model=AboutIn,
        output_model=AboutOut,
        kind="read",
        risk_tier="direct",
        audit_event="about_read",
        display_hint="about",
        handler=get_about(),
    )
