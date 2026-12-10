"""Roles, capability groups, and which groups each role is granted (architecture.md, sections 9 and 12)."""
from __future__ import annotations

ROLES = ("viewer", "editor", "reviewer", "administrator")

# group label -> the prefix its tool names carry
GROUP_PREFIX = {
    "Explore": "explore",
    "Maintain": "maintain",
    "Review": "review",
    "Mapping": "mapping",
    "Ingest": "ingest",
    "Data quality": "quality",
    "Administration": "admin",
    "Decisions": "review",      # a person's own pending actions: every role commits or cancels what it proposed
}

ROLE_GROUPS: dict[str, frozenset[str]] = {
    "viewer": frozenset({"Explore", "Decisions"}),
    "editor": frozenset({"Explore", "Maintain", "Data quality", "Decisions"}),
    "reviewer": frozenset({"Explore", "Review", "Data quality", "Decisions"}),
    "administrator": frozenset({"Explore", "Maintain", "Mapping", "Ingest", "Review", "Data quality", "Administration", "Decisions"}),
}

READ_VERBS = ("get", "list", "search", "find", "count", "preview")
WRITE_VERBS = ("create", "update", "delete", "submit", "approve", "reject", "propose", "run", "export")


def roles_for(group: str) -> frozenset[str]:
    return frozenset(r for r, groups in ROLE_GROUPS.items() if group in groups)
