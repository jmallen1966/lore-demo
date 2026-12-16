"""Lore's manual: one page per job a person does with Lore. Each page has two faces. The person's, which the canvas
shows: what the job is, the artifacts it makes, what it needs, the ways to do it, and the steps as a table of what the
person does and what the assistant does, with the points where a person decides. The assistant's: the tools in order,
each with the condition on taking it and where to stop because a person decides.

Written in the style of a technical manual: short declarative sentences, the person as the actor, no fluff. Any name
in the person's text is an example of what they would type, not a thing in Lore.

The assistant's steps are the procedure schema of architecture section 23 in miniature (a trigger, actions in order,
NEXT with its when and confirms, BY a role), held as data here so a page can be loaded into the graph as a procedure
when the schema carries Lore's own, with nothing rewritten."""
from __future__ import annotations

from pydantic import BaseModel


class Step(BaseModel):
    order: int
    does: str                 # what the step is for, in a line
    tool: str = ""            # the tool to call; blank for a person's act
    by: str = ""              # the role that acts: administrator, reviewer, editor, viewer; the model acts for them
    when: str = ""            # the condition on taking the step; blank means always
    stop: str = ""            # blank, or why the model stops here: a person's act, or a question the user answers


class Section(BaseModel):
    """One section of a page: a paragraph, a table, a list, or a table or list with a line before or after it."""
    title: str
    text: str = ""            # a paragraph before the table or list
    columns: list[str] = []   # a table's headings; with rows
    rows: list[list[str]] = []
    numbered: bool = False    # a procedure: the canvas numbers the rows
    items: list[str] = []     # a list
    after: str = ""           # a closing line


class Guide(BaseModel):
    process: str              # the name the tool is asked for
    title: str                # the page's heading
    when: str                 # when the page applies, in a line; the index shows it
    intro: str                # the opening paragraph: what the job is
    sections: list[Section]   # what a person reads
    steps: list[Step]         # what the assistant follows: the tools in order, with conditions and stops


YOU = ["Step", "You", "Assistant"]
MADE = ["Artifact", "What it is", "How it is created"]

PANEL = Guide(
    process="getting started", title="Getting started",
    when="Opening Lore for the first time, or asking who may do what and where a decision is made.",
    intro="The panel has two parts. The chat on the left is where you ask. The canvas on the right shows the result. "
          "Anything that changes what Lore holds is proposed by the assistant and decided by a person with a button.",
    sections=[
        Section(title="Roles", columns=["Role", "May do"], rows=[
            ["Viewer", "Ask about the estate. Read the work list."],
            ["Editor", "Viewer, and propose corrections to the graph."],
            ["Reviewer", "Editor, and judge matches, confirm entities, read incidents, decide replays."],
            ["Administrator", "Everything, and load sources, map datasets, set which source is trusted, reset."],
        ]),
        Section(title="Where a decision is made", columns=["Decision", "Where"], rows=[
            ["Approve a mapping", "The preview."],
            ["Approve or reject a match", "The matches list, or the entity."],
            ["Confirm an entity", "The entity."],
            ["Approve or reject a replay", "The incident's Replay tab."],
            ["Do or cancel a proposed change", "The pending list. A proposed change waits there until you decide or it expires."],
        ]),
        Section(title="Notes", items=[
            "The assistant never decides. Asked to approve, it says the decision is yours and waits.",
            "Everything the assistant says about your estate comes from what it has just read. Nothing found means it is "
            "not in the graph, not that it does not exist.",
            "The work list shows what waits on you. Each row opens where the decision is made.",
            "Back and forward move through what the canvas has shown.",
        ]),
    ],
    steps=[])

LOAD = Guide(
    process="load a source", title="Loading a source into the graph",
    when="A source's records are in the lake and should be in the graph, or new records have arrived.",
    intro="Lore loads a source system's records from the lake into the graph. A load needs an approved mapping. The "
          "mapping is built once, on the first load, and reused after that.",
    sections=[
        Section(title="Artifacts", columns=MADE, rows=[
            ["Template", "A ready-made mapping for a known source.",
             "Ships with Lore for ServiceNow CMDB, ITSI, PagerDuty and Slack."],
            ["Mapping", "The rules that turn a dataset's records into types in the graph. One per dataset.",
             "On first load the assistant creates a mapping and presents it to an expert, who resolves the open questions, "
             "makes any edits and approves it. An expert can update a mapping at any time."],
            ["Load", "One run of an approved mapping over one snapshot of the dataset, ending in a summary.",
             "Asked for in the chat, by a schedule, or by your own agent."],
        ]),
        Section(title="Prerequisites", items=[
            "The source's records are in the lake.",
            "You hold the administrator role.",
        ]),
        Section(title="Ways to do it", columns=["Way", "Who", "How"], rows=[
            ["In the panel", "An administrator on the sources list.",
             "Ticks the datasets and presses Load selected, or opens a row and loads one pull. A first load builds the "
             "mapping with the assistant; approval is a button on the preview."],
            ["From your own agent", "A client's agent connected to Lore over MCP.",
             "Calls the same operations the assistant does. Approval still needs a person."],
            ["Over the API", "A script or scheduler with a token.",
             "Starts a load for a dataset that already has an approved mapping."],
        ], after="A load covers one of three scopes, whichever way it is started."),
        Section(title="Scope", columns=["Scope", "What loads"], rows=[
            ["Latest", "The newest snapshot of one dataset."],
            ["Named", "A specific snapshot of one dataset."],
            ["Everything", "The newest snapshot of every dataset with an approved mapping, in one run."],
        ]),
        Section(title="First load", columns=YOU, numbered=True, rows=[
            ["On the sources list, tick the dataset and press Load selected, or ask, for example “Load the ServiceNow CMDB.”",
             "Creates a mapping, from the template if there is one. Presents it with its open questions."],
            ["Resolve each open question. Make any edits.",
             "Applies each answer and checks the mapping again. Presents what is still open."],
            ["Ask for a preview.",
             "Presents what the load will produce: counts by type, samples, rejected rows with reasons."],
            ["Approve the mapping on the preview.", "Records the approval. Waits for the load."],
            ["Ask for the load.",
             "Runs the load. Presents the summary: entities and relationships by type, rejects by reason."],
        ], after="Approval is yours. The assistant does not approve."),
        Section(title="Later loads", columns=YOU, numbered=True, rows=[
            ["On the sources list, tick the datasets and press Load selected: each at its newest pull. Open a row to "
             "load an older pull, or one again.",
             "Nothing: the panel runs the load as you. Asked instead, the assistant runs it the same way and presents "
             "the summary; everything at once is proposed first and started from the pending list."],
        ]),
        Section(title="Rejects", columns=YOU, numbered=True, rows=[
            ["Ask what the load rejected.", "Presents the rejected rows by reason, with the values behind each."],
            ["Ask whether the cause is the mapping or the source.",
             "Says which. A mapping cause is fixed by updating the mapping. A source cause is fixed in the source."],
        ]),
        Section(title="Notes", items=[
            "A dataset has one mapping. Updating it replaces the rules; it does not make a second mapping.",
            "A source with no template is mapped the same way. Expect more open questions.",
            "Lore reads the lake only. It never writes to the source.",
        ]),
    ],
    steps=[
        Step(order=1, tool="mapping_list_sources", by="administrator",
             does="Find the source and dataset, its newest snapshot, and whether a template ships for it.",
             when="The ask says inventory data or names a dataset. Asked to load data with no word on which kind, ask "
                  "whether inventory data or incidents data is meant first; incidents data loads are not available yet.",
             stop="When the ask names no dataset: the listing is in front of the user, who ticks what to load on it "
                  "or names a dataset."),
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

MAP = Guide(
    process="map a dataset", title="Mapping a dataset",
    when="A dataset's first load, or a mapping that needs a change: a reject that points at the mapping, a source that "
         "changed shape, or something the graph should hold and does not.",
    intro="A mapping is the rules that turn a dataset's records into the graph's types: which table becomes which type, "
          "which column fills which field, which rows link what. One per dataset. It is built with the assistant on the "
          "first load and can be updated at any time.",
    sections=[
        Section(title="Artifacts", columns=MADE, rows=[
            ["Template", "A ready-made mapping for a known source.",
             "Ships with Lore for ServiceNow CMDB, ITSI, PagerDuty and Slack."],
            ["Mapping", "The rules that turn a dataset's records into types in the graph. One per dataset, in versions. "
                        "Draft until approved, then active.",
             "On first load the assistant creates a mapping and presents it to an expert, who resolves the open questions, "
             "makes any edits and approves it. An expert can update a mapping at any time."],
            ["Open question", "A check the mapping fails: a class routed to no type, a required field with no column. A "
                              "mapping with open questions cannot be previewed.",
             "Found by Lore each time the mapping is saved."],
            ["Preview", "What the mapping would produce from the newest snapshot, writing nothing: counts by type, samples, "
                        "rejected rows with reasons, and per type which source is trusted first.",
             "Asked for once no questions are open. Approval is given on it."],
        ]),
        Section(title="Prerequisites", items=[
            "The dataset is in the lake.",
            "You hold the administrator role.",
        ]),
        Section(title="Building the first mapping", columns=YOU, numbered=True, rows=[
            ["Ask for the dataset to be loaded.",
             "Reads the dataset's profile, the schema and the template if there is one. Creates the mapping. Presents it "
             "with its open questions."],
            ["Resolve each open question: say which type a class becomes, which column to ignore, which column fills a "
             "field. For example “Route class cmdb_ci_appl to Application.”",
             "Applies each answer. Checks the mapping again. Presents what is still open."],
            ["Ask for a preview.", "Presents the preview."],
            ["On the preview, where another source already gives a type, choose whether this source is trusted first for "
             "it. Approve.",
             "Records the approval. The mapping is active."],
        ]),
        Section(title="Updating a mapping", columns=YOU, numbered=True, rows=[
            ["Ask for the change, for example “Map the support_group column to the owner.” Or, on the sources list, "
             "open the dataset and press Remap against a pull, to check the mapping against that pull.",
             "Applies the change as a new version. Checks it against the pull named, or the newest. Presents what is open."],
            ["Resolve anything open. Ask for a preview. Approve.", "Records the approval. The next load uses the new version."],
        ]),
        Section(title="Notes", items=[
            "A changed mapping is a draft again until approved. A load refuses until then.",
            "Earlier versions are kept.",
            "A source with no template is mapped from its data and the schema. Expect more open questions.",
            "Where two sources give the same type, the trust order says whose value stands. It is set at approval and can "
            "be changed by an administrator at any time.",
        ]),
    ],
    steps=[
        Step(order=1, tool="mapping_get_draft", by="administrator",
             does="Learn whether the dataset has a mapping, its status, version and open problems."),
        Step(order=2, tool="mapping_get_source_profile", by="administrator",
             does="Learn what the dataset's files hold: tables, columns, kinds of value and the repeating values.",
             when="The mapping is being created, or the change names a table or column."),
        Step(order=3, tool="explore_get_schema", by="administrator",
             does="Learn what the mapping may target: types, kinds, fields, relationships and their directions.",
             when="The mapping is being created, or the change names a type or field."),
        Step(order=4, tool="mapping_get_source_template", by="administrator",
             does="Take the shipped mapping as the base, checked against this dataset's profile.",
             when="The dataset has no mapping and the sources listing marks a template for it."),
        Step(order=5, tool="mapping_create_draft", by="administrator",
             does="Save the first draft: the template kept whole, with this instance's own classes, values and columns; "
                  "with no template, the mapping written from the profile and the schema.",
             when="The dataset has no mapping."),
        Step(order=6, tool="mapping_update_draft", by="administrator",
             does="Save the change the user asked for, or fix the problems the checker reports, as the next version.",
             when="The mapping exists and the user asks for a change, or the draft has problems."),
        Step(order=7, tool="mapping_preview_draft", by="administrator",
             does="Show what the mapping would produce: counts, samples, rejects and the trust rows.",
             stop="Approval is the person's act, made with the preview in front of them; the trust rows are their "
                  "choice there. Say in a line that the preview is on the canvas for approval, and wait."),
    ])

ASK = Guide(
    process="ask about the estate", title="Asking about the estate",
    when="Any question about a system, service, team or person, or how they connect.",
    intro="Everything in the graph came from a source or from a person. Every answer names where it came from.",
    sections=[
        Section(title="Prerequisites", items=["Any role."]),
        Section(title="What you can ask", columns=["Ask", "What you get"], rows=[
            ["“What is the payments gateway?”",
             "The entity: its fields with the source of each, where sources disagree with every value, its links in both "
             "directions, and whether a person has confirmed it."],
            ["“Who owns it?” “What does it run on?” “What breaks if it fails?”",
             "The graph around it: what depends on it up to the business, what it depends on down to the hosts, each "
             "with its owner and counts."],
            ["“Is there a service called billing?” “Find sys_id 3f2a…”",
             "The entities matching the name or a source's own id, each with its type, sources and number of links."],
            ["“How many services are there?” “What is in the graph?”",
             "Counts by type and kind, which source loaded them and when."],
            ["“What can Lore hold?” “How do things connect?”", "The schema: types, fields and relationship types."],
            ["“What is missing?” “What has gone from the sources?”",
             "Per type, how complete the fields are; and the entities a source has stopped reporting, with what still "
             "depends on them. Editor and above."],
        ]),
        Section(title="Reading an answer", items=[
            "A fact shows the source that gave it. Where sources disagree, every value is shown and the one that stands.",
            "Confirmed means a person said the entity was right, and when. It lapses when a load changes it.",
            "A pair that looks like one thing from two sources is flagged in search results. Judging it is a reviewer's job.",
            "Nothing found means it is not in the graph, not that it does not exist.",
        ]),
        Section(title="On the canvas", items=[
            "Open any entity in a result. Open the graph around it and walk it level by level.",
            "Back and forward move through what the canvas has shown.",
        ]),
    ],
    steps=[
        Step(order=1, tool="explore_search_entities", by="viewer",
             does="Find the entity the user names, by name or a source's id, before saying anything about it."),
        Step(order=2, tool="explore_get_entity", by="viewer",
             does="Read the entity: its fields, their sources, disagreements, links and confirmation.",
             when="The question is about a field, a source's value, or whether it is confirmed."),
        Step(order=3, tool="explore_get_graph", by="viewer",
             does="Draw the graph around the entity: what depends on it and what it depends on.",
             when="The question is who owns it, what it runs on, what depends on it or what breaks if it fails."),
        Step(order=4, tool="explore_count_entities", by="viewer",
             does="Count the graph by type and kind, with which source loaded what and when.",
             when="The question is how many, or what is in the graph."),
    ])

MATCH = Guide(
    process="judge matches", title="Judging matches",
    when="The same thing loaded from two sources shows as two entities, or a match waits for a decision.",
    intro="Two sources often hold the same thing under their own records. Lore finds the pairs. The assistant judges each "
          "pair with a reason. A reviewer decides. Nothing is merged until a reviewer approves.",
    sections=[
        Section(title="Artifacts", columns=MADE, rows=[
            ["Candidate pair", "Two entities of one type from different sources, equal under a match rule, not yet decided.",
             "Found by Lore from the match rules in the schema."],
            ["Match proposal", "A judgement on a pair, same, different or unsure, with a one-line reason. Waits on a reviewer.",
             "Made by the assistant when asked to judge, or when a search turns up an unjudged pair."],
            ["Decision", "Approve: the two become one entity with both sources' keys, fields and links. Reject: they are "
                         "marked as not the same and never proposed again.",
             "Made by a reviewer with a button."],
        ]),
        Section(title="Prerequisites", items=[
            "You hold the reviewer role. An editor can see the candidate pairs; a reviewer judges and decides.",
        ]),
        Section(title="Procedure", columns=YOU, numbered=True, rows=[
            ["Ask which entities may be the same, for everything or for one type.",
             "Presents the candidate pairs, each side with its name, sources and fields, and any proposal waiting."],
            ["Ask for a judgement.",
             "Judges each pair from the evidence: a shared id, an owner, a link. A similar name alone is unsure. Proposes "
             "each with a one-line reason."],
            ["Approve or reject each proposal.", "Records the decision. An approved pair is one entity from then on."],
        ]),
        Section(title="By hand", items=[
            "Approve or reject a pair yourself on the entity, without a proposal.",
            "Split a merged entity on the entity: take one source's record out. The two are then not the same.",
        ]),
        Section(title="Notes", items=[
            "Proposals waiting on you are in the work list.",
            "A rejected pair is never proposed again.",
            "The trust order decides which source's name a merged entity shows.",
        ]),
    ],
    steps=[
        Step(order=1, tool="review_list_candidates", by="reviewer",
             does="Find the pairs that may be one thing, for every type or the one named, with any proposal waiting."),
        Step(order=2, tool="review_propose_match", by="reviewer",
             does="Judge each pair without a proposal from its names, fields, links and sources, and propose it with a reason.",
             when="A pair has no proposal yet.",
             stop="Deciding is the reviewer's act in the panel. Say in a line that the proposals are on the canvas for "
                  "their decision, and wait."),
        Step(order=3, tool="review_get_matches", by="reviewer",
             does="Read the proposals waiting, or what was decided about an entity.",
             when="The user asks what is waiting for review or what was decided."),
        Step(order=4, by="reviewer",
             does="Approve or reject each proposal in the panel.",
             stop="A person's act, with a button; nothing is merged before it."),
    ])

CONFIRM = Guide(
    process="confirm and correct", title="Confirming and correcting the graph",
    when="Something the graph shows is right and should be said so, or is wrong and should be changed.",
    intro="A load writes what the sources say. A person can confirm an entity as it stands, pick the value that is right "
          "where sources disagree, or propose a change the sources do not have. What a person sets stands through later "
          "loads.",
    sections=[
        Section(title="Artifacts", columns=MADE, rows=[
            ["Confirmation", "A person's statement that an entity is right as it stands, under their name and the time. "
                             "Lapses when a load changes a field or a link.",
             "Confirm on the entity."],
            ["Correction", "A field set to the value a person says is right, recorded as the person's, ahead of every source.",
             "Picked on the entity where sources disagree, or proposed to the assistant."],
            ["Proposed change", "A change the sources do not have: a new entity, a retirement, a field, a relationship removed. "
                                "Waits in the pending list until a person does it or it expires.",
             "Made by the assistant when an editor asks. Done from the pending list."],
        ]),
        Section(title="Prerequisites", items=[
            "The reviewer role to confirm an entity and pick values. The editor role to propose changes.",
        ]),
        Section(title="Confirming", columns=YOU, numbered=True, rows=[
            ["Ask what is waiting for you.", "Presents the work list: entities to confirm, most critical first."],
            ["Open an entity. Check its fields and links.", "Presents the entity with the source of each fact."],
            ["Confirm, on the entity.", "Records your confirmation. The entity shows it until something changes."],
        ]),
        Section(title="Correcting", columns=YOU, numbered=True, rows=[
            ["Where sources disagree, pick the right value on the entity.", "Records it as yours. It stands through later loads."],
            ["Tell the assistant what is wrong: a service that no longer exists, a wrong owner, a dependency that is not "
             "there, something that exists and no source has.",
             "Proposes the change and says what it would do."],
            ["Do the change from the pending list, or cancel it.", "Applies it. The change stands through later loads."],
        ]),
        Section(title="Notes", items=[
            "Ask what people have changed by hand to see every retirement, correction and removed relationship.",
            "A confirmation can be withdrawn. That too is proposed, and done from the pending list.",
        ]),
    ],
    steps=[
        Step(order=1, tool="review_list_work", by="reviewer",
             does="Read what waits on the person: entities to confirm, proposals to decide, pending changes, rejects."),
        Step(order=2, tool="explore_get_entity", by="reviewer",
             does="Read the entity the user names or picks, with the source of each fact and its disagreements."),
        Step(order=3, by="reviewer",
             does="Confirm the entity, or pick a value where sources disagree, in the panel.",
             stop="A person's act on the entity; say in a line that it is on the canvas, and wait."),
        Step(order=4, tool="maintain_update_entity", by="editor",
             does="Propose one change to the entity: retire it, bring it back, or set fields to the values the user gives.",
             when="The user says the entity is wrong, gone, or should carry a value no source gives.",
             stop="A proposed change: the person does it from the pending list. Say in a line what it would do, and wait."),
        Step(order=5, tool="maintain_delete_relationship", by="editor",
             does="Propose removing a relationship the user says is wrong, with its type, direction and far end from the entity.",
             when="The user says a dependency, an ownership or another link is not there.",
             stop="A proposed change, as in step 4."),
        Step(order=6, tool="maintain_create_entity", by="editor",
             does="Propose a new entity the user says exists and no source has, after searching for its name.",
             when="The user names something the graph does not hold.",
             stop="A proposed change, as in step 4."),
    ])

INCIDENTS = Guide(
    process="incidents and replays", title="Incidents and replays",
    when="What happened in an incident, what the runbook said, whether it was followed, and what is still open.",
    intro="Lore holds each incident's records from every source, linked by the ids they carry: the ticket, the monitoring "
          "episode, the page, the chat channel, the runbook as it stood and the post-mortem. A replay is a model's "
          "account of what happened step by step, written from those records. A reviewer approves or rejects it.",
    sections=[
        Section(title="Artifacts", columns=MADE, rows=[
            ["Records", "One incident's records from every source, each with who, when and its timeline. A missing one is named.",
             "Pulled into the lake from the sources."],
            ["Replay", "A numbered timeline of what happened: alerts, checks, actions, what held them back, calls and "
                       "results; a summary; what is still open. Proposed until a reviewer decides.",
             "Written by a model on request, about a minute per incident. Lands on the ticket's Replay tab. Writing it "
             "again keeps the old one in the history."],
        ]),
        Section(title="Prerequisites", items=["You hold the reviewer role."]),
        Section(title="Reading an incident", columns=YOU, numbered=True, rows=[
            ["Ask which incidents there are.", "Presents the tickets, newest first, with whether each has a replay."],
            ["Open one, or name it, for example “What happened in INC0010002?”",
             "Presents its records side by side with their timelines, the runbook and the post-mortem as tabs. Names a "
             "missing record."],
            ["Ask what the runbook said and whether it was followed.",
             "Answers from the runbook, the post-mortem and the chat. Says where they disagree."],
        ]),
        Section(title="Replaying", columns=YOU, numbered=True, rows=[
            ["Ask for the incident to be replayed, or for every incident without one.", "Starts the writing. Says how many."],
            ["Wait about a minute per incident.", "The replay lands on the ticket's Replay tab."],
            ["Ask what happened step by step, what was tried, what is still open.", "Answers from the replay."],
            ["Approve or reject, on the Replay tab.", "Records it. An approved replay is what lessons are drawn from."],
        ]),
        Section(title="Notes", items=[
            "A replay names the records it was written from.",
            "A rejected replay stays on record. Ask again to write a new one.",
        ]),
    ],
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
    process="reset", title="Resetting",
    when="The graph, the loads or the mapping work should be emptied, for everything or for one source or dataset.",
    intro="A reset removes what Lore built from the lake. The lake itself is never touched, so the graph is one load away "
          "as long as the mappings were kept. Every delete is proposed by the assistant and done by you.",
    sections=[
        Section(title="What a reset removes", columns=["Reset", "Removes", "Keeps"], rows=[
            ["The graph", "Every entity and relationship, and the match proposals.", "Mappings, loads, the lake."],
            ["The loads of a source or dataset", "Its loads. For everything, the batch records too.", "Mappings, the graph."],
            ["The mapping work of a source or dataset", "Drafts, previews, approvals; the saved profiles when asked.",
             "Loads, the graph."],
            ["Everything", "All three, for every source.", "The lake."],
        ]),
        Section(title="Prerequisites", items=["You hold the administrator role."]),
        Section(title="Procedure", columns=YOU, numbered=True, rows=[
            ["Ask what Lore holds for the source, the dataset or everything.",
             "Presents, per dataset, what is saved and whether its mapping is active, and the graph by type."],
            ["Ask for the reset you want, for example “Clear the graph.” or “Delete the loads of ITSI.”",
             "Proposes each delete. Says what it would remove."],
            ["Do each from the pending list, or cancel it.", "Applies it."],
            ["On the sources list, tick every dataset and press Load selected.",
             "Nothing: the panel loads each as you. The graph is rebuilt from the approved mappings."],
        ]),
        Section(title="Notes", items=[
            "A dataset whose mapping work was removed is mapped from the start on its next load.",
            "A proposed delete expires if not done in time. Ask for it again.",
        ]),
    ],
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

GUIDES: dict[str, Guide] = {g.process: g for g in (PANEL, LOAD, MAP, ASK, MATCH, CONFIRM, INCIDENTS, RESET)}
