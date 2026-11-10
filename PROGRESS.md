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

## Milestone 1: seed, records, record store (done)

**Built.** `seed/incidents.yaml` (18 incidents, 58 decision points: 38 working, 20 held back; cutoffs,
`decided_at`, team decisions, key messages, telemetry facts, summaries, leak terms, the two
`judge: skip` flags), `seed/runbook.md` (the brief's text, unchanged), `seed/catalog.json` (wrong on
purpose for `ledger-db-2` and `fraud-scoring`). `lore generate` (one model call per incident,
structured output; seed facts, key messages and team decisions merged in by code; retries with the
rejection reasons if a check fails). The local record store behind a storage interface
(`engine/lore/store/`), the time cut (`store/timecut.py`: `read_cut` is the single gate; `AgentView`
is the only object agent tools get), the agent tool functions (`agents/tools.py`), and
`lore validate` (all six checks from the brief, then loads the index).

**Checks.**
- `lore generate`: all 18 incidents passed the checks on the first attempt.
- `lore validate`: passed; 18 incidents, 58 decision points indexed.
- `make test`: 69 passed. Tests prove that reads stop at the cutoff at all 58 decision points, that a read
  before the incident returns nothing, that `decisions.json` and `meta.json` (the summary) are refused
  by the time cut, that no tool of either vendor returns the team's decisions or the current
  incident's summary at any cutoff, and that past-incident search returns only working-set incidents
  that ended before the current one started.
- A manual scan of every planted decision point's pre-cutoff chat and timeline for softer giveaways
  (proposals of the team's eventual action, mentions of approvals, ownership, primaries) found none.

**Decisions the brief did not settle.**
- The catalog's team list names only `payments-sre`, `dba` and `payments-platform`. Listing
  `treasury-ops` or `risk-platform` there would put item 2 and item 5 leak terms in an always-readable
  record. Agents can still name any team; the decision schema leaves the target as free text.
- Key messages and the team's decisions are inserted by code with exact text; `decisions.json` keeps
  the timeline text of each decision so validation can find it. Agent-readable records carry no flags.
- Leak terms are checked case-insensitively as substrings (so "expected" also catches "unexpected"),
  per planted decision point, over everything an agent can read at that cutoff: alert, timeline, chat,
  telemetry, runbook and catalog. Summaries and titles are checked against every item's leak terms and
  every team name.
- Past-incident search ranks summaries by keyword overlap and returns at most six.

**Model calls so far.** 22 calls; 45,183 input and 68,735 output tokens.
