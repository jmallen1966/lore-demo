"""Settings, read from the environment (and a .env file at the repo root, if present). Names only here; no values."""
from __future__ import annotations

import os
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]


def _load_dotenv() -> None:
    """The repo's .env, unless LORE_LOAD_DOTENV=0: the tests set that, so a suite never reaches a live store or
    server by forgetting one pin."""
    f = _ROOT / ".env"
    if os.environ.get("LORE_LOAD_DOTENV", "1") == "0" or not f.exists():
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
    """Which ModelProvider adapter the assistant uses: fake (the default; calls no model) or claude."""
    return get("LORE_ASSISTANT_PROVIDER", "fake")


def assistant_max_iterations() -> int:
    return int(get("LORE_ASSISTANT_MAX_ITERATIONS", "8"))


def anthropic_api_key() -> str | None:
    """LORE_ANTHROPIC_API_KEY first, then ANTHROPIC_API_KEY. Never log the result."""
    return os.environ.get("LORE_ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_API_KEY") or None


def assistant_model() -> str:
    """The model the assistant calls. A setting, never code; the user picks it."""
    return get("LORE_ASSISTANT_MODEL", "claude-sonnet-5-5")


def assistant_effort() -> str:
    """How hard the model thinks per call: low, medium or high. Medium until the evaluation set says otherwise."""
    return get("LORE_ASSISTANT_EFFORT", "medium")


def assistant_max_tokens() -> int:
    return int(get("LORE_ASSISTANT_MAX_TOKENS", "16384"))   # a mapping draft is one large tool call


def replay_model() -> str:
    """The model the replay job calls, one call per incident. A setting; the user picks it."""
    return get("LORE_REPLAY_MODEL", "claude-opus-5-5")


def replay_effort() -> str:
    return get("LORE_REPLAY_EFFORT", "medium")


def replay_max_tokens() -> int:
    return int(get("LORE_REPLAY_MAX_TOKENS", "64000"))   # thinking counts toward the cap; the replay itself is a few thousand tokens


def mapping_model() -> str:
    """The model the mapping job calls, only for what code cannot decide: the gaps between a template and a pull, a
    whole mapping with no template, a fix, a change. A setting; the user picks it."""
    return get("LORE_MAPPING_MODEL", "claude-opus-5-5")


def mapping_effort() -> str:
    return get("LORE_MAPPING_EFFORT", "medium")


def mapping_max_tokens() -> int:
    return int(get("LORE_MAPPING_MAX_TOKENS", "64000"))   # thinking counts toward the cap; a whole mapping is a few thousand tokens


def load_model() -> str:
    """The replay-load assistant's model: the chat that walks an approved replay onto the graph with the expert,
    line by line, through the tool loop. A setting; the user picks it."""
    return get("LORE_LOAD_MODEL", "claude-sonnet-5-5")


def load_effort() -> str:
    return get("LORE_LOAD_EFFORT", "medium")


def load_max_tokens() -> int:
    return int(get("LORE_LOAD_MAX_TOKENS", "16000"))


def judge_model() -> str:
    """The model the judging pass calls, one call per batch of pairs the match rules put together that nobody has
    judged. A setting; the user picks it."""
    return get("LORE_JUDGE_MODEL", "claude-opus-5-5")


def judge_effort() -> str:
    return get("LORE_JUDGE_EFFORT", "medium")


def judge_max_tokens() -> int:
    return int(get("LORE_JUDGE_MAX_TOKENS", "64000"))   # thinking counts toward the cap; the judgements are two lines a pair


def mcp_url() -> str | None:
    """Where the assistant finds the MCP server. Unset means no tools."""
    return os.environ.get("LORE_MCP_URL") or None


def mcp_port() -> int:
    return int(get("LORE_MCP_PORT", "8020"))


def environment() -> str:
    """development or production. The development identity stub loads only in development; a missing setting means
    production, so a deployment that forgets the line fails closed."""
    return get("LORE_ENV", "production")


def client_id() -> str:
    """This deployment's client. One deployment per client, so it is a setting."""
    return get("LORE_CLIENT_ID", "demo")


def lake_config() -> str:
    """LORE_LAKE_CONFIG: the lake file, every dataset Lore reads and what it is (lake.toml.example is the demo's).
    Empty means no datasets, which only the fakes and the tests want."""
    return get("LORE_LAKE_CONFIG", "")


def object_store() -> str:
    """Which ObjectStore adapter: s3 or fake (the default). Tests pin fake; the demo's .env says s3."""
    return get("LORE_OBJECT_STORE", "fake")


def audit_sink() -> str:
    """Which AuditSink adapter: file (the default) or fake. Tests pin fake."""
    return get("LORE_AUDIT_SINK", "file")


def settings_file() -> str:
    """LORE_SETTINGS: the settings file, Lore's own non-secret settings (lore.toml.example is the demo's). Empty means
    the defaults."""
    return get("LORE_SETTINGS", "")


def graph_store() -> str:
    """Which GraphStore adapter: falkordb or fake (the default). Tests pin fake."""
    return get("LORE_GRAPH_STORE", "fake")


def vector_store() -> str:
    """Which VectorStore adapter: falkordb or fake (the default). Tests pin fake."""
    return get("LORE_VECTOR_STORE", "fake")


def embedder() -> str:
    """Which Embedder adapter: trigram (the default, lexical, in code) or minilm (all-MiniLM-L6-v2 in process).
    Tests pin trigram."""
    return get("LORE_EMBEDDER", "trigram")


def embed_cache() -> str:
    """Where the minilm embedder's model files are read from; blank means fastembed's own default directory."""
    return get("LORE_EMBED_CACHE", "")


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


def bind() -> str:
    """The address the services listen on: this machine only by default; 0.0.0.0 inside a container."""
    return get("LORE_BIND", "127.0.0.1")


def assistant_port() -> int:
    return int(get("LORE_ASSISTANT_PORT", "8010"))


def api_url() -> str:
    """Where the assistant's page forwards the canvas's operation calls: the core's HTTP API."""
    return get("LORE_API_URL", "http://127.0.0.1:8030")


def assistant_url() -> str:
    """Where a channel process finds the conversation service: the assistant's root, as make assistant-serve runs it."""
    return get("LORE_ASSISTANT_URL", "http://127.0.0.1:8010")


def slack() -> dict[str, str]:
    """For the Slack channel process: the bot token (xoxb-) and the app-level token (xapp-) of the installed Slack app.
    Empty means the process refuses to start. Never printed or logged."""
    return {"bot_token": get("LORE_SLACK_BOT_TOKEN", ""), "app_token": get("LORE_SLACK_APP_TOKEN", "")}


def ui_dir() -> str:
    """The panel's built page, served by the assistant under /lore-ui/ when the folder exists."""
    return get("LORE_UI_DIR", "ui/dist")


def mcp_allowed_hosts() -> list[str]:
    """Host names, with port, the MCP server accepts requests for besides this machine's own: how the assistant
    names it inside a container network (deploy/box sets core:8020). Space separated; empty keeps the SDK's
    localhost-only guard."""
    return get("LORE_MCP_ALLOWED_HOSTS", "").split()


def identity() -> str:
    """Who verifies tokens: `stub` (fixed development users; refuses to run as production) or `entra` (Microsoft
    Entra ID, the tenant and app below)."""
    return get("LORE_IDENTITY", "stub")


def entra() -> dict[str, str]:
    """For LORE_IDENTITY=entra: the tenant id and the app registration's client id, which is the audience of the
    tokens Lore accepts and the id the panel signs in with."""
    return {"tenant": get("LORE_ENTRA_TENANT", ""), "client_id": get("LORE_ENTRA_CLIENT_ID", "")}
