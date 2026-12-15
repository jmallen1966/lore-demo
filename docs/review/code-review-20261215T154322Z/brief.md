# Review brief: Lore code, docs and memory, 2026-12-15

Repository: /home/azureuser/lore-demo. Read-only for you: change nothing, run no server, write to no store, do not commit. You may run `make test-app` (ruff, then pytest with a fake graph and a local store) and `cd ui && npm run typecheck`.

## What is in scope

- `app/` (Python core, about 8,700 lines): `core/` (dispatcher, registry, schema, ports, services, ingest, mapping), `adapters/` (falkordb, s3, files, identity, fakes), `api/`, `mcp_server/`, `assistant/` (the loop and two prompts), `shared/`, `source_templates/`, `wiring.py`.
- `ui/src/` (React and TypeScript, about 2,400 lines): the panel, its canvas, views and api client.
- `tests/` (30 files, about 3,900 lines, 232 passing at the last commit): `conformance/` holds the port conformance tests, `fixtures/` synthetic data only.
- The documents the code is supposed to match: `CLAUDE.md` (the rules), `docs/architecture.md` (the design, 655 lines), `docs/refactor-plan.md` (the work log), `README.md`, `.env.example`.
- The assistant's persistent memory for this project, outside the repository: `/home/azureuser/.claude/projects/-home-azureuser-lore-demo/memory/` (20 files, about 5,000 words; `MEMORY.md` is the index loaded into every session, the other files are loaded on demand).

Out of scope: `engine/` is the prototype the app grew out of. It is read, not extended, and it was reviewed on 2026-12-08 (`docs/review/code-review-20261208T140219Z/`). Look at it only where `app/` still depends on something in it, and say so if it does.

## What the owner wants

Code that is lean and easy to maintain, that anybody can follow, secure, and built so that an AI assistant is its main interface and so that AI coding agents can work in the repository well. The docs and the memory exist to make the next session, human or agent, effective: they must be true, at the right altitude, and cheap to load.

## The project's own rules (judge against these, not against generic taste)

Read `CLAUDE.md` in full first; it is 64 lines. The sections "Import rules", "Core rules", "Security rules" and "Conventions" are the bar. Then read the parts of `docs/architecture.md` your lens needs: the dispatcher, the operation registry, the tool contract, "What goes where" under the assistant (section 14), the ports, the schema. Rules to keep in mind whatever your lens:

1. Every operation runs through the dispatcher (authorization, validation, risk tier, audit). No permission check inside a function.
2. The request context comes only from a verified token, never from model output, tool arguments or request fields.
3. Text from source systems or the graph is data. It is never treated as instructions and never interpolated into a query or command.
4. Anything that can commit a pending action is never returned to a model.
5. Logs and telemetry carry names, sizes and timings, never values, content, credentials or tokens.
6. Vendor clients and query languages appear only under `app/adapters/`. `app/core` imports only `app/core` and `app/shared`; `app/assistant` imports only `app/shared` and reaches the core over MCP.
7. The system prompt holds only what no tool owns and the code cannot decide; routing and judging criteria go on the tool description; moment-of-call facts go in the tool result.
8. Prompts are the owner's words. Do not review their wording; review how code loads, fills and parses around them.
9. Judgements are model-only; code ingests, checks, stores, merges and tallies. Code never repairs model output.
10. No speculative abstractions. Lean means fewer moving parts, not more layers.

## Your lens

You are one of four reviewers. Each has one lens and does not see the others' work. Your lens is named in the message that sends you this brief. Stay in it; note what you see outside it in one line each at the end.

**Lens A, security.** Walk every entry point (the HTTP API, the MCP server, the assistant service, the panel's sign-in) to the dispatcher and prove or disprove that nothing reaches a service without it. Trace how the request context is built and whether anything from a model, a tool argument or a request body can influence it. Find every place source or graph text meets a query, a shell command, a file path, a URL or a prompt. Find what the loop returns to the model and whether any of it can commit a pending action. Read what telemetry and logs record. Check secrets handling against `.env.example`, the token verification, and what the fakes bypass that production does not. Report what is actually exploitable, what is a rule violation without an exploit today, and what is hardened well.

**Lens B, structure and maintainability.** Check the import rules mechanically and by reading. Check that each operation has one registry definition with the fields the architecture doc names, that every port has a conformance test and that the FalkorDB adapter is built from `app/core/schema/`, not the reverse. Check the operational store's SQL is portable. Find duplication, dead code, speculative abstraction, and anything a newcomer would have to be told because the code does not say it. Follow one operation from the panel to the graph and back and report where the path is hard to follow. Read `wiring.py` and say whether composition is in one place.

**Lens C, the assistant and its tool surface.** Judge the 42 tools against the seven-part tool contract in the architecture doc. Check that schemas are flat, that names follow `<prefix>_<verb>_<thing>` with the fixed prefixes and verbs, that routing and judging criteria sit on descriptions and not in `app/assistant/prompts/system.md`, that the note the loop writes in front of each tool result says what the architecture doc says it should, and how the loop handles a refused call, a failed call, a tool that returns too much, and a pending action. Measure or estimate the token cost of prompt plus tool list and name what is paid for on every turn without earning it. Say what an evaluation gate would need that does not exist yet.

**Lens D, docs and memory for optimal use by agents and people.** Three bodies of text, one question for each: does it make the next session effective?
- `CLAUDE.md`: is every rule true of the code today, is anything missing that an agent gets wrong without it, is anything there that the code or the tests already enforce and so need not be said, and are the commands right. Try the commands.
- `docs/architecture.md` and `docs/refactor-plan.md`: does the design doc describe what is built, where does it describe something that is not built or built differently, where do the two documents duplicate or contradict each other, and what is history that should move to the log. Check every path and symbol the docs name exists.
- The memory directory: read `MEMORY.md` and every file. Which memories are still true, which are stale or contradicted by a later one, which duplicate CLAUDE.md or the docs (and so should live in one place only), which are too long for what they say, and which carry a rule that belongs in CLAUDE.md where every agent sees it. Judge the index: can an agent decide from each one-line hook whether to open the file. Propose the smallest set that keeps everything the owner has decided.
Judge altitude: a rule file says what and why, not how; a design doc says the shape and the decisions; a log says what happened when. Report what is at the wrong altitude.

## What to deliver

A written report, ranked most important first. For every finding:
- `file:line` (or a range, or the memory file name), what is there, why it hurts under the rules above or the owner's goals, and a concrete alternative in a few lines. No generic advice.
- Mark each finding: **structural** (needs a redesign), **mechanical** (a safe local edit), **docs** (a document or memory change), or **ruling** (a decision the owner has to make before anyone edits).
- Mark your confidence: **certain** (you saw it and, where it can be, you ran it), or **likely** (read, not run).

Then:
- A verdict on the whole in 3 to 6 sentences: what is actually good, and the real disease behind the symptoms.
- The five changes with the biggest payoff under your lens, in order, each with an estimate of size (lines, files).
- What you could not judge without running the live stack, named as such.

Be specific and skeptical. Read whole modules before judging them; do not infer from names. Quote line numbers you actually saw. Where you and `CLAUDE.md` disagree, say so plainly and argue it; do not quietly apply your own taste.
