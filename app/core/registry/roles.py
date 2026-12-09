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
}

ROLE_GROUPS: dict[str, frozenset[str]] = {
    "viewer": frozenset({"Explore"}),
    "editor": frozenset({"Explore", "Maintain", "Data quality"}),
    "reviewer": frozenset({"Explore", "Review", "Data quality"}),
    "administrator": frozenset({"Explore", "Mapping", "Ingest", "Review", "Administration"}),
}

READ_VERBS = ("get", "list", "search", "find", "count", "preview")
WRITE_VERBS = ("create", "update", "delete", "submit", "approve", "reject", "propose", "run", "export")


def roles_for(group: str) -> frozenset[str]:
    return frozenset(r for r, groups in ROLE_GROUPS.items() if group in groups)
