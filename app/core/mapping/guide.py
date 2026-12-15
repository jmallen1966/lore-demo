"""The onboarding procedure as ordered steps: which tool, when, and where a person acts. Lore's first procedure in
its own shape (a trigger, actions in order, conditions between them, stops where a person decides; architecture
section 23). A file today; a graph procedure when the schema carries Lore's own, with nothing here rewritten."""
from __future__ import annotations

from pydantic import BaseModel


class GuideStep(BaseModel):
    order: int
    tool: str
    does: str           # what the step is for, in a line
    when: str = ""      # the condition on taking it; blank means always
    stop: str = ""      # blank, or what the model stops for: a person's act, or a question to the user


class Guide(BaseModel):
    name: str
    steps: list[GuideStep]


ONBOARDING = Guide(name="Onboard a source", steps=[
    GuideStep(order=1, tool="mapping_list_sources",
              does="Find the source and dataset, its newest snapshot, and whether a template ships for it."),
    GuideStep(order=2, tool="mapping_get_source_profile",
              does="Learn what the dataset's files hold: tables, columns, kinds of value and the repeating values."),
    GuideStep(order=3, tool="explore_get_schema",
              does="Learn what the mapping may target: types, kinds, fields, relationships and their directions."),
    GuideStep(order=4, tool="mapping_get_source_template",
              does="Take the shipped mapping as the base, checked against this dataset's profile.",
              when="The sources listing marks a template for the dataset; never for one it does not."),
    GuideStep(order=5, tool="mapping_get_draft",
              does="Learn whether the dataset already has a mapping.",
              stop="When one exists: tell the user its status and version and ask whether to update it, saying that a "
                   "change to an active mapping means approving it again before the next run. Do not create another."),
    GuideStep(order=6, tool="mapping_create_draft",
              does="Save the first draft: the template kept whole, with this instance's own classes, values and columns.",
              when="The dataset has no mapping."),
    GuideStep(order=7, tool="mapping_update_draft",
              does="Fix the problems the checker reports, until it reports none. Notes need no change.",
              when="The draft has problems."),
    GuideStep(order=8, tool="mapping_preview_draft",
              does="Show what the mapping would produce: counts, samples, rejects and the trust rows.",
              stop="Approval is the person's act, made with the preview in front of them; the trust rows are their "
                   "choice there. Say so in a line and wait."),
    GuideStep(order=9, tool="ingest_run_load",
              does="Load the dataset into the graph; a batch for several datasets, a snapshot by name.",
              when="A person has approved the mapping and the user asks for the load."),
])
