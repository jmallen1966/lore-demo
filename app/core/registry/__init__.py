"""The operation registry: one definition per operation, looked up by name."""
from __future__ import annotations

from .operation import PROPOSAL, NamedError, Operation, OutputBudget
from .roles import GROUPS, ROLES, ROLE_GROUPS, roles_for

__all__ = ["NamedError", "Operation", "OutputBudget", "PROPOSAL", "GROUPS", "ROLES", "ROLE_GROUPS", "Registry", "roles_for"]


class Registry:
    def __init__(self) -> None:
        self._ops: dict[str, Operation] = {}

    def register(self, op: Operation) -> Operation:
        if op.name in self._ops:
            raise ValueError(f"{op.name} is already registered")
        self._ops[op.name] = op
        return op

    def get(self, name: str) -> Operation | None:
        return self._ops.get(name)

    def check_links(self) -> None:
        """Every name a tool's leads_to carries is a registered tool other than itself; a build with a dangling
        name fails here rather than silently loading nothing."""
        for op in self._ops.values():
            for name in op.leads_to:
                if name == op.name or name not in self._ops:
                    raise ValueError(f"{op.name}: leads_to names {name!r}, which is not another registered tool")

    def all(self) -> list[Operation]:
        return list(self._ops.values())

    def for_roles(self, roles: tuple[str, ...] | frozenset[str]) -> list[Operation]:
        """The operations a caller with these roles may run."""
        return [op for op in self._ops.values() if op.allowed_roles & set(roles)]

    def for_model(self, roles: tuple[str, ...] | frozenset[str]) -> list[Operation]:
        """The static tool list for a model acting for a caller with these roles: panel-only operations left out."""
        return [op for op in self.for_roles(roles) if op.exposure == "model"]

    def __len__(self) -> int:
        return len(self._ops)
