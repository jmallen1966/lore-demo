# Lore demo

**Synthetic data.** Lore learns how an on-call team actually handles a kind of incident, from the
records its past incidents left behind (the monitoring episode, the ServiceNow ticket, the paging
timeline and the Slack channel), and turns that into a virtual runbook: the team's procedure as
practised, with branches, guardrail candidates and the evidence behind every line. The incident history
is invented; the model calls and the code are real.

The design is in [DESIGN.md](DESIGN.md); the evidence behind the main decisions is in
[docs/review/](docs/review/).

## Set the environment

Copy `.env.example` to `.env` and set the key. `.env` is gitignored; real environment variables win
over it.

```bash
cp .env.example .env
chmod 600 .env
# then edit .env and set LORE_ANTHROPIC_API_KEY
```

| Variable | Default | What it does |
| --- | --- | --- |
| `LORE_ANTHROPIC_API_KEY` | (required) | The Anthropic API key the demo uses. If unset, `ANTHROPIC_API_KEY` is used. Never printed or logged. |
| `ANTHROPIC_API_KEY` | | Fallback key. |
| `LORE_MODEL` | `claude-sonnet-5-5` | Default model for calls that do not set their own. Each stage's model is in DESIGN.md ("Which model does what") and overridable with `LORE_TRIGGER_MODEL`, `LORE_TYPES_MODEL`, `LORE_SUMMARY_MODEL`, `LORE_BRIEF_MODEL`, `LORE_GATES_MODEL`, `LORE_PROCEDURE_MODEL` and `LORE_AUDIT_MODEL`. |
| `LORE_EFFORT` | `medium` | Default reasoning effort. Part of the cache key. |
| `LORE_MAX_MODEL_CALLS` | `4000` | Hard cap on model calls, counted across every process. When reached, the interface says so and no further calls are made. |
| `LORE_STORE` | `local` (`.env`: `s3`) | Record store: `s3`, the RustFS lake, which the demo serves from (run `make upload-lake` once; `lore serve` stops with a message if the lake is unreachable), or `local` (`data/records/`). `make test` always uses `local`; `make test-lake` runs the suite against the lake. |
| `HOST` | `127.0.0.1` | Address the server binds to. Anything other than localhost requires `DEMO_PASSCODE`. |
| `PORT` | `8000` | Port for the interface and the API (one process, one port). |
| `DEMO_PASSCODE` | | Required when `HOST` is not localhost. Every request that starts model calls or deletes output must then carry it (the interface asks for it in the top bar). |
| `LORE_S3_ENDPOINT`, `LORE_S3_REGION`, `LORE_S3_BUCKET`, `LORE_S3_ACCESS_KEY`, `LORE_S3_SECRET_KEY` | `LORE_S3_BUCKET`: `lore-demo` | The S3-compatible lake for `LORE_STORE=s3` (here, lore-coldstart's RustFS at `http://127.0.0.1:9000`). |

## First-time setup

```bash
make setup
```

```bash
make test
```

The incident records in `data/records/incidents/` are committed and copied into the lake with
`make upload-lake`. The held-back incidents are listed in `data/holdout.yaml`.

```bash
make upload-lake
```

## Start, stop and reset

Serve in the foreground (builds the interface first):

```bash
make serve
```

or start it in the background with a log file in `logs/lore-demo.log`:

```bash
scripts/run_demo.sh start
```

```bash
scripts/run_demo.sh stop
```

`deploy/lore-demo.service` is a sample systemd unit; it is not installed.

## Reach it from a laptop

**Through the front door (usual).** lore-coldstart's Caddy front door serves the demo at
<https://20.1.172.213/lore-demo/>, with HTTPS and the same username and password as lore-coldstart
(add people with `make lore-edge-user NAME=jo` in `~/lore-coldstart`). The route is the
`handle_path /lore-demo/*` block in `~/lore-coldstart/lore/deploy/edge/Caddyfile`; the demo server
itself still listens on `127.0.0.1:8000` only, so the passcode is not needed. The demo server must be
running (`scripts/run_demo.sh start`), and so must the Caddy container (`make lore-edge-up` in
lore-coldstart).

**Through an SSH tunnel.** Open a tunnel from the laptop, then browse to <http://localhost:8000>:

```bash
ssh -N -L 8000:127.0.0.1:8000 azureuser@20.1.172.213
```

## Other commands

| Command | What it does |
| --- | --- |
| `make upload-lake` | Copies `data/records/` into the lake bucket and checks every file reads back the same. |
| `.venv/bin/lore usage` | Model calls and tokens so far. |
| `.venv/bin/python scripts/gen_tickets.py` | Writes a ServiceNow ticket for any incident without one (one-off data enrichment; see DESIGN.md, "Ingest"). |

## Layout

```
engine/lore/            laid out like the Architecture diagram's layers:
  collection/           ingest (pull, piece together, store as recorded) and the faux tool sources
  storage/              the lake (local and S3 stores), the index database, the graph and vector index, the embedder
  engine/               the AI: framework (LangGraph runs), gateway (the one door to the models), model_route (a
                        setting), incident_types (groups), summarize (summaries, briefs), virtual_runbook (gates,
                        procedure, audit)
  communication/        the FastAPI app and its routes
  observability/        telemetry: OpenTelemetry traces, metrics and logs from every layer
  prompts/              the prompts, as Markdown
  cli.py                the `lore` command
engine/tests/          pytest (no model calls)
web/                   Vite, React, TypeScript interface
seed/                  team.yaml (the signals); incidents.yaml, runbook.md and
                       catalog.json are how the synthetic data was made (read by nothing)
data/records/          the incident records (committed)
data/holdout.yaml      the held-back incidents
data/state/            the model-call counter, reply cache and outputs (not committed)
scripts/  deploy/      run, data and deploy helpers; deploy/otel/ is the OpenTelemetry Collector (Splunk's)
```
