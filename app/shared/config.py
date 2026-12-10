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
    return int(get("LORE_ASSISTANT_MAX_TOKENS", "16384"))   # a mapping draft is one large tool call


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


def object_store() -> str:
    """Which ObjectStore adapter: s3 or fake. Tests pin fake; the demo's .env says s3."""
    return get("LORE_OBJECT_STORE", "fake")


def graph_store() -> str:
    """Which GraphStore adapter: falkordb or fake. Tests pin fake."""
    return get("LORE_GRAPH_STORE", "fake")


def falkordb() -> dict[str, str | int]:
    """FalkorDB, which holds the graph. The app's graph is its own, never the prototype's estate graph."""
    return {"host": get("LORE_FALKORDB_HOST", "127.0.0.1"), "port": int(get("LORE_FALKORDB_PORT", "6380")),
            "graph": get("LORE_GRAPH_NAME", "lore")}


def s3() -> dict[str, str | None]:
    """The S3-compatible lake. The sources area is read under sources/; the app's workspace under workspace/."""
    return {"endpoint": get("LORE_S3_ENDPOINT"), "region": os.environ.get("LORE_S3_REGION"),
            "bucket": get("LORE_S3_BUCKET"), "access_key": get("LORE_S3_ACCESS_KEY"),
            "secret_key": get("LORE_S3_SECRET_KEY")}


def api_port() -> int:
    return int(get("LORE_API_PORT", "8030"))


def cors_origins() -> list[str]:
    """Origins other than the front door that may call the assistant and the API from a browser-like client: the
    desktop window's own origin. Space separated; empty allows none."""
    return [o for o in get("LORE_CORS_ORIGINS", "tauri://localhost http://tauri.localhost https://tauri.localhost").split() if o]
