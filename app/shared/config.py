"""Settings, read from the environment (and a .env file at the repo root, if present). Names only here; no values."""
from __future__ import annotations

import os
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]


def _load_dotenv() -> None:
    f = _ROOT / ".env"
    if not f.exists():
        return
    for line in f.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_dotenv()


def get(name: str, default: str | None = None) -> str:
    v = os.environ.get(name, default)
    if v is None:
        raise KeyError(f"{name} is not set")
    return v


def assistant_provider() -> str:
    """Which ModelProvider adapter the assistant uses: fake (default until the Claude adapter exists)."""
    return get("LORE_ASSISTANT_PROVIDER", "fake")


def assistant_max_iterations() -> int:
    return int(get("LORE_ASSISTANT_MAX_ITERATIONS", "8"))


def anthropic_api_key() -> str | None:
    """LORE_ANTHROPIC_API_KEY first, then ANTHROPIC_API_KEY. Never log the result."""
    return os.environ.get("LORE_ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_API_KEY") or None


def assistant_model() -> str:
    """The model the assistant calls. A setting, never code; the user picks it."""
    return get("LORE_ASSISTANT_MODEL", "claude-sonnet-5-5")


def assistant_max_tokens() -> int:
    return int(get("LORE_ASSISTANT_MAX_TOKENS", "4096"))


def mcp_url() -> str | None:
    """Where the assistant finds the MCP server. Unset means no tools."""
    return os.environ.get("LORE_MCP_URL") or None


def mcp_port() -> int:
    return int(get("LORE_MCP_PORT", "8020"))


def environment() -> str:
    """development or production. The development identity stub loads only in development."""
    return get("LORE_ENV", "development")


def client_id() -> str:
    """This deployment's client. One deployment per client, so it is a setting."""
    return get("LORE_CLIENT_ID", "demo")
