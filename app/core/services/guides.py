"""explore_get_guide: the steps of one of Lore's processes, or the list of processes (app/core/guides)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from ...shared.context import RequestContext
from ..guides import GUIDES, Guide
from ..registry import Operation

Process = Literal["", "ingest", "replay an incident", "reset the demo"]


class GetGuideIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    process: Process = Field(default="", description="The process whose steps to read: ingest (mapping a dataset and "
                                                     "loading it), replay an incident, or reset the demo. Blank lists the "
                                                     "processes with when each applies.")


class GuideSummary(BaseModel):
    process: str
    when: str


class GetGuideOut(BaseModel):
    processes: list[GuideSummary]   # every guide, so the user or the model can see what Lore walks them through
    guide: Guide | None = None      # the one asked for, or null when none was named
    leads_to: list[str] = []        # the tools the returned guide's steps name, so the loop puts them in the model's
                                    # hands by reference (section 16); which ones depends on the process asked for,
                                    # so the result carries them where a tool's static leads_to cannot


def get_guide(ctx: RequestContext, inp: GetGuideIn) -> GetGuideOut:
    guide = GUIDES.get(inp.process) if inp.process else None
    return GetGuideOut(processes=[GuideSummary(process=g.process, when=g.when) for g in GUIDES.values()], guide=guide,
                       leads_to=list(dict.fromkeys(st.tool for st in guide.steps if st.tool)) if guide else [])


def explore_get_guide() -> Operation:
    return Operation(
        name="explore_get_guide",
        version=1,
        group="Explore",
        loading="core",
        description=("The steps of one of Lore's processes, in order: for each, the tool to call or the person who "
                     "acts, what the step is for, the condition on taking it, and where to stop because a person "
                     "decides. Read it before starting a process the user asks for, such as mapping or loading a source, "
                     "replaying an incident or resetting the demo, so the steps run in the order the design needs "
                     "and stop where a person's act is required; then follow the steps not yet done. With no "
                     "process named it lists the processes with when each applies, which answers how to do "
                     "something in Lore."),
        input_model=GetGuideIn,
        output_model=GetGuideOut,
        kind="read",
        risk_tier="direct",
        audit_event="guide_read",
        display_hint="guide",
        handler=get_guide,
    )
