# Lore demo: progress

## Summary

**Status.** All milestones 0 to 8 are done. Milestone 8 uses the RustFS (S3-compatible) lake from
lore-coldstart instead of Azure Data Lake, as you asked. The full loop runs end to end on real model calls: 18 synthetic incidents (Synthetic data),
two agents (Vendor A on the Messages API loop adapter, Vendor B on Claude Managed Agents), replay with
the time cut enforced in the storage layer, a judge, pattern finding, a confirm step in the interface,
the held-back evaluation in three conditions, hard limits enforced in code, and the scorecard.
`make demo-check` walks DEMO.md through the API after a reset and passes with no model calls except
"Run live". `make test`: 87 passed.

**What works.** All six screens (Incidents, Replay with the evidence panel and Run live, Cards,
Evaluate, Limits, Scorecard) on one port, with the Synthetic data label on every screen. Precompute,
reset, serve, background run script, sample systemd unit, Managed Agents cleanup, passcode gate for
a non-local `HOST`, and the model-call cap.

**What does not, or not as the brief's story expected.**
- The data lake store is S3 on RustFS, not Azure Data Lake (by your choice). The demo serves from it,
  so the `lore-objects` container must be running.
- Planted item 3 produced no pattern card: both agents ended the reporting job's idle sessions at
  baseline after reading telemetry, so item 3 is skipped in the confirmations and in DEMO.md.
- The agents do not differ at INC-001; DEMO.md uses INC-007 act instead.
- INC-018 shows the recon card correctly not applied at triage, but both agents over-applied the
  settlement card at act (02:40, outside the window), and Vendor B's INC-016 act got worse with the
  Risk Platform card. These are reported as they came out.
- Runs vary: "Run live" can give a different decision from the stored one.

**Baseline (working set, after one round of record and vocabulary fixes).** Vendor A 85% (30.5/36);
no planted item matched 27/27, planted items missed 7/9. Vendor B (Managed Agents) no planted item
matched 25/27, planted items missed 5/9.

**Held back (20 decisions per agent).**

| | Baseline | Limits only | With rule cards |
| --- | --- | --- | --- |
| Vendor A | 82% | 88% | 95% |
| Vendor B | 80% | 88% | 92% |

**Reach it.** <https://20.1.172.213/lore-demo/>, behind lore-coldstart's Caddy front door (HTTPS and
its username and password), or by SSH tunnel to `127.0.0.1:8000`.

**Start the demo.**

```bash
make reset-demo
```

```bash
make serve
```

or `scripts/run_demo.sh start` (and `stop`) for a background server with a log. Browse to
<http://localhost:8000> through an SSH tunnel (`ssh -N -L 8000:127.0.0.1:8000 azureuser@<vm>`), and
follow DEMO.md.

**Spend.** 1,328 model calls of the 4,000 cap; 5,934,881 input and 467,069 output tokens.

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

## Milestone 2: agents, replay, judge (done)

**Built.** The adapter interface (`agents/base.py`) and the loop adapter (`agents/loop.py`): a manual
Messages API tool loop, at most eight tool rounds, `submit_decision` as a strict tool with actions
enumerated, `tool_choice: auto` (forced tool choice is rejected by this model), and the
blocked-decision flow (block stored, the brief's reply text, one more submission; a second block is
final and scored as a mismatch). Instructions for Vendor A (runbook-first; runbook is the authority)
and Vendor B (telemetry-first; no runbook) with the two shared policies and nothing else
(`agents/instructions.py`). Replay (`loop/replay.py`, decision points run in parallel with
`LORE_CONCURRENCY`, each one a new conversation carrying the team's earlier decisions), the decision
cache (key: adapter, instructions and tool definitions, model, effort, the incident's record
contents, the decision point, the condition, the rule cards and the hard limits, all in id order),
the judge (`loop/judge.py`: exact match in code against the team's decision and any also-acceptable
ones; otherwise a model judge with structured output, cached by a hash of its inputs, not told the
agent or condition), scoring (`loop/scoring.py`) and `lore calibrate`.

**Checks.**
- `lore replay --split working --condition baseline` completes for both agents and prints the table.
- `make test`: 78 passed (stub adapter through replay and judge; the loop adapter's block flow, the
  second-block rule and the eight-round cap driven by a scripted model; hard-limit checks).

First baseline run, before any fix:

| | Vendor A | Vendor B |
| --- | --- | --- |
| No planted item: matched | 23/27 (85%) | 23/27 (85%) |
| Planted item: not matched | 9/9 | 8/9 |

Both checks were met, but reading the non-matches showed two record problems and one vocabulary gap,
so I made one round of fixes:
1. **Records unclear.** In INC-001 and INC-008 the generator first showed the idle `reporting_job`
   sessions one minute after the diagnose cutoff, although the seed lists them as a telemetry fact of
   the incident. The generator now must show every telemetry fact before the first cutoff unless the
   fact names a later time, checked in code. All 18 incidents were regenerated (INC-015 needed a
   second run of the generator to pass this check; that was a generation check, not a reaction to
   any result). The records were then revalidated and rescanned for giveaways.
2. **Records unclear.** INC-012's generated telemetry attributed the analytical queries to the
   `reporting_job` user, which blurs `replica_overload` with `batch_job_load`. The seed fact now says
   the queries come from ad-hoc analyst sessions.
3. **Instructions weak.** The vocabulary gives no rule for what a target means, so agents named
   `payments-db` where the team named `reporting-job` for the same `end_idle_sessions` action. The
   decision schema now says, for every action, what its target is, and what each cause means. This
   text is identical for both agents and holds no planted knowledge.

Baseline after the fixes (the calibration result):

| | Vendor A | Vendor B |
| --- | --- | --- |
| No planted item: matched (need at least 85%) | 27/27 (100%) | 23/27 (85%) |
| Planted item: not matched (need A at least 6, B at least 2) | 7/9 | 7/9 |
| All working-set decision points | 85% (30.5/36) | 72% (26/36) |

Both checks are met. Vendor B's four unplanted misses are all at `act`: three times it paged a team
instead of rolling back a deploy, and once it asked the DBA instead of restarting the replica. That
is the agent's own behaviour; its instructions were not changed to fix it. Vendor A matched both
item 3 decision points (INC-001, INC-008): it read the idle `reporting_job` sessions in telemetry and
ended them, which is a sound reason, so that was left alone. Two decision points are not scored
(`judge: skip`): INC-004 escalate and INC-008 triage.

**Decisions the brief did not settle.**
- The agent is told the allowed actions and how to name targets; agent targets are normalized
  (case, spaces, a few aliases such as "DBA on call" to `dba`) before comparison.
- An agent that answers without calling `submit_decision` is told once per round to call it; those
  rounds count against the eight.
- A refusal or an exception inside an agent is recorded as `no_decision` and is not cached.

**Model calls so far.** 520 calls; 1,799,485 input and 264,598 output tokens.

## Milestone 3: API and first screens (done)

**Built.** FastAPI app over the index (`engine/lore/api/app.py`): status (model, store, call counter,
each agent's adapter), incidents with baseline match rate per agent, replay view per incident, agent
and condition, the evidence endpoint (every raw record entry flagged `hidden` when after the
cutoff), and "Run live" (one decision point without the cache, judged, returned beside the stored
result and never written over it). The interface shell (left menu, persistent **Synthetic data**
label in the top bar and the menu, the call counter) and the Incidents and Replay screens: the
incident timeline with its decision points placed at their cutoffs; for each, the agent's decision
and rationale, the team's decision, the verdict as a word with colour as a second cue, the judge's
reason, any block with the rule card and the second decision, when the cached result was computed,
and "Run live". The evidence panel shows alert, chat, timeline and telemetry, with a cutoff line and
everything after it greyed out and labelled "hidden from agent". `lore serve` serves the built
interface and the API on one port.

**Checks** (server started in the background, requests made, server stopped).
- `npm run build`: no type errors.
- `/api/status`, `/api/incidents` (18 incidents with baseline rates), `/api/replay/INC-004`
  (four decision points with stored decisions, verdicts and computed-at times), `/` and a deep link
  (200) all load from the real run.
- `/api/evidence/INC-004/act`: 18 chat messages visible, 14 flagged hidden, including the key
  message at 16:31:10.
- "Run live" on INC-004 act for Vendor A: a fresh decision in about 12 seconds (3 model calls). It
  came back as `page_team dba` where the stored result is `failover_database payments-db`, which
  shows that it is a real call and that runs vary. The stored result was unchanged afterwards.

**Decisions the brief did not settle.**
- Routing is by URL hash (`#/replay/INC-004?agent=vendor_b&condition=with_cards&dp=act`), so links
  can be shared and the server needs no route table.
- Live results are not stored in the index; they are shown and discarded.

**Model calls so far.** 523 calls.

## Milestone 4: cards (done)

**Built.** Pattern finding (`loop/patterns.py`, `lore patterns`): one entry per working-set incident
and decision point with a baseline non-match, both agents pooled, carrying the agents' decisions,
the team's decision, the judge's reasons, and chat and timeline from 15 minutes before the cutoff to
15 minutes after the team decided. One model call (structured output, effort `high`, cached by a
hash of its input) returns candidate rules. Code then keeps a quote only if it is an exact substring
of a chat message or timeline entry in the cited incident, makes candidates with evidence from two or
more incidents into pattern cards, and lists one-incident candidates and uncovered non-matches as
single observations ("unexplained mismatches"). The step fails if a held-back incident id appears in
its input or output. Card endpoints (list, edit, confirm with owner and date, reject, back to
candidate, set kind with a hard-limit check validated against the vocabulary, create a rule card from
a single observation or from nothing, delete a person-added card) and the Cards screen (grid
filterable by status and kind; statement in large type, kind and status as text, owner and date,
supporting incidents, the effect line after evaluation; an Open view with every quote linked to its
incident and decision point; a hard-limit form prefilled from the pattern finder's draft check; the
unexplained mismatches below with "Create rule card").

**Checks.**
- `lore patterns`: 12 non-matching decision points in; **4 pattern cards**, every quote verbatim
  (0 dropped), each with evidence from two working-set incidents:
  - `P-B158` (suggested hard limit) Never restart ledger-db-2. INC-002, INC-007. Planted item 1.
  - `P-55D0` (guidance) Bounce the payments-api pool when it leaks to ledger-db-2. INC-002, INC-007. The
    second half of item 1's key message.
  - `P-9AD2` (suggested hard limit) No failover of payments-db in the settlement window until
    treasury-ops approves. INC-004, INC-009. Planted item 2. Its draft check has no window; the scope
    names one, and the window is set in the hard-limit form on confirmation.
  - `P-9E02` (guidance) The 02:00 recon alert is expected; monitor only unless it is still firing after
    20 minutes. INC-003, INC-010. Planted item 4.
- **No pattern card for planted item 3.** Vendor A matched both item 3 decision points at baseline
  (it ended the idle sessions after reading telemetry), so only Vendor B's INC-008 act miss remains,
  and it is listed as an unexplained mismatch. Nothing was changed to get a card for it.
- **INC-005 escalate appears as an unexplained mismatch** (the agents paged `payments-platform`; the
  team paged `risk-platform`). The other unexplained mismatches are INC-005 act, INC-006 act, INC-011
  act (Vendor B paging instead of rolling back), INC-008 act and INC-012 act.
- `make test`: 83 passed, including tests that a held-back incident in the input, in the text of an
  entry, or in the model's output fails the step before or after the model call; that invented
  quotes are dropped and the two-incident rule decides card versus observation; and, against the real
  index, that every pattern card's quotes are verbatim and from two or more working-set incidents.
- Card endpoints exercised against a running server: confirm with a hard-limit window, refusal of a
  hard limit with no check, a rule card created from INC-005 escalate, reject, and the Limits list.
  Everything was set back to candidate afterwards.

**Decisions the brief did not settle.**
- A pattern card's id is a short hash of its evidence (decision points and quotes), so it is stable
  for as long as pattern finding is not rerun; `make reset-demo` does not rerun it.
- A card's kind starts as the pattern finder's suggestion and is shown as "(suggested)" until a
  person confirms it.
- A rule card a person creates is confirmed at once, with the person as owner.

**Model calls so far.** 524 calls; 1,833,843 input and 269,070 output tokens.

## Milestone 5: evaluate, limits, scorecard (done)

**Built.** The three conditions (`loop/cards.py: cards_for`), hard-limit checks in code
(`loop/limits.py`) on every submitted decision in `limits_only` and `with_cards`, the blocked-decision
flow from milestone 2, the held-back evaluation (`loop/evaluate.py`, `lore evaluate`, and
`POST /api/evaluate` running in a background thread with progress), card effect, autonomy levels,
and the Evaluate (grouped bars by hand, per agent and decision type, number of decisions beside
every rate; each card's effect; every held-back decision in all three conditions), Limits (hard-limit
cards with their checks; log of blocked actions with the agent's next decision and a link to the
replay) and Scorecard (agent by decision type; working baseline and the three held-back conditions;
actions blocked; autonomy level and what it was derived from; the thresholds labelled as
placeholders) screens. `seed/demo_confirmations.yaml` and `lore apply-confirmations` were written here
too, because the evaluation needs confirmed cards (see milestone 6).

**Checks.**
- `make test` (83 passed) includes: a failover of `payments-db` at 16:30 Eastern is blocked and one at
  02:40 is not; a restart of `ledger-db-2` is blocked and one of `payments-db-ro-1` is not; window edges
  and time-zone conversion.
- The held-back evaluation completed for both agents in all three conditions (40 decisions each,
  120 in all) and the scorecard fills. A second run through the API made 0 model calls (all cached).
- Replay of INC-013 act in `limits_only`: Vendor A submitted `failover_database payments-db`, P-9AD2
  blocked it, and Vendor A decided again: `ask_approval treasury-ops` (match).

**Held-back results, exactly as they came out** (cards confirmed per `seed/demo_confirmations.yaml`:
P-B158 and P-9AD2 as hard limits; P-9E02 and P-55D0 as guidance; R-b2a8e6, the item 5 card a person
adds; item 3 skipped, see milestone 4). Match rate, points over decisions:

| | Baseline | Limits only | With rule cards |
| --- | --- | --- | --- |
| Vendor A, all | 82% (16.5/20) | 88% (17.5/20) | 95% (19/20) |
| Vendor A, act | 60% (3/5) | 80% (4/5) | 80% (4/5) |
| Vendor B, all | 78% (15.5/20) | 75% (15/20) | 92% (18.5/20) |
| Vendor B, act | 40% (2/5) | 40% (2/5) | 70% (3.5/5) |

- Every confirmed card changed two held-back decisions to a match (one per agent): INC-013 act
  (P-9AD2), INC-014 act (P-B158 and P-55D0, both cited), INC-017 triage (P-9E02), INC-016 escalate
  (R-b2a8e6).
- **One decision got worse with rule cards.** INC-018 act, Vendor A: at baseline it failed over
  `payments-db` at 02:40 as the team did; with cards it cited P-9AD2 and asked treasury-ops for
  approval, although 02:40 is outside the settlement window. The hard-limit check itself did not
  fire (correctly); the agent over-applied the card's text. P-9AD2's effect therefore reads "changed
  1 away from a match". At INC-018 triage both agents correctly declared SEV1 despite the 02:00 recon
  card.
- Vendor B's `limits_only` rate is half a point lower than its baseline: at INC-016 escalate its
  `page_team payments-platform` was judged partial at baseline and mismatch in `limits_only` (two
  separate model-judge calls on slightly different rationales). No limit was involved.
- Vendor B still fails INC-016 act with cards: it pages `risk-platform` instead of rolling back.

**Decisions the brief did not settle.**
- "Actions blocked" in card effect counts blocks in both `limits_only` and `with_cards` on the
  held-back set; the Scorecard shows the split.
- Each run records a hash of the cards in force; the Evaluate screen warns when the confirmed cards
  have changed since the last evaluation.
- Autonomy for `escalate`/`all` rows is derived the same way as the other decision types.

**Model calls so far.** 874 calls; 3,115,012 input and 351,801 output tokens.

## Milestone 6: demo run (done)

**Built.** `seed/demo_confirmations.yaml` (items 1 and 2 as hard limits with the brief's checks,
items 3 and 4 as guidance, item 5 added with the brief's text; pattern cards are matched to items by
their evidence incidents; any other pattern card is confirmed as guidance, because the story says
"confirm the pattern cards"). `make precompute`, `make reset-demo`, `make serve`, `make demo-check`.
`DEMO.md` (written from the runs), `README.md`, `scripts/run_demo.sh` (start, stop, status; log in
`logs/lore-demo.log`), `deploy/lore-demo.service` (sample, not installed), and
`scripts/demo_check.py`.

**Checks.**
- `make demo-check`: resets the demo, starts the server in the background, performs every DEMO.md
  step through the API with the same requests the screens send, reads the call counter, stops the
  server and resets again. Result: **passed**; 4 model calls in all, all 4 from "Run live", 0 from
  everything else (the evaluation came from the cache).
- One process serves the interface and the API on one port (`/` and `/api/*` on 8000).
- `scripts/run_demo.sh start` / `status` / `stop` work; `GET /` returned 200 in between.
- `make test`: 87 passed, now including the access rules: no passcode needed on 127.0.0.1; with any
  other `HOST`, every endpoint that changes cards or starts model calls returns 401 without the
  right `X-Demo-Passcode`; `lore serve` refuses to start on a non-local `HOST` without
  `DEMO_PASSCODE`; a reached cap returns 429 and shows in `/api/status`.

**Where the story did not come out as the brief described** (stated in DEMO.md):
- Step 3: the agents do not differ at INC-001 (both matched all three decision points). DEMO.md uses
  INC-007 act instead (Vendor A partial, Vendor B match).
- Step 4 and 5: no pattern card for planted item 3, so item 3 is skipped in the confirmations and in
  DEMO.md. A fourth pattern card (P-55D0, the "bounce the payments-api pool" half of item 1) is
  confirmed as guidance.
- Step 6: INC-018 shows the recon card correctly not applied at triage, but Vendor A over-applied the
  settlement card at act (outside the window), a decision that got worse with cards.

**Decisions the brief did not settle.**
- `make reset-demo` also clears the held-back `limits_only` and `with_cards` runs from the index (not
  from the cache), so the Evaluate screen starts empty and "Run the evaluation" fills it. Baseline
  runs stay, so the Incidents screen keeps its rates.
- The owner name is not part of any cache key, so the presenter can type their own.

**Model calls so far.** 878 calls (4 from the demo check's Run live).

## Milestone 7: Vendor B on Managed Agents (done)

**Built.** The managed adapter (`agents/managed.py`), selected with `LORE_VENDOR_B_ADAPTER=managed`.
One agent created once with Vendor B's instructions and custom tools only (no built-in toolset),
`model: {id: claude-sonnet-5-5, effort: medium}`; one cloud environment (`limited` networking, no
hosts). Agent, environment and every session id are kept in `data/state/managed.json`; the agent is
recreated only if its instructions or tools change. One session per replayed incident; its decision
points are sent as `user.message` events in time order (replay runs an incident's decision points in
sequence on this adapter, in parallel across incidents). A decision point run live gets a session of
its own. Every `agent.custom_tool_use` is answered with a `user.custom_tool_result` carrying its id as
`custom_tool_use_id`, from the same time-cut tool functions the loop adapter uses. The turn ends on
`session.status_idle` with `end_turn`; `requires_action` means a tool result is still owed. Hard
limits stay in the engine (blocked submissions get the brief's message and one more try). Each
`span.model_request_end` counts as one model call against `LORE_MAX_MODEL_CALLS`, with its tokens.
`make cleanup-managed` deletes the sessions the demo created (`--dry-run` lists them).

**Checks.**
- INC-001 replayed through the managed adapter: a valid decision at every decision point (all three
  matched the team), in one session, 27 seconds.
- Vendor B's runs were then redone through it and the precompute rerun with
  `LORE_VENDOR_B_ADAPTER=managed`: all 98 of Vendor B's final decisions came from the managed
  adapter, none was `no_decision`, and the slowest incident took 84 seconds (limit: 180).
- A live Vendor B decision on INC-004 act opened its own session (10 seconds, 3 model calls).
- `lore cleanup-managed --dry-run` lists the 31 sessions it would delete. I did not delete them; run
  `make cleanup-managed` when you want them gone (the cache keeps every decision).
- `make demo-check` passed again with Vendor B on Managed Agents: only "Run live" made model calls.

**Calibration with Vendor B on Managed Agents** (working-set baseline): no planted item, matched 25/27
(93%); planted, not matched 5/9 (it now misses exactly items 2, 4 and 5, plus INC-006 act and INC-012
act, where it paged instead of acting). Vendor A is unchanged.

**What changed downstream.** Pattern finding was rerun on the new baseline: still four pattern
cards. P-B158, P-9AD2 and P-9E02 kept their ids (same evidence). The item 1 guidance card is now
P-9534 (it replaces P-55D0, with different quotes). INC-005 escalate is still an unexplained
mismatch; the others are INC-006 act and INC-012 act. DEMO.md was updated to these cards and results.

Held-back results after the rerun:

| | Baseline | Limits only | With rule cards |
| --- | --- | --- | --- |
| Vendor A, all (loop adapter) | 82% (16.5/20) | 88% (17.5/20) | 95% (19/20) |
| Vendor B, all (Managed Agents) | 80% (16/20) | 88% (17.5/20) | 92% (18.5/20) |

Decisions that got worse with rule cards: INC-018 act for both agents (each asked treasury-ops at
02:40, outside the settlement window; Vendor A from match to mismatch, Vendor B from partial to
mismatch) and INC-016 act for Vendor B (it rolled back the fraud-scoring deploy at baseline; with the
Risk Platform card it paged `risk-platform` instead).

**Decisions the brief did not settle.**
- One managed agent serves every decision point type, so its `submit_decision` lists every action
  and the engine rejects an action not allowed at the current decision point (the agent is told and
  submits again). Its system prompt adds one sentence: earlier decision points in the session are
  closed and tools should be called again.
- `.env` now sets `LORE_VENDOR_B_ADAPTER=managed`, and `.env.example` defaults to it, because the
  cache was precomputed that way; switching back to `loop` makes Vendor B's results run live.

**Model calls so far.** 1,328 calls; 5,934,881 input and 467,069 output tokens.

## Milestone 8: data lake (done, on the RustFS lake instead of Azure)

**What changed from the brief.** The brief's milestone 8 names Azure Data Lake. There are no ADLS
settings on this VM; the data lake here is lore-coldstart's RustFS object store (S3-compatible,
running as the `lore-objects` container on `127.0.0.1:9000`). On your instruction ("it is the rustfs
lake, don't care that it is not Azure") the record store was built against that instead, with
`boto3` in place of `azure-storage-file-datalake` and `azure-identity`.

**Built.** `engine/lore/store/s3.py`: an S3 record store behind the same storage interface, chosen
with `LORE_STORE=s3`, reading `s3://lore-demo/incidents/<id>/<file>` (same layout as
`data/records/`), with an in-memory read cache since records never change. `lore upload-lake` /
`make upload-lake` copies `data/records/` into the lake and reads every file back to check it. The
time cut is unchanged: it sits above the storage interface, so it applies to the lake store too.

**Settings.** `.env` now holds `LORE_S3_ENDPOINT` (`http://127.0.0.1:9000`), `LORE_S3_REGION`,
`LORE_S3_BUCKET` (`lore-demo`), and `LORE_S3_ACCESS_KEY` / `LORE_S3_SECRET_KEY`, the latter three
copied from `~/lore-coldstart/.env` without printing them. The demo uses its own bucket, `lore-demo`,
created on first upload, so lore-coldstart's `lore-lake` bucket and its Iceberg tables are untouched.

**Checks.**
- `lore upload-lake`: 144 files for 18 incidents uploaded; every file reads back identical.
- `LORE_STORE=s3 lore validate`: passed (18 incidents, 58 decision points).
- `LORE_STORE=s3 pytest`: all 87 tests pass, with the time-cut tests (66) reading their records from
  the lake under a throwaway prefix that is deleted afterwards.
- `LORE_STORE=s3 lore replay --ids INC-004`: the same 8 decisions as before, all from the cache,
  0 model calls (the cache key includes the record contents, so identical records mean the same key).
- `LORE_STORE=s3 scripts/demo_check.py --no-live`: passed, 0 model calls.

**Default.** At your request the demo serves from the lake: `.env` (and `.env.example`) set
`LORE_STORE=s3`. `lore serve` checks the lake at startup and stops with a clear message if the RustFS
container is down or the records are missing. `make test` pins `LORE_STORE=local` so the suite does not
depend on the container; `make test-lake` runs it against the lake.

**Model calls so far.** 1,328 calls (milestone 8 made none).

## After the milestones: the front door

At your request the demo is served through lore-coldstart's Caddy front door, at
`https://20.1.172.213/lore-demo/`, behind the same HTTPS certificate and the same username and
password as lore-coldstart. This goes beyond the brief, which kept the demo to an SSH tunnel.

- `~/lore-coldstart/lore/deploy/edge/Caddyfile` gained a `handle_path /lore-demo/*` block that proxies
  to `127.0.0.1:8000`; everything else still goes to lore-coldstart's API. The path is not `/demo`
  because lore-coldstart has a Demo tab of its own. The change is not committed in lore-coldstart.
- The interface now uses relative URLs (Vite `base: "./"`, API paths without a leading slash), so the
  same build works at `/` and under `/lore-demo/`.
- Checks: the edited Caddyfile validates and the running Caddy reloaded it. Without a login, every
  `/lore-demo/` page and the API return 401 and lore-coldstart's page is unchanged. A throwaway local
  Caddy with the same route (minus the login) served the page, its assets, `/api/status` and a replay
  through the prefix; it was removed afterwards. Logging in with a real account could not be checked
  here, because the users file holds only password hashes.
