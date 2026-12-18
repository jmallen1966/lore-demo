# Lore

Lore learns how an on-call team actually handles a kind of incident, from the records its past incidents left
behind (the monitoring episode, the ServiceNow ticket, the paging timeline and the Slack channel), replayed step
by step and walked through with an expert against the estate: the company's services, signals, teams and rules,
built from the tools that already hold them. What each incident teaches lands on the estate, and the runbook per
problem is read off it. An AI assistant is the interface; every operation it runs goes through one dispatcher.

**Synthetic data.** The incident history and the company are invented; the model calls and the code are real.

## Start here

| Read | For |
|---|---|
| [CLAUDE.md](CLAUDE.md) | The rules of the codebase and the commands. |
| [docs/architecture.md](docs/architecture.md) | The design. Every structural change is made to it. |
| [docs/running.md](docs/running.md) | The three services and the panel, run from this checkout. |
| [deploy/box/README.md](deploy/box/README.md) | Lore in a box: the two images, FalkorDB and one `lore.env`, as a client runs it. |
| [docs/prompt-checklist.md](docs/prompt-checklist.md) | What every text a model reads is checked against. |

## Set up

```bash
cp .env.example .env     # then set LORE_ANTHROPIC_API_KEY; .env.example lists every setting
```

```bash
make setup-app
```

```bash
make test-app
```

Tests run on in-memory fakes and never touch the live graph, lake or model.

## Layout

```
app/        the Python core: core/ (schema, ports, services, dispatcher), adapters/, api/, mcp_server/, shared/,
            assistant/ (the conversation service and its prompts), eval/ (the evaluation set), source_templates/,
            and wiring.py, the one module that imports adapters
ui/         the panel: Vite, React, TypeScript
deploy/box/ the box: images, compose, lore.env.example
docs/       the architecture, the prompt checklist, the review packs, the evaluation runs
data/       records/ the synthetic incident records (committed; make upload-lake copies them to the lake);
            holdout.yaml the incidents held back from tuning
engine/ web/  the prototype Lore grew out of, read but not extended; its design is DESIGN.md, its own
            targets are make setup, make test and make serve, and .venv/bin/lore config lists its settings
```
