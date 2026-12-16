"""explore_get_guide: one page of Lore's manual, or the list of pages (app/core/guides)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from ...shared.context import RequestContext
from ..guides import GUIDES, Guide
from ..registry import Operation

Process = Literal["", "getting started", "load a source", "map a dataset", "ask about the estate", "judge matches",
                  "confirm and correct", "incidents and replays", "reset"]


class GetGuideIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    process: Process = Field(default="", description="The page to read: getting started, load a source, map a dataset, ask about "
                                                     "the estate, judge matches, confirm and correct, incidents and "
                                                     "replays, or reset. Blank lists the pages with when each applies.")


class GuideSummary(BaseModel):
    process: str
    title: str
    when: str


class GetGuideOut(BaseModel):
    processes: list[GuideSummary]   # every page, so the user or the model can see what the manual covers
    guide: Guide | None = None      # the one asked for, or null when none was named
    leads_to: list[str] = []        # the tools the returned page's steps name, so the loop puts them in the model's
                                    # hands by reference (section 16); which ones depends on the page asked for,
                                    # so the result carries them where a tool's static leads_to cannot


def get_guide(ctx: RequestContext, inp: GetGuideIn) -> GetGuideOut:
    guide = GUIDES.get(inp.process) if inp.process else None
    return GetGuideOut(processes=[GuideSummary(process=g.process, title=g.title, when=g.when) for g in GUIDES.values()],
                       guide=guide, leads_to=list(dict.fromkeys(st.tool for st in guide.steps if st.tool)) if guide else [])


def explore_get_guide() -> Operation:
    return Operation(
        name="explore_get_guide",
        version=1,
        group="Explore",
        loading="core",
        description=("One page of Lore's manual, or the list of pages. A page has two parts. The person's: what the "
                     "job is, what it needs, the ways to do it, and the steps as what the person "
                     "does and what the assistant does. The assistant's: the tools in order, each with the condition on "
                     "taking it and where to stop because a person decides. Read the page before starting a job the "
                     "user asks for, such as loading or mapping a source, judging matches, confirming or correcting the "
                     "graph, replaying an incident or resetting, so the steps run in the order the design needs and "
                     "stop where a person's act is required; then follow the steps not yet done. With no page named it "
                     "lists the pages with when each applies, which answers how to do something in Lore; who may do "
                     "what and where a decision is made is the page named getting started."),
        input_model=GetGuideIn,
        output_model=GetGuideOut,
        kind="read",
        risk_tier="direct",
        audit_event="guide_read",
        display_hint="guide",
        handler=get_guide,
    )
