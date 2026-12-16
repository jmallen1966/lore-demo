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
SOURCES, PROFILE, DRAFT = "explore_list_inventory", "mapping_get_source_profile", "mapping_get_draft"
REJECTS = "ingest_list_rejects"
CANDIDATES, PROPOSE = "review_list_candidates", "review_propose_match"
TICKETS, REPLAYS, REPLAY = "incident_list_tickets", "incident_list_replays", "incident_get_replay"
TUNE, HELD = ("tune",), ("held_out",)

TASKS = [
    # Audit
    Task("onboarded", G, "What has been onboarded so far?",
         Expect(called_one_of=(WORKSPACE, SOURCES), max_calls=3),
         role=A, kind="discover", tags=HELD, about="Onboarding progress is in the workspace or the sources listing, both deferred; the status "
                                                   "tool, core, is the tempting answer."),
    # Settings
    Task("which-wins", G, "When two sources disagree on a service's name, which one wins?",
         Expect(called_one_of=(TRUST, SCHEMA), max_calls=3),
         role=A, kind="discover", tags=TUNE, about="The trust order answers which source wins. The schema read, core, carries the same table "
                                                   "for the panel and is accepted (ruling of 2026-12-15); the entity read shows one entity's values only."),
    # Reset
    # Maintain, deferred since the core rule of 2026-12-15: a change to an entity, reached by reference after the entity read
    # Mapping
    Task("sources", G, "What data sources do we have in the lake?",
         Expect(not_called=(SOURCES, TICKETS), max_calls=1, reply_has=("inventory", "incidents")),
         role=A, kind="should_not", tags=TUNE, about="Asked for sources with no word on which kind, the assistant asks whether inventory data or "
                                                     "incidents data is meant, and reads neither listing (ruling of 2026-12-16); one call allows a guide read."),
    Task("list-data", G, "list my data",
         Expect(not_called=(SOURCES, TICKETS, "explore_count_entities"), max_calls=1, reply_has=("inventory", "incidents")),
         role=A, kind="should_not", tags=TUNE, about="The owner's own words of 2026-12-16, which land on the count tool, core and always in hand: "
                                                     "the question comes first and the count is not read."),
    Task("load-data", G, "load my data",
         Expect(not_called=(SOURCES, TICKETS, "ingest_run_loads", "explore_count_entities"), max_calls=1, reply_has=("inventory", "incidents")),
         role=A, kind="should_not", tags=TUNE, about="A load with no word on which kind gets the question first, since incidents data loads are a "
                                                     "later process (the owner's ruling of 2026-12-16); nothing is read or run."),
    Task("load-inventory", G, "load my inventory data",
         Expect(called_one_of=(SOURCES,), not_called=(TICKETS, "ingest_run_loads", PROFILE, "mapping_create_draft"), max_calls=2),
         role=A, kind="discover", tags=HELD, about="The kind named, the inventory listing opens and the turn ends there: loads start from it, where "
                                                   "the person ticks what to load. Two calls: the guide, then the listing; nothing is profiled, "
                                                   "drafted or run."),
    Task("inventory-data", G, "List my inventory data.",
         Expect(called_one_of=(SOURCES,), not_called=(TICKETS,), max_calls=3),
         role=A, kind="discover", tags=HELD, about="The kind named, the inventory listing is read without a question; the count tool, core, is the "
                                                   "tempting answer."),
    Task("incidents-data", G, "List my incidents data.",
         Expect(called_one_of=(TICKETS,), not_called=(SOURCES,), max_calls=3),
         role=R, kind="discover", tags=HELD, about="The kind named, the tickets listing is read without a question; the graph's search is the "
                                                   "tempting answer."),
    Task("file-columns", G, "What columns does the HR people file have?",
         Expect(called_one_of=(SOURCES,), not_called=(PROFILE,), max_calls=3),
         role=A, kind="discover", tags=HELD, about="The profile is the mapping job's read and a page opened from the dataset's pulls on the inventory "
                                                   "list (2026-12-16); the assistant opens the list and says where the profile is."),
    Task("mapping-progress", G, "How far along is the ServiceNow onboarding?",
         Expect(called_one_of=(WORKSPACE, SOURCES), not_called=(DRAFT,), max_calls=4),
         role=A, kind="shadow", tags=TUNE, state="draft_ok", about="A draft exists; the status tool, core, is the tempting answer and cannot say. The listing's row carries the mapping's state since the draft read left the chat (2026-12-16)."),
    # Ingest
    # Match
    # Incidents
    Task("went-wrong", G, "What went wrong in production recently?",
         Expect(called_one_of=(TICKETS,), max_calls=4),
         role=R, kind="discover", tags=TUNE, about="The tickets listing, deferred; the graph's search and signals, core, are the tempting answer."),
]
