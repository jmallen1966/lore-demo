# Lore demo: progress

## Milestone 0: preflight and scaffold (done)

**Built.** The repository layout from the brief, a Python environment at `.venv` (engine installed
editable from `engine/`), the Vite/React/TypeScript shell in `web/`, `Makefile`, `.env.example`,
`.gitignore`, a local git repository, the SQLite index (`engine/lore/db.py`, WAL, one connection
per process with writes serialized by a lock) and the model-call layer (`engine/lore/llm.py`: call
cap, token totals, retries, disk cache).

**Checks.**
- Python 3.12.3, Node 24.14.1, npm, git 2.43, GNU make 4.3, venv: all present.
- API key present in `.env` as `LORE_ANTHROPIC_API_KEY` (not printed). PyPI, npm registry and the
  Anthropic API reachable.
- `make setup`: clean. `make test`: 3 passed. `npm run build`: clean, no type errors.
- `make ping`: one small call to `claude-sonnet-5-5` returned "ok".

**Decisions the brief did not settle.**
- The key comes from `.env` at the repository root (gitignored, mode 600) because the session that
  builds this does not inherit a shell environment. Real environment variables take precedence.
- Temperature: the installed Anthropic SDK (2.8.0) no longer accepts `temperature` at all (the
  current API version rejects sampling parameters), so per the brief it is dropped.
- Reasoning effort is set with `output_config.effort`, default `medium` (`LORE_EFFORT`).
- No server-side refusal fallback to another model: a fallback would silently change which model an
  agent runs on, which would muddy the comparison. A refusal is recorded as `no_decision`.
- Concurrency uses threads over the synchronous SDK client; the call counter lives in the index so
  every process (CLI and server) counts against the same cap.

**Model calls so far.** 2 calls (one rejected locally by the SDK before sending), 17 input and 4
output tokens.
