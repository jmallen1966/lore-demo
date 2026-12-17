"""Roles, capability groups, and which groups each role is granted (architecture.md, sections 9 and 12).

A group is the label a role is granted and the heading a person sees; a tool's name prefix is permanent and names
the family the tool was born in. The two are kept apart so a tool can change group without changing name."""
from __future__ import annotations

ROLES = ("viewer", "editor", "reviewer", "administrator")

# the prefixes a tool name may carry; permanent once released
PREFIXES = ("explore", "maintain", "review", "mapping", "ingest", "quality", "incident", "admin")

# group -> one line on what a person does with it; the order is the order the status canvas shows them
GROUPS: dict[str, str] = {
    "Explore": "Find and understand what is in the graph",
    "My work": "What waits on the user, and the proposals they commit or cancel",
    "Maintain": "Change entities and relationships by hand, each change confirmed by the user",
    "Match": "Find and propose the same thing recorded twice across sources",
    "Match decisions": "Decide a proposed match",
    "Confirm": "Attest an entity's values and settle conflicts between sources",
    "Data quality": "See gaps and stale data",
    "Data quality decisions": "Decide a judge's answer on a finding",
    "Incidents": "What happened when something failed: find the incident, bring its records together from every source, and read or write its replay",
    "Mapping": "Which sources and datasets the lake holds, loaded or not, and how a new one is connected and mapped onto the schema",
    "Ingest": "Load a dataset through its active mapping",
    "Reset": "Empty the workspace or the graph, whole or in part",
    "Settings": "Which source's value stands when sources disagree, the order of trust per entity type, read or set",
    "Audit": "What Lore holds for each source and dataset, from profile to load, and what people changed in the graph by hand",
}

ROLE_GROUPS: dict[str, frozenset[str]] = {
    "viewer": frozenset({"Explore", "My work"}),
    "editor": frozenset({"Explore", "My work", "Maintain", "Match", "Data quality"}),   # Match: the reads; judging is excluded per operation
    "reviewer": frozenset({"Explore", "My work", "Match", "Match decisions", "Confirm", "Data quality", "Data quality decisions",
                           "Incidents", "Audit"}),
    "administrator": frozenset(GROUPS),
}

READ_VERBS = ("get", "list", "search", "find", "count", "preview")
WRITE_VERBS = ("create", "update", "delete", "submit", "approve", "reject", "propose", "run", "export")


def roles_for(group: str) -> frozenset[str]:
    return frozenset(r for r, groups in ROLE_GROUPS.items() if group in groups)
