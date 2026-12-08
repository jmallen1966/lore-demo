"""Fixed test users for development. The token is the user's name. Refuses to load outside development mode."""
from __future__ import annotations

from app.core.ports.identity import Principal
from app.shared import config

USERS: dict[str, Principal] = {
    "dev-viewer": Principal("dev-viewer", ("viewer",)),
    "dev-editor": Principal("dev-editor", ("editor",)),
    "dev-reviewer": Principal("dev-reviewer", ("reviewer",)),
    "dev-admin": Principal("dev-admin", ("administrator",)),
}


class DevIdentity:
    def __init__(self) -> None:
        env = config.environment()
        if env != "development":
            raise RuntimeError(f"the development identity stub cannot run with LORE_ENV={env}")

    def verify(self, token: str) -> Principal | None:
        return USERS.get(token)
