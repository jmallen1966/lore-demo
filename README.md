# Lore demo

**Synthetic data.** Lore replays a synthetic incident history against two SRE agents, finds where
they differ from the on-call team, lets a person confirm the team's rules as cards, and then tests,
scores and limits the agents with those cards. The loop runs for real: real model calls for the
agents, the judge and pattern finding, and real code for the time cut and the hard limits. Only the
incident history and the two agents (Vendor A and Vendor B, fictional stand-ins built on Claude) are
invented.

The walkthrough is in [DEMO.md](DEMO.md). What was built, checked and decided is in
[PROGRESS.md](PROGRESS.md). The specification is [BRIEF.md](BRIEF.md).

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
| `LORE_MODEL` | `claude-sonnet-5-5` | Model for the agents, the judge, pattern finding and generation. Changing it invalidates the cache. |
| `LORE_EFFORT` | `medium` | Reasoning effort for agent and judge calls. Part of the cache key. |
| `LORE_MAX_MODEL_CALLS` | `4000` | Hard cap on model calls, counted across every process. When reached, the interface says so and no further calls are made. |
| `LORE_CONCURRENCY` | `6` | Model calls in parallel. |
| `LORE_STORE` | `local` (`.env`: `s3`) | Record store: `s3`, the RustFS lake, which the demo serves from (run `make upload-lake` once; `lore serve` stops with a message if the lake is unreachable), or `local` (`data/records/`). `make test` always uses `local`; `make test-lake` runs the suite against the lake. |
| `LORE_VENDOR_B_ADAPTER` | `loop` (`.env.example`: `managed`) | `loop` or `managed` (Claude Managed Agents). The cache was precomputed with `managed`; with `loop`, Vendor B's results run live. |
| `HOST` | `127.0.0.1` | Address the server binds to. Anything other than localhost requires `DEMO_PASSCODE`. |
| `PORT` | `8000` | Port for the interface and the API (one process, one port). |
| `DEMO_PASSCODE` | | Required when `HOST` is not localhost. Every request that changes cards or starts model calls must then carry it (the interface asks for it in the top bar). |
| `LORE_S3_ENDPOINT`, `LORE_S3_REGION`, `LORE_S3_BUCKET`, `LORE_S3_ACCESS_KEY`, `LORE_S3_SECRET_KEY` | `LORE_S3_BUCKET`: `lore-demo` | The S3-compatible lake for `LORE_STORE=s3` (here, lore-coldstart's RustFS at `http://127.0.0.1:9000`). |

## First-time setup

```bash
make setup
```

```bash
make test
```

The incident records in `data/records/` are generated once and committed; do not regenerate them for
a demo. `make validate` checks them and loads the index. `make precompute` fills the cache: the
baseline for both agents on all 18 incidents, the judge, pattern finding, the confirmations in
`seed/demo_confirmations.yaml`, and the held-back evaluation in three conditions. It takes about ten
minutes from an empty cache and a few seconds from a full one.

```bash
make validate
```

```bash
make precompute
```

## Start, stop and reset

Reset the demo before each walkthrough. This returns every card to candidate, removes person-added
cards, clears the held-back limits-only and with-cards runs from the index, and keeps the cache.

```bash
make reset-demo
```

Then either serve in the foreground (builds the interface first):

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

To check the whole walkthrough end to end (it resets the demo, starts a server on port 8765, performs
every step of DEMO.md through the API, confirms that only "Run live" made model calls, and resets the
demo again):

```bash
make demo-check
```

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
| `make generate` | Writes the incident records from `seed/` (run once; already done and committed). |
| `make baseline` | Baseline replay of the working set for both agents, with the match-rate table. |
| `make patterns` | Pattern finding on the working-set baseline. |
| `make upload-lake` | Copies `data/records/` into the lake bucket and checks every file reads back the same. |
| `make cleanup-managed` | Deletes the Claude Managed Agents sessions the demo created (their transcripts stay on Anthropic's servers until then). `.venv/bin/lore cleanup-managed --dry-run` lists them first. Cached decisions are kept. |
| `.venv/bin/lore calibrate` | The calibration checks on the working-set baseline. |
| `.venv/bin/lore usage` | Model calls and tokens so far. |

## Layout

```
engine/lore/store/     record store interface, local and S3 lake stores, the time cut
engine/lore/agents/    adapter interface, loop adapter, managed adapter, tools, instructions
engine/lore/loop/      replay, judge, patterns, cards, evaluate, limits, scoring, demo support
engine/lore/api/       FastAPI app
engine/lore/cli.py     the `lore` command
engine/tests/          pytest (no model calls)
web/                   Vite, React, TypeScript interface
seed/                  incidents.yaml, runbook.md, catalog.json, demo_confirmations.yaml
data/records/          generated incident records (committed)
data/state/            lore.db and the run cache (not committed)
scripts/  deploy/      run and deploy helpers
```
