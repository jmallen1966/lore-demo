"""Lore's own processes as guides: for each, what starts it, the steps in order, and what done looks like. A step is
a tool the model calls, or a person's act with no tool, and carries the condition on taking it and where to stop.

This is the procedure schema of architecture section 23 in miniature (a trigger, actions in order, NEXT with its
when and confirms, BY a role), held as data here so a guide can be loaded into the graph as a procedure when the
schema carries Lore's own, with nothing rewritten. The assistant reads a guide before starting a process the user
asks for; the canvas shows it as a checklist, so a newcomer can run the process from it."""
from __future__ import annotations

from pydantic import BaseModel


class Step(BaseModel):
    order: int
    does: str                 # what the step is for, in a line
    tool: str = ""            # the tool to call; blank for a person's act
    by: str = ""              # the role that acts: administrator, reviewer, editor, viewer; the model acts for them
    when: str = ""            # the condition on taking the step; blank means always
    stop: str = ""            # blank, or why the model stops here: a person's act, or a question the user answers


class Guide(BaseModel):
    process: str              # the name the tool is asked for
    when: str                 # what starts the process, in a line
    ends: str                 # what done looks like
    steps: list[Step]


ONBOARD = Guide(
    process="onboard a source", when="A dataset in the lake has no mapping yet, or its mapping needs a change.",
    ends="A mapping a person has approved, so a load can run.",
    steps=[
        Step(order=1, tool="mapping_list_sources", by="administrator",
             does="Find the source and dataset, its newest snapshot, and whether a template ships for it."),
        Step(order=2, tool="mapping_get_source_profile", by="administrator",
             does="Learn what the dataset's files hold: tables, columns, kinds of value and the repeating values."),
        Step(order=3, tool="explore_get_schema", by="administrator",
             does="Learn what the mapping may target: types, kinds, fields, relationships and their directions."),
        Step(order=4, tool="mapping_get_source_template", by="administrator",
             does="Take the shipped mapping as the base, checked against this dataset's profile.",
             when="The sources listing marks a template for the dataset."),
        Step(order=5, tool="mapping_get_draft", by="administrator",
             does="Learn whether the dataset already has a mapping.",
             stop="When one exists, tell the user its status and version and ask whether to update it, saying that "
                  "a change to an active mapping means approving it again before the next run. A dataset has one "
                  "mapping, so a second is never created."),
        Step(order=6, tool="mapping_create_draft", by="administrator",
             does="Save the first draft: the template kept whole, with this instance's own classes, values and columns; "
                  "with no template, the mapping written from the profile and the schema.",
             when="The dataset has no mapping."),
        Step(order=7, tool="mapping_update_draft", by="administrator",
             does="Fix the problems the checker reports, until it reports none. Notes need no change.",
             when="The draft has problems."),
        Step(order=8, tool="mapping_preview_draft", by="administrator",
             does="Show what the mapping would produce: counts, samples, rejects and the trust rows.",
             stop="Approval is the person's act, made with the preview in front of them; the trust rows are their "
                  "choice there. Say in a line that the preview is on the canvas for approval, and wait."),
        Step(order=9, tool="ingest_run_load", by="administrator",
             does="Load the dataset into the graph; a batch for several datasets, a snapshot by name.",
             when="A person has approved the mapping and the user asks for the load."),
    ])

REPLAY = Guide(
    process="replay an incident",
    when="A ticket has no replay, or its replay should be written again, or the user asks what happened step by step.",
    ends="A replay a reviewer has approved or rejected on the ticket's Replay tab.",
    steps=[
        Step(order=1, tool="incident_list_tickets", by="reviewer",
             does="Find the ticket, by its number or by the problem the user describes, and see whether it has a "
                  "replay and what its status is."),
        Step(order=2, tool="incident_get_replay", by="reviewer",
             does="Read the replay that exists and answer from it, so one is not written again by mistake.",
             when="The ticket has a replay and the user has not asked for a new one."),
        Step(order=3, tool="incident_run_replay", by="reviewer",
             does="Start the replay: one ticket, the same ticket again, or every ticket without one. Say how many "
                  "started and that each takes about a minute.",
             when="The ticket has no replay, or the user asks for it to be written again."),
        Step(order=4, tool="incident_get_replay", by="reviewer",
             does="Read the replay once it has landed and answer from it; before then, say it is still being written.",
             when="A replay was started and the user asks about it."),
        Step(order=5, by="reviewer",
             does="Approve or reject the replay on the ticket's Replay tab.",
             stop="Deciding is the reviewer's act in the panel; an approved replay is what lessons are drawn from. "
                  "Say in a line that the replay is on the canvas for their decision, and wait."),
    ])

RESET = Guide(
    process="reset the demo",
    when="The graph, the loads or the mapping work need emptying, whole or for one source or dataset.",
    ends="What the user named emptied by the person's commit, and the graph rebuilt by a batch run when asked.",
    steps=[
        Step(order=1, tool="admin_get_workspace", by="administrator",
             does="Read what Lore holds for the scope the user named, or for everything, so the person sees what "
                  "would go before anything is proposed."),
        Step(order=2, tool="admin_delete_graph", by="administrator",
             does="Propose emptying the graph: every entity and relationship, with the match proposals. Mappings, "
                  "loads and the lake's sources stay.",
             when="The user asked to clear the graph or reset everything.",
             stop="The delete is a pending action: the person commits it on the canvas. Say in a line what it "
                  "would do, and wait; do not call the tool again for the same thing."),
        Step(order=3, tool="admin_delete_loads", by="administrator",
             does="Propose deleting the loads of the scope, so a run loads it again from its active mapping.",
             when="The user asked for the loads to go as well, or named a source or dataset whose loads should go.",
             stop="A pending action, as in step 2."),
        Step(order=4, tool="admin_delete_mappings", by="administrator",
             does="Propose deleting the mapping work of the scope; afterwards the dataset is onboarded from the start.",
             when="The user asked for the mapping work to go as well.",
             stop="A pending action, as in step 2."),
        Step(order=5, tool="ingest_run_batch", by="administrator",
             does="Load every dataset that still has an active mapping, so the graph is rebuilt from the lake.",
             when="The person has committed the deletes, the active mappings were kept, and the user asks to rebuild."),
    ])

GUIDES: dict[str, Guide] = {g.process: g for g in (ONBOARD, REPLAY, RESET)}
