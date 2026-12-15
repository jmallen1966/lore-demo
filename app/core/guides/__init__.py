"""Lore's own processes as guides. Each has two faces. The person's: the things to ask or do at each stage, in their
words, with what happens, and what helps; this is what the canvas shows. The assistant's: the steps in order, each a
tool it calls or a person's act with no tool, with the condition on taking it and where to stop.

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


class Ask(BaseModel):
    say: str                  # what the person says to the assistant, in their words
    happens: str              # what Lore does and what they see


class Section(BaseModel):
    title: str                # a stage of the process, as a person would name it
    asks: list[Ask]


class Guide(BaseModel):
    process: str              # the name the tool is asked for
    when: str                 # what starts the process, in a line
    ends: str                 # what done looks like
    sections: list[Section]   # what a person reads: the things to ask or do at each stage, and what happens
    helps: str                # what makes the process easier, and why; blank when nothing does
    steps: list[Step]         # what the assistant follows: the tools in order, with conditions and stops


INGEST = Guide(
    process="ingest", when="Data in the lake should be in the graph: a dataset not yet mapped, or one to load again.",
    ends="The dataset loaded, its summary read, and its rejects understood.",
    sections=[
        Section(title="See what you have", asks=[
            Ask(say="Show me the available datasets.",
                happens="Every source in the lake, its datasets and snapshots, and which have a template."),
            Ask(say="What is in the CMDB data?",
                happens="The dataset's tables, columns and the values that repeat."),
            Ask(say="Which datasets are already mapped?",
                happens="Each dataset's mapping, its status and version."),
        ]),
        Section(title="Map a dataset", asks=[
            Ask(say="Map the ServiceNow CMDB.",
                happens="A draft from the template with this instance's own classes and values, checked against the "
                        "data; the problems, if any, on the canvas."),
            Ask(say="Route class cmdb_ci_appl to Application. Ignore the owner column.",
                happens="Each change checked again, until no problems remain."),
            Ask(say="Preview it.",
                happens="What the load would produce: counts by type, samples, the rows it would reject and why."),
            Ask(say="Approve, on the preview.",
                happens="Yours, because the next step changes the graph. Once, and again after any change."),
        ]),
        Section(title="Load", asks=[
            Ask(say="Load the latest CMDB data.", happens="One dataset from its newest snapshot."),
            Ask(say="Load the November snapshot of ITSI.", happens="A particular pull, by name."),
            Ask(say="Load everything.", happens="Every dataset with an approved mapping, in one go."),
            Ask(say="", happens="Each takes a minute or so and ends with the run's summary: entities and "
                                "relationships by type, rejects by reason."),
        ]),
        Section(title="Check what happened", asks=[
            Ask(say="What did the last load reject?",
                happens="The rows by reason, each with the values behind it."),
            Ask(say="Is that the mapping or the source?",
                happens="An unrouted class or an empty required field is the mapping's: change it and approve "
                        "again. A row the source left broken is the source's."),
            Ask(say="What is in the graph now?",
                happens="Counts by type, with which source loaded what and when."),
        ]),
    ],
    helps="A template for the source system. Lore ships one for ServiceNow CMDB, ITSI, PagerDuty and Slack, so a "
          "draft starts from the standard mapping instead of a blank page. A source without one is mapped from its "
          "data the same way, with more questions.",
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
    sections=[
        Section(title="See what happened", asks=[
            Ask(say="Which incidents are there?",
                happens="The tickets, newest first, with whether each has a replay."),
            Ask(say="What happened in INC0010002?",
                happens="Its records side by side: the ticket, the monitoring episode, the page and the chat, each "
                        "with its timeline; the runbook as it stood that day and the post-mortem as tabs."),
            Ask(say="What did the runbook say, and was it followed?",
                happens="The answer from the runbook, the post-mortem and the chat, with where they disagree."),
        ]),
        Section(title="Write the replay", asks=[
            Ask(say="Replay INC0010002.",
                happens="A model writes it from the records, about a minute; it lands on the ticket's Replay tab."),
            Ask(say="Replay every incident that has none.",
                happens="The same for each ticket without one; the Replay column fills in as they land."),
            Ask(say="Write it again.", happens="A new replay beside the old one; the newest is the one shown."),
        ]),
        Section(title="Read it", asks=[
            Ask(say="What happened step by step?",
                happens="The numbered timeline: alerts, checks, actions, what held them back, calls and results."),
            Ask(say="What was tried, and what held it back?",
                happens="The actions with the caveat or rule under each."),
            Ask(say="What is still open?",
                happens="What the records leave unfixed, and what the post-mortem left open."),
        ]),
        Section(title="Decide", asks=[
            Ask(say="Approve or Reject, on the Replay tab.",
                happens="A reviewer's act. An approved replay is what the lessons are drawn from; a rejected one "
                        "stays on record and can be written again."),
        ]),
    ],
    helps="The records from every source, linked by the ids they carry: the ServiceNow ticket, the ITSI episode, "
          "the PagerDuty incident and the Slack channel. A missing one is named, and the replay is written from "
          "what is there.",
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
    sections=[
        Section(title="See what would go", asks=[
            Ask(say="What does Lore hold for ServiceNow?",
                happens="Per dataset: the profiles, drafts, previews, approvals and loads saved, and whether its "
                        "mapping is active; and the graph by type."),
            Ask(say="What is in the workspace?", happens="The same, for everything."),
        ]),
        Section(title="Empty it", asks=[
            Ask(say="Clear the graph.",
                happens="Every entity and relationship goes, with the match proposals. Mappings, loads and the "
                        "lake's sources stay."),
            Ask(say="Delete the loads of ITSI.",
                happens="Its loads go; a run loads it again from its active mapping."),
            Ask(say="Delete the mapping work for ServiceNow.",
                happens="Its drafts, previews and approvals go; the dataset is mapped from the start next time."),
            Ask(say="Reset everything.", happens="All three, for every source."),
            Ask(say="", happens="Each is a pending action: Commit or Cancel on the canvas before it expires. Yours; "
                                "the assistant only proposes."),
        ]),
        Section(title="Rebuild", asks=[
            Ask(say="Load everything.",
                happens="Every dataset that still has an approved mapping, back in the graph in one batch."),
            Ask(say="Map the ServiceNow CMDB.", happens="Where the mapping work went too: the ingest guide from the start."),
        ]),
    ],
    helps="Nothing is ever deleted from the lake. A reset is to the sources as pulled, so a rebuild is one batch "
          "away when the mappings were kept.",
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

GUIDES: dict[str, Guide] = {g.process: g for g in (INGEST, REPLAY, RESET)}
