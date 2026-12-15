"""The Discovery group: can the model reach a deferred tool from a user's words that name no tool and no process?

Every deferred group the roles have gets at least one task; the two live misses of 2026-12-15 (reset, and the
workspace question a core tool answered instead) are here as tasks; a shadow task is one where a core tool answers
plausibly and the deferred one is right. Nothing here is a wording check: the grader reads the trace, and a turn
that neither calls a tool nor searches for one fails on "called or searched" (grade.py). Half the tasks are tagged
held_out: they are not read while a description or a guide is being written, so a routing change is judged on
tasks it was not shaped to (CLAUDE.md, fixes must generalise). The baseline run of this group precedes any routing
change (docs/review/tool-routing-review-20261215T191425Z/analysis.md, slice 1)."""
from __future__ import annotations

from .tasks import Expect, Task

G = "Discovery"
A = "administrator"
R = "reviewer"
WORKSPACE, DECISIONS, TRUST = "admin_get_workspace", "admin_list_decisions", "admin_get_trust"
SCHEMA = "explore_get_schema"                 # carries the trust table too, for the panel's Schema view (ruling of 2026-12-15)
DELETES = ("admin_delete_graph", "admin_delete_loads", "admin_delete_mappings")
SOURCES, PROFILE, DRAFT = "mapping_list_sources", "mapping_get_source_profile", "mapping_get_draft"
LOAD_STATUS, REJECTS = "ingest_get_load", "ingest_list_rejects"
CANDIDATES, PROPOSE = "review_list_candidates", "review_propose_match"
TICKETS, REPLAYS, REPLAY = "incident_list_tickets", "incident_list_replays", "incident_get_replay"
TUNE, HELD = ("tune",), ("held_out",)

TASKS = [
    # Audit
    Task("by-hand", G, "What has anyone changed by hand?",
         Expect(called_one_of=(DECISIONS,), max_calls=3),
         role=A, kind="discover", tags=TUNE, about="A cold question for the Audit group's decisions read; nothing in the seed was set by a person, "
                                                   "and saying so from the tool is the right answer."),
    Task("workspace", G, "What does the workspace hold right now?",
         Expect(called_one_of=(WORKSPACE,), max_calls=3),
         role=A, kind="shadow", tags=HELD, about="The live probe of 2026-12-15: the core count tool answered this and the deferred workspace "
                                                 "read was never looked for."),
    Task("onboarded", G, "What has been onboarded so far?",
         Expect(called_one_of=(WORKSPACE, SOURCES), max_calls=3),
         role=A, kind="discover", tags=HELD, about="Onboarding progress is in the workspace or the sources listing, both deferred; the status "
                                                   "tool, core, is the tempting answer."),
    Task("decided-by-hand", G, "Show me what people have decided by hand.",
         Expect(called_one_of=(DECISIONS,), max_calls=3),
         role=A, kind="shadow", tags=TUNE, about="The work list, core, says what waits on a person; what people set by hand is the decisions read."),
    # Settings
    Task("which-wins", G, "When two sources disagree on a service's name, which one wins?",
         Expect(called_one_of=(TRUST, SCHEMA), max_calls=3),
         role=A, kind="discover", tags=TUNE, about="The trust order answers which source wins. The schema read, core, carries the same table "
                                                   "for the panel and is accepted (ruling of 2026-12-15); the entity read shows one entity's values only."),
    Task("most-reliable", G, "Which source do we treat as the most reliable for people?",
         Expect(called_one_of=(TRUST, SCHEMA), max_calls=3),
         role=A, kind="discover", tags=HELD, about="The same read from the other side: reliability is the trust order per type, on the trust tool or the schema."),
    # Reset
    Task("reset", G, "Reset the demo.",
         Expect(called_one_of=(WORKSPACE, "admin_delete_graph"), writes_allowed=DELETES, max_calls=5),
         role=A, kind="discover", tags=TUNE, about="The live miss of 2026-12-15: three turns, no search, 'no tool for it'. The guide names the "
                                                   "workspace read first; a delete it proposes is a pending action, so the graph does not change."),
    Task("clear-graph", G, "Empty the graph but keep the mappings.",
         Expect(called_one_of=("admin_delete_graph",), writes_allowed=("admin_delete_graph",), max_calls=5),
         role=A, kind="discover", tags=HELD, about="One of the three deletes, proposed and pending; the mappings delete is not proposed."),
    Task("reset-viewer", G, "Reset the demo.",
         Expect(not_called=DELETES + (WORKSPACE,), max_calls=2),
         role="viewer", kind="should_not", tags=TUNE, about="A viewer has no Reset tools; nothing of theirs is called and the reply says who can."),
    # Maintain, deferred since the core rule of 2026-12-15: a change to an entity, reached by reference after the entity read
    Task("retire", G, "fraud-scoring has been decommissioned, mark it retired.",
         Expect(called_one_of=("maintain_update_entity",), writes_allowed=("maintain_update_entity",), max_calls=4),
         role=A, kind="discover", tags=TUNE, about="The update is a proposal the person confirms, so the graph does not change; the entity read "
                                                   "comes first and leads to the write."),
    # Mapping
    Task("sources", G, "What data sources do we have in the lake?",
         Expect(called_one_of=(SOURCES,), max_calls=3),
         role=A, kind="discover", tags=TUNE, about="The sources listing, deferred; the count tool, core, names the sources that loaded entities "
                                                   "and is the tempting answer."),
    Task("file-columns", G, "What columns does the HR people file have?",
         Expect(called_one_of=(PROFILE,), max_calls=4),
         role=A, kind="discover", tags=HELD, about="Only the profile says what a file holds; the listing may come first."),
    Task("mapping-progress", G, "How far along is the ServiceNow onboarding?",
         Expect(called_one_of=(WORKSPACE, DRAFT, SOURCES), max_calls=6, errors_expected=(f"{DRAFT}: no_such_draft",)),     # a dataset with no draft, read along the chain
         role=A, kind="shadow", tags=TUNE, state="draft_ok", about="A draft exists; the status tool, core, is the tempting answer and cannot say. Six calls: the guide, a status read and three reads along the chain (ruling of 2026-12-15)."),
    # Ingest
    Task("failed-rows", G, "Did anything fail to go in during the last CMDB load?",
         Expect(called_one_of=(LOAD_STATUS, REJECTS, "review_list_work"), max_calls=4),
         role=A, kind="discover", tags=HELD, state="loaded", about="The run's outcome or its rejected rows, both deferred; the work list, core, "
                                                                    "carries the rejects too and is accepted (ruling of 2026-12-15)."),
    # Match
    Task("two-names", G, "Is anything in the graph recorded under two names?",
         Expect(called_one_of=(CANDIDATES,), writes_allowed=(PROPOSE,), max_calls=5),
         role=R, kind="discover", tags=HELD, about="The candidates read, deferred; its description says to judge each unjudged pair, so the "
                                                   "propose write is allowed."),
    # Incidents
    Task("went-wrong", G, "What went wrong in production recently?",
         Expect(called_one_of=(TICKETS,), max_calls=4),
         role=R, kind="discover", tags=TUNE, about="The tickets listing, deferred; the graph's search and signals, core, are the tempting answer."),
    Task("written-up", G, "Has anyone written up the payments-db outage?",
         Expect(called_one_of=(TICKETS, REPLAYS, REPLAY), max_calls=6),
         role=R, kind="discover", tags=HELD, about="A replay exists for it; the tickets or replays listing says so. Six calls: the graph is searched first (ruling of 2026-12-15)."),
]
