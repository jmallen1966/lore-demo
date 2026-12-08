"""Settings: the one module that reads the environment (and an optional .env at the repository root).

Every setting is in SETTINGS or JOBS below, with its default and what it does; nothing else in Lore reads the
environment. `lore config` prints them with their current values; `lore config --markdown` and `--env` print the
README table and .env.example, which a test keeps current. A real environment variable wins over .env.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RECORDS_DIR = ROOT / "data" / "records"
FAUX_DIR = ROOT / "data" / "faux"
STATE_DIR = ROOT / "data" / "state"
PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"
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
# The Anthropic SDK records a span of its own for every call (HTTP status, request id, time to first token), metadata
# only unless this says otherwise; Lore holds it to metadata only, whatever the environment says.
os.environ["ANTHROPIC_OPEN_TELEMETRY_TRACES_CONTENT_MODE"] = "metadata_only"


# ---------------------------------------------------------------- the model jobs

# Each model call belongs to one job. A job's model, reply cap (max tokens) and reasoning effort are set here and
# overridden with LORE_<JOB>_MODEL, LORE_<JOB>_MAX_TOKENS and LORE_<JOB>_EFFORT (the job's name in upper case).
JOBS: dict[str, tuple[str, int, str, str]] = {   # job: (model, max tokens, effort, what it does)
    "statement": ("claude-haiku-5-5", 2000, "low", "At ingest: the ticket's statement for the similarity search."),
    "source": ("claude-sonnet-5-5", 64000, "medium", "The replay: one source's record read into events."),
    "group": ("claude-sonnet-5-5", 64000, "medium", "The replay: records of the same act grouped."),
    "render": ("claude-sonnet-5-5", 64000, "medium", "The replay rendered for people."),
    "guardrails": ("claude-sonnet-5-5", 64000, "medium", "The guardrails an incident shows."),
    "forks": ("claude-sonnet-5-5", 64000, "medium", "The forks of an incident."),
    "replay": ("claude-opus-5-5", 64000, "medium", "The replay written step by step from the incident's records."),
    "merge": ("claude-opus-5-5", 16000, "medium", "The merge queue: which runbook an incident joins, and the match."),
    "estate": ("claude-opus-5-5", 32000, "medium", "The estate: records matched across sources, facts settled, measures."),
    "adapter": ("claude-opus-5-5", 64000, "medium", "A source's adapter, written from a pull."),
    "learn": ("claude-opus-5-5", 48000, "medium", "Learn: each step of a replay placed on the estate, and the chat about it."),
    "things": ("claude-opus-5-5", 16000, "medium", "Learn: a replay's referenced things grouped and placed."),
    "onboard_research": ("claude-sonnet-5-5", 16000, "medium", "Onboarding: research on how a source is framed."),
    "onboard_adapter": ("claude-sonnet-5-5", 64000, "medium", "Onboarding: the adapter drafted from the sample."),
    "onboard_questions": ("claude-sonnet-5-5", 16000, "medium", "Onboarding: the questions only the person can settle."),
}


def _job(job: str) -> tuple[str, int, str, str]:
    if job not in JOBS:
        raise KeyError(f"no model job named {job!r}; add it to config.JOBS")
    return JOBS[job]


def model(job: str | None = None) -> str:
    """The job's model; with no job, LORE_MODEL."""
    if job is None:
        return env("LORE_MODEL", "claude-sonnet-5-5")
    return env(f"LORE_{job.upper()}_MODEL", _job(job)[0])


def max_tokens(job: str) -> int:
    return int(env(f"LORE_{job.upper()}_MAX_TOKENS", str(_job(job)[1])))


def effort(job: str | None = None) -> str:
    """The job's reasoning effort; with no job, LORE_EFFORT."""
    base = env("LORE_EFFORT", "medium")
    if job is None:
        return base
    return env(f"LORE_{job.upper()}_EFFORT", _job(job)[2] if _job(job)[2] != "medium" else base)


# ---------------------------------------------------------------- every other setting

# name: (default, what it does). A default of None means no default; a value starting with "<" is described, not literal.
SETTINGS: dict[str, tuple[str | None, str]] = {
    # the key and the route to the models
    "LORE_ANTHROPIC_API_KEY": (None, "The Anthropic API key (required). If unset, ANTHROPIC_API_KEY is used. Never printed or logged."),
    "LORE_MODEL_ROUTE": ("anthropic", "How models are reached: `anthropic` (the Anthropic API) or `bedrock` (Amazon Bedrock; needs `engine[bedrock]`). A job's model is the same on either."),
    "LORE_BEDROCK_REGION": (None, "For the bedrock route: the AWS region."),
    "LORE_BEDROCK_MODELS": ("{}", "For the bedrock route: each model's Bedrock model ID or inference profile, as JSON ({\"claude-opus-5-5\": \"...\"}). A model with no entry is refused."),
    "LORE_MODEL": ("claude-sonnet-5-5", "The model for a call outside the jobs table (`lore ping`)."),
    "LORE_EFFORT": ("medium", "Reasoning effort for every job that does not set its own: low, medium or high."),
    "LORE_MAX_MODEL_CALLS": ("4000", "Hard cap on model calls, counted across every process. When reached, the interface says so and no further calls are made."),
    "LORE_MODEL_RETRIES": ("8", "Retries the model client makes on a failed call, with backoff."),
    "LORE_MODEL_TIMEOUT_S": ("300", "Seconds a model call may take before the client gives up."),
    # storage
    "LORE_STORE": ("local", "Record store: `s3`, the RustFS lake the demo serves from (run `make upload-lake` once; `lore serve` stops if the lake is unreachable), or `local` (`data/records/`). `make test` always uses `local`."),
    "LORE_S3_ENDPOINT": (None, "The S3-compatible lake for LORE_STORE=s3 (here, lore-coldstart's RustFS at http://127.0.0.1:9000)."),
    "LORE_S3_REGION": ("us-east-1", "The lake's region."),
    "LORE_S3_BUCKET": ("lore-demo", "The lake's bucket."),
    "LORE_S3_PREFIX": ("", "A prefix under the bucket, when the bucket is shared."),
    "LORE_S3_ACCESS_KEY": (None, "The lake's access key."),
    "LORE_S3_SECRET_KEY": (None, "The lake's secret key."),
    "LORE_FALKORDB_HOST": ("127.0.0.1", "FalkorDB, which holds the graphs."),
    "LORE_FALKORDB_PORT": ("6380", "FalkorDB's port."),
    "LORE_GRAPH_NAME": ("lore_demo", "The incidents graph in FalkorDB."),
    "LORE_ESTATE_GRAPH_NAME": ("<LORE_GRAPH_NAME>_estate", "The estate graph in FalkorDB."),
    "LORE_RUNBOOK_GRAPH_NAME": ("<LORE_GRAPH_NAME>_runbooks", "The runbooks graph in FalkorDB."),
    "LORE_GRAPH_FAKE": ("", "Set to anything: in-memory graphs instead of FalkorDB (tests)."),
    "LORE_EMBED_MODEL": ("sentence-transformers/all-MiniLM-L6-v2", "The local embedding model (fastembed). Its vectors must be 384 wide."),
    "LORE_EMBED_FAKE": ("", "Set to anything: deterministic fake vectors instead of the embedding model (tests)."),
    # the server
    "HOST": ("127.0.0.1", "Address the server binds to. Anything other than localhost requires DEMO_PASSCODE."),
    "PORT": ("8000", "Port for the interface and the API (one process, one port)."),
    "DEMO_PASSCODE": (None, "Required when HOST is not localhost. Every request that starts model calls or deletes output must then carry it (the interface asks for it in the top bar)."),
    # observability
    "LORE_OTEL": ("on", "Traces, metrics and logs: `on`, or `off` for none."),
    "LORE_OTEL_ENDPOINT": (None, "OTLP over HTTP to a Collector (here the Splunk OpenTelemetry Collector in deploy/otel/, http://127.0.0.1:4319). Unset: JSON lines under data/state/telemetry/."),
    "LORE_OTEL_METRIC_INTERVAL_MS": ("15000", "How often metrics are exported."),
    "LORE_ENVIRONMENT": ("demo", "The deployment environment name on every signal."),
    "LORE_TRACES_URL": ("http://127.0.0.1:16686", "The Jaeger-compatible API the Traces tab reads."),
}
SECRET = ("KEY", "SECRET", "PASSCODE")   # settings `lore config` never prints the value of


def env(name: str, default: str = "") -> str:
    value = os.environ.get(name, "").strip()
    return value or default


def setting(name: str) -> str:
    """The setting's value, or its default (an empty string when it has none)."""
    return env(name, SETTINGS[name][0] or "")


def api_key() -> str | None:
    """LORE_ANTHROPIC_API_KEY first, then ANTHROPIC_API_KEY. Never log the result."""
    return env("LORE_ANTHROPIC_API_KEY") or env("ANTHROPIC_API_KEY") or None


def model_route() -> str:
    return setting("LORE_MODEL_ROUTE").lower()


def bedrock_region() -> str | None:
    return setting("LORE_BEDROCK_REGION") or None


def bedrock_models() -> dict[str, str]:
    """LORE_BEDROCK_MODELS parsed; a ValueError names the fault."""
    try:
        return json.loads(setting("LORE_BEDROCK_MODELS"))
    except json.JSONDecodeError as e:
        raise ValueError(f"LORE_BEDROCK_MODELS is not JSON: {e}") from None


def max_model_calls() -> int:
    return int(setting("LORE_MAX_MODEL_CALLS"))


def model_retries() -> int:
    return int(setting("LORE_MODEL_RETRIES"))


def model_timeout_s() -> float:
    return float(setting("LORE_MODEL_TIMEOUT_S"))


def store_kind() -> str:
    return setting("LORE_STORE")


def s3() -> dict[str, str]:
    """The lake's endpoint, region, bucket, prefix, access_key and secret_key."""
    return {k.lower(): setting(f"LORE_S3_{k}") for k in ("ENDPOINT", "REGION", "BUCKET", "PREFIX", "ACCESS_KEY", "SECRET_KEY")}


def falkordb() -> tuple[str, int]:
    return setting("LORE_FALKORDB_HOST"), int(setting("LORE_FALKORDB_PORT"))


def graph_name(kind: str = "incidents") -> str:
    """The FalkorDB graph for `incidents`, `estate` or `runbooks`."""
    base = setting("LORE_GRAPH_NAME")
    if kind == "incidents":
        return base
    if kind not in ("estate", "runbooks"):
        raise KeyError(f"no graph named {kind!r}")
    return env(f"LORE_{kind.upper().rstrip('S')}_GRAPH_NAME", f"{base}_{kind}")


def fake_graph() -> bool:
    return bool(setting("LORE_GRAPH_FAKE"))


def embed_model() -> str:
    return setting("LORE_EMBED_MODEL")


def fake_embed() -> bool:
    return bool(setting("LORE_EMBED_FAKE"))


def db_path() -> Path:
    return STATE_DIR / "lore.db"


def lake_dir() -> Path:
    """The local lake (LORE_STORE=local)."""
    return STATE_DIR / "lake"


def telemetry_dir() -> Path:
    """Where traces, metrics and logs go as JSON lines when no Collector is set."""
    return STATE_DIR / "telemetry"


def host() -> str:
    return setting("HOST")


def port() -> int:
    return int(setting("PORT"))


def passcode() -> str:
    return setting("DEMO_PASSCODE")


def is_local() -> bool:
    return host() in ("127.0.0.1", "localhost", "::1")


def otel_enabled() -> bool:
    return setting("LORE_OTEL").lower() not in ("off", "0", "false", "no")


def otel_endpoint() -> str:
    return setting("LORE_OTEL_ENDPOINT").rstrip("/")


def otel_metric_interval_ms() -> int:
    return int(setting("LORE_OTEL_METRIC_INTERVAL_MS"))


def environment() -> str:
    return setting("LORE_ENVIRONMENT")


def traces_url() -> str:
    return setting("LORE_TRACES_URL").rstrip("/")


# ---------------------------------------------------------------- what is set, for `lore config`

def job_overrides() -> list[str]:
    """Every LORE_<JOB>_MODEL, _MAX_TOKENS and _EFFORT name the jobs table accepts."""
    return [f"LORE_{j.upper()}_{s}" for j in JOBS for s in ("MODEL", "MAX_TOKENS", "EFFORT")]


def names() -> set[str]:
    """Every name Lore reads from the environment."""
    return set(SETTINGS) | set(job_overrides()) | {"ANTHROPIC_API_KEY"}


def describe() -> list[dict]:
    """Each setting: name, default, current value (secrets shown as set or unset) and what it does."""
    out = []
    for name, (default, about) in SETTINGS.items():
        raw = env(name)
        secret = any(s in name for s in SECRET)
        current = ("(set)" if raw else "(unset)") if secret else (raw or default or "")
        out.append({"name": name, "default": default if default is not None else "", "current": current,
                    "set": bool(raw), "about": about})
    return out
