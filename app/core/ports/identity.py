"""The IdentityProvider port: verify a token; return who it is and their roles. Roles come from the provider's
groups, never from a user list in the app."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Principal:
    user_id: str
    roles: tuple[str, ...]


class IdentityProvider(Protocol):
    def verify(self, token: str) -> Principal | None:
        """The principal for a genuine, unexpired token addressed to Lore; None for anything else."""
        ...
