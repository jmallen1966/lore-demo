"""Settings, read from the environment and an optional .env at the repository root."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SEED_DIR = ROOT / "seed"
RECORDS_DIR = ROOT / "data" / "records"
STATE_DIR = ROOT / "data" / "state"
WEB_DIST = ROOT / "web" / "dist"


def _load_dotenv() -> None:
    path = ROOT / ".env"
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and value and key not in os.environ:
            os.environ[key] = value


_load_dotenv()


def env(name: str, default: str = "") -> str:
    value = os.environ.get(name, "").strip()
    return value or default


def api_key() -> str | None:
    """LORE_ANTHROPIC_API_KEY first, then ANTHROPIC_API_KEY. Never log the result."""
    return env("LORE_ANTHROPIC_API_KEY") or env("ANTHROPIC_API_KEY") or None


def model() -> str:
    return env("LORE_MODEL", "claude-sonnet-5-5")


def extractor_model() -> str:
    """The rule-building agents do the heavy lifting, so they default to Opus."""
    return env("LORE_EXTRACTOR_MODEL", "claude-opus-5-5")


def extractor_effort() -> str:
    return env("LORE_EXTRACTOR_EFFORT", "high")


def effort() -> str:
    return env("LORE_EFFORT", "medium")


def max_model_calls() -> int:
    return int(env("LORE_MAX_MODEL_CALLS", "4000"))


def concurrency() -> int:
    return int(env("LORE_CONCURRENCY", "6"))


def store_kind() -> str:
    return env("LORE_STORE", "local")


def vendor_b_adapter() -> str:
    return env("LORE_VENDOR_B_ADAPTER", "loop")


def db_path() -> Path:
    return STATE_DIR / "lore.db"
