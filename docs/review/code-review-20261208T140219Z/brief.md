# Review brief: Lore demo code quality

Repository: /home/azureuser/lore-demo (read-only for you; change nothing, run no server, do not commit).
Python engine: engine/lore/ (packages: collection, communication, engine, observability, prompts, storage; config.py; cli.py). Tests: engine/tests/. Web: web/src/ (React + TypeScript, screens in web/src/screens/).
About 16,500 lines in 119 source files. Design: DESIGN.md (long; skim the headings and the parts your lens needs). README.md lists the environment variables.

## What the owner wants

The owner built this fast and believes it is not well written. They want, at the end: **lean code that is easy to maintain, that anybody can follow and understand, with nothing config-related hidden in code.** They are most worried about the code around the agents (model calls).

## The project's own rules (judge against these, not against generic taste)

1. **Code/model split.** Deterministic code owns gathering, ingest, linking by exact ids, checks, storage and plain merges of model outputs. Judgements (summaries, replays, which records are one thing, step outcomes, mappings) are model-only: a prompt in engine/lore/prompts/, a call through engine/lore/engine/gateway.py, the output stored as it is. Code never counts, orders, clusters or assembles inside a synthesis step; a code check may flag, never fix.
2. **Configuration comes from the environment** (engine/lore/config.py reads .env and os.environ). Model ids, endpoints, ports, limits, buckets, feature switches belong there, documented in README.md. Anything of that kind sitting in a module body is "config hidden in code".
3. **Prompts are the owner's words.** Prompt text in engine/lore/prompts/*.md is written by the owner; don't review its wording. Do review how code loads, fills and parses around it.
4. **Outputs are named by UTC time, in folders**, under the lake (engine/lore/storage/lake.py).
5. No speculative abstractions. Lean means fewer moving parts, not more layers.

## What to deliver

A written report, ranked most important first. For every finding:
- `file:line` (or a range), what is there, why it hurts maintainability or breaks a rule above, and a concrete lean alternative (a few lines of code or a one-sentence change). No generic advice.
- Mark each finding: **structural** (needs a redesign of a module), **mechanical** (a safe local edit), or **config** (something that should be a setting).

Then:
- A short verdict on the codebase as a whole (3–6 sentences): what is actually good, what is the real disease vs. the symptoms.
- The **five changes with the biggest payoff** for "anybody can follow it", in order, with an estimate of size (lines touched / modules).
- Anything you could not judge without running it, named as such.

Be specific and skeptical. Read whole modules before judging them; don't infer from names. Quote line numbers you actually saw.
