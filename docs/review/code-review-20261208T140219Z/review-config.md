# Reviewer 2: configuration hidden in code (whole repository)

Independent review, 2026-12-08. Scope: `config.py`, README's variable table, `.env.example`, DESIGN.md's model and observability sections, every `config.env(...)` call site, gateway, model_route, telemetry, storage, cli, app, routes, every engine module that calls the gateway, conftest, Makefile, scripts/, deploy/, web.

**Headline: 55 distinct `LORE_*` names are read in code; `config.py` defines 7.** README documents 17, two of which (`LORE_TRIGGER_MODEL`, `LORE_SUMMARY_MODEL`) no longer exist. 40 names read in code are not in README; 23 are in no document at all. `config.env()` is called from 21 modules outside `config.py`. The rule "configuration comes from the environment" is honoured in letter (every value is overridable) and broken in spirit: the defaults, names and meanings live in module bodies.

## Findings, ranked

### 1. `config.py` is not the configuration surface — 21 modules read the environment directly — structural / config
| Module | Names read |
|---|---|
| `cli.py:25-27, 36, 39` | `HOST`, `PORT`, `DEMO_PASSCODE`, `LORE_S3_ENDPOINT`, `LORE_S3_BUCKET` |
| `communication/app.py:24, 27, 48` | `HOST` ×2, `DEMO_PASSCODE` |
| `communication/routes_traces.py:27` | `LORE_TRACES_URL` |
| `storage/s3.py:19-35` | `LORE_S3_ENDPOINT/REGION/ACCESS_KEY/SECRET_KEY/BUCKET/PREFIX` |
| `storage/graph.py:25, 31-32` | `LORE_GRAPH_NAME`, `LORE_FALKORDB_HOST/PORT` |
| `storage/estate_graph.py:19, 35, 127` | `LORE_ESTATE_GRAPH_NAME`, `LORE_FALKORDB_HOST/PORT`, `LORE_GRAPH_FAKE` |
| `storage/runbook_graph.py:18, 37, 113` | `LORE_RUNBOOK_GRAPH_NAME`, `LORE_FALKORDB_HOST/PORT`, `LORE_GRAPH_FAKE` |
| `storage/embed.py:21, 36` | `LORE_EMBED_MODEL`, `LORE_EMBED_FAKE` |
| `observability/telemetry.py:40, 44, 73, 80` | `LORE_OTEL`, `LORE_OTEL_ENDPOINT`, `LORE_ENVIRONMENT`, `LORE_OTEL_METRIC_INTERVAL_MS` |
| `engine/model_route.py:31, 43, 69` | `LORE_MODEL_ROUTE`, `LORE_BEDROCK_MODELS`, `LORE_BEDROCK_REGION` |
| `collection/ingest.py:370` | `LORE_STATEMENT_MODEL` |
| `engine/incident_types.py:40, 44` | `LORE_TYPES_THRESHOLD`, `LORE_TYPES_MODEL` |
| `engine/catalogue.py:287`, `summarize.py:30, 35` | `LORE_BRIEF_SAMPLE`, `LORE_BRIEF_MODEL`, `LORE_BRIEF_BATCH` |
| `engine/source_extract.py:34, 223, 340, 430, 491` | `LORE_SOURCE/GROUP/RENDER/GUARDRAILS/FORKS_MODEL` |
| `engine/incident_graph.py:36, 41` | `LORE_GRAPH_MODEL`, `LORE_REPLAY_MODEL` |
| `gates.py:25`, `procedure.py:21`, `audit.py:21`, `runbook.py:156`, `runbook_merge.py:46`, `interview.py:64`, `estate_build.py:45`, `adapter_builder.py:33`, `learn.py:42` | one `LORE_*_MODEL` each |
| `engine/onboarding.py:42-44` | `LORE_ONBOARD_RESEARCH/ADAPTER/QUESTIONS_MODEL` |

To answer "which model does the Learn tab use?" you open `learn.py`; "where is FalkorDB?" is answered in three files that each repeat the default. README drifts because nothing forces it to match.

### 2. Model ids are the most duplicated hidden setting: 27 `claude-*` defaults in 18 files — config
`claude-opus-5-5` ×13, `claude-sonnet-5-5` ×12, `claude-haiku-5-5` ×2, plus `scripts/gen_tickets.py:23`, `gen_source_facts.py:28`, `gen_itsi_readings.py:27`. Only 5 of the 24 engine model variables are in README. DESIGN.md's table documents 8 stages; the code has 24 model settings. A model deprecation means editing 18 files.

Alternative: one table in `config.py`, `MODELS = {job: default}`, `config.model(job)` reading `LORE_<JOB>_MODEL` else the table else `LORE_MODEL`. `/api/status` and a `lore config` command then have a real list to print.

### 3. README and DESIGN.md name variables the code does not read; `.env` carries one too — mechanical / config
`LORE_TRIGGER_MODEL` and `LORE_SUMMARY_MODEL` (README:27, DESIGN:544-545) are read nowhere; a user who sets them silently gets Haiku anyway. `.env` sets `LORE_VENDOR_B_ADAPTER`; no code reads it. `.env.example:11-12` comments a variable that is gone. DESIGN.md:537 says the replay runs on Sonnet; `incident_graph.py:41` defaults `LORE_REPLAY_MODEL` to Opus; `source_extract.py` (the other replay path) defaults to Sonnet.

### 4. `LORE_EFFORT` and `LORE_MODEL` are documented as defaults "for calls that do not set their own" but every call sets its own — config
All 18 `json_call` sites and all 7 raw `call` sites pass an explicit model and effort (`"medium"` ×23, `"low"` ×3). `LORE_EFFORT` changes nothing in any job; `LORE_MODEL` only affects `gateway.ping()` and the string `/api/status` shows, which therefore reports a model no job uses.

Alternative: delete `effort=` from every call site except the three `"low"` ones (23 one-token deletions).

### 5. `max_tokens` is a setting typed 25 times as literals — config
`MAX_TOKENS = 64000` defined identically in three modules and inline in four more; 48000, 32000, 16000 ×7, 8000 ×3, 4000, 2000, 32. None overridable; README silent. Either name them once in the gateway (`LONG`, `SHORT`, `CHAT`) or put them beside the model in the table: `"brief": ("claude-opus-5-5", 64000)`.

### 6. Retry and timeout policy hardcoded in two places with different numbers — config
`model_route.py` `max_retries: 8, timeout: 300.0`; `gateway.py:80, 91` `range(3)`, `sleep(20 * (attempt + 1))`. The SDK's 8 retries are invisible to `_reserve_call`; the gateway's 3 each reserve a call. `s3.py:23` `max_attempts: 5`, `db.py:25, 28` 30 s, `routes_traces.py:32` 10 s are fine as constants.

### 7. FalkorDB host and port typed three times; graph names derived in three files — duplicated / config
`graph.py:31-32`, `estate_graph.py:35`, `runbook_graph.py:37` each read `LORE_FALKORDB_HOST` (`127.0.0.1`) and `LORE_FALKORDB_PORT` (`6380`) and build a `FalkorDB(...)`. None of the five variables is in README; `6380` and `lore_demo` appear only in docstrings.

### 8. Server binding and passcode read in two modules, in neither case through config.py — config
`cli.py:25-27`, `app.py:24, 27, 48`: `HOST` typed 3 times, `PORT`, `DEMO_PASSCODE`. `scripts/run_demo.sh:22, 26` repeats the defaults in shell; `deploy/lore-demo.service:19-20` again; `web/vite.config.ts:8` for the dev proxy. The server reads `.env` through `config._load_dotenv()`; `run_demo.sh` probes `${PORT:-8000}` from the shell environment only.

### 9. Observability, S3 and traces: defaults and switches in module bodies, mostly undocumented — config
`telemetry.py:40` `LORE_OTEL` with off-values `("off","0","false","no")`; `:44` endpoint; `:73` `LORE_ENVIRONMENT` `demo`; `:80` metric interval 15000; `:33` `SERVICE = "lore-engine"`. `telemetry.py:71` **writes** `os.environ["ANTHROPIC_OPEN_TELEMETRY_TRACES_CONTENT_MODE"] = "metadata_only"` — the only env write in the codebase, overriding whatever the operator set; belongs next to `_load_dotenv()`. `s3.py:20` region default `us-east-1`; `:35` `LORE_S3_PREFIX` undocumented; bucket default `lore-demo` in `s3.py:34` and `cli.py:39`. `routes_traces.py:27` `http://127.0.0.1:16686`.

### 10. Ingest and catalogue tuning knobs: three documented, four not, all scattered — config
`LORE_TYPES_THRESHOLD` 0.8; `NEIGHBOURS = 50` (`incident_types.py:30`) and `NEIGHBOURS = 10` (`runbook_merge.py:37`), same name, different meaning; `LORE_BRIEF_SAMPLE` 20, `LORE_BRIEF_BATCH` 8 in DESIGN only; `SHORTLIST = 3`, `LINKS_SHOWN = 10`, `MOVED = 0.25`, `SHOWN = 10`, `FIXES = 2`, `MAX_STEPS = 8`, `range(4)` pause-turn resumes, `"max_uses": 8`, `MAX_BYTES = 2_000_000`, `hours=24, limit=50`. The ones that bound model-call cost (`NEIGHBOURS` ×2, `FIXES`, `MAX_STEPS`, `max_uses`, `range(4)`) are settings by the owner's rule; the presentation caps are fine where they are.

### 11. `onboarding.py:37` hardcodes a dated Anthropic tool version — config
`web_search_20260209`: a provider API version string outside gateway/model_route, the only provider-specific constant outside the "one door".

### 12. `scripts/gen_*.py` import a module deleted three weeks ago — mechanical
`from lore import llm` in three scripts; `engine/lore/llm.py` was deleted in `bc9c269`. All three fail at import; each carries its own `MODEL = "claude-sonnet-5-5"`; README:95 still advertises `gen_tickets.py`.

### 13. Test-only switches are settings nobody can discover — config
`LORE_GRAPH_FAKE` (three graph modules), `LORE_EMBED_FAKE` (`embed.py:36`); `conftest.py:5` writes `LORE_OTEL=off` at import. None in README.

### 14. Lake and record paths: mostly fine, one duplication
`config.py:8-11` owns four path constants (good). But `ROOT / "data" / "faux"` is typed in four clients; `Path(__file__).resolve().parents[1] / "prompts"` in 14–16 modules; `STATE_DIR / "lake"` five times in `lake.py`; `STATE_DIR / "telemetry"` twice.

### 15. Fine as constants (for the record)
Sentinel dates, fixture dates, faux-source URL templates, `experts.DEMO` seed data, `embed.MODEL/DIMENSION` (though `LORE_EMBED_MODEL` without a matching dimension would break at `embed.py:43`), web poll intervals (same idea typed five ways), localStorage keys and header names, `vite.config.ts`, `deploy/` ports.

## Grouped summary
**(a) Undocumented env reads** (37; * = in no document at all): `LORE_ADAPTER_MODEL*`, `LORE_BEDROCK_MODELS`, `LORE_BEDROCK_REGION`, `LORE_BRIEF_BATCH`, `LORE_BRIEF_SAMPLE`, `LORE_EMBED_FAKE*`, `LORE_EMBED_MODEL*`, `LORE_ENVIRONMENT*`, `LORE_ESTATE_GRAPH_NAME*`, `LORE_ESTATE_MODEL*`, `LORE_FALKORDB_HOST*`, `LORE_FALKORDB_PORT*`, `LORE_FORKS_MODEL*`, `LORE_GRAPH_FAKE*`, `LORE_GRAPH_MODEL*`, `LORE_GRAPH_NAME*`, `LORE_GROUP_MODEL`, `LORE_GUARDRAILS_MODEL*`, `LORE_INTERVIEW_MODEL`, `LORE_LEARN_MODEL*`, `LORE_MERGE_MODEL*`, `LORE_MODEL_ROUTE`, `LORE_ONBOARD_ADAPTER_MODEL*`, `LORE_ONBOARD_QUESTIONS_MODEL*`, `LORE_ONBOARD_RESEARCH_MODEL*`, `LORE_OTEL`, `LORE_OTEL_ENDPOINT`, `LORE_OTEL_METRIC_INTERVAL_MS*`, `LORE_RENDER_MODEL`, `LORE_REPLAY_MODEL*`, `LORE_RUNBOOK_GRAPH_NAME*`, `LORE_RUNBOOK_MODEL*`, `LORE_S3_PREFIX*`, `LORE_SOURCE_MODEL`, `LORE_STATEMENT_MODEL*`, `LORE_TRACES_URL`, `LORE_TYPES_THRESHOLD*`; plus `HOST`/`PORT`/`DEMO_PASSCODE` documented but not in config.py. Documented but dead: `LORE_TRIGGER_MODEL`, `LORE_SUMMARY_MODEL`, `LORE_VENDOR_B_ADAPTER`.

**(b) Hardcoded values that should be settings:** 25 `max_tokens` literals; `max_retries=8`, `timeout=300.0`; gateway `range(3)` / 20 s; `web_search_20260209`, `max_uses: 8`, `range(4)`; `NEIGHBOURS` 50/10; `FIXES = 2`; `MAX_STEPS = 8`; `effort="medium"` ×23; `MODEL` in three scripts; the `ANTHROPIC_OPEN_TELEMETRY_TRACES_CONTENT_MODE` write.

**(c) Duplicated constants:** model ids ×27; `64000` ×7; `16000` ×7; `127.0.0.1` ×8; `6380` ×3; port `8000` ×5; bucket `lore-demo` ×2; prompts path ×14–16; faux path ×4; lake path ×5; web poll intervals ×5.

## Proposed shape for `config.py`
One module, no classes, functions grouped by the layer they serve; every function has a README row; defaults appear exactly once in the repository.

```python
# paths (as today, plus the four that are retyped)
ROOT, SEED_DIR, RECORDS_DIR, STATE_DIR, WEB_DIST
PROMPTS_DIR, FAUX_DIR, LAKE_DIR, TELEMETRY_DIR
def db_path() -> Path

# keys and the model route
def api_key() -> str | None
def model_route() -> str            # LORE_MODEL_ROUTE
def bedrock_region() -> str | None
def bedrock_models() -> dict[str, str]

# models: one table, one accessor
MODELS: dict[str, tuple[str, int]] = {   # job -> (default model, max_tokens)
    "statement": ("claude-haiku-5-5", 2000), ..., "learn": ("claude-opus-5-5", 48000), ...
}
def model(job: str) -> str          # LORE_<JOB>_MODEL, else the table, else LORE_MODEL
def max_tokens(job: str) -> int     # LORE_<JOB>_MAX_TOKENS, else the table
def effort() -> str                 # LORE_EFFORT (callers stop passing their own)
def max_model_calls() -> int
def model_timeout_s() -> float      # 300
def model_retries() -> int          # 8
def web_search_tool() -> dict

# limits that bound model-call cost
def brief_batch(), brief_sample(), types_threshold(), type_neighbours(), merge_neighbours(), adapter_fixes(), interview_max_steps()

# storage
def store_kind(), s3() -> dict, falkordb() -> tuple[str, int], graph_name(kind), fake_graph(), fake_embed(), embed_model()

# server
def host(), port(), passcode(), is_local()

# observability
def otel_enabled(), otel_endpoint(), otel_environment(), otel_metric_interval_ms(), traces_url()
# and the one env write, done here beside _load_dotenv()
```
Modules that would change: 26 engine modules plus three scripts, conftest, README, `.env.example`. Roughly 150 lines removed, 60 added.

## Verdict
Every value is reachable from the environment, the `.env` loader is 15 clear lines, the path constants are the right idea, and each per-job model function carries a docstring saying why that model. The disease is config with no home: `config.py` holds 7 of 55 settings, so each module grew its own `model()`, `MAX_TOKENS` and prompts path, and README was never forced to follow. `effort="medium"` on every call makes the one documented default a no-op, and `/api/status` reports a model nothing uses. The web side is clean; the deploy files are fine; the three generation scripts are broken.

## Five changes with the biggest payoff
1. Move every `config.env` read into `config.py` with the shape above; one `MODELS` table replaces 24 `model()` helpers. ~26 modules, net −90 lines.
2. Regenerate README's variable table from `config.py` (a `lore config` command); delete the three dead names.
3. Make `LORE_EFFORT` real: drop `effort="medium"` from 23 call sites.
4. Add `PROMPTS_DIR`, `FAUX_DIR`, `LAKE_DIR`, `TELEMETRY_DIR`; delete the 14 `Path(__file__)...` lines.
5. Fix or delete `scripts/gen_*.py`.

## Could not judge without running
Whether `run_demo.sh`'s `${PORT:-8000}` disagrees with a `PORT` set only in `.env`; whether any `LORE_EMBED_MODEL` other than MiniLM works given the fixed dimension; how the two retry layers count against the cap under real rate limiting; whether Bedrock accepts the web-search tool.
