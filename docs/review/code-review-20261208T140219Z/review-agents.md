# Reviewer 1: the agents (everything that calls a model)

Independent review, 2026-12-08. Lens: how models are called, prompted, parsed, retried, budgeted and traced. Paths under `engine/lore/` unless written in full; line numbers from the working tree that day.

## Findings, most important first

### 1. Twenty `model()` functions, each hiding a model id in a module body — config
- `engine/adapter_builder.py:32-33`, `engine/onboarding.py:170-173`, `engine/learn.py:41-42`, `engine/estate_build.py:44-45`, `engine/source_extract.py:32-34, 221-223, 338-340, 428-430, 489-491`, `engine/runbook_merge.py:44-46`, `engine/incident_graph.py:34-41`, `engine/runbook.py:154-156`, `engine/summarize.py:341-344`, `engine/gates.py:21-25`, `engine/procedure.py:74-76`, `engine/audit.py:129-131`, `engine/interview.py:61-64`, `engine/incident_types.py:326-327`, `collection/ingest.py:368-370`.
- Each is `return config.env("LORE_X_MODEL", "claude-<family>-5-5")`. The default model for every stage is decided in 17 module bodies, not in `config.py`. README documents seven; two of those (`LORE_TRIGGER_MODEL`, `LORE_SUMMARY_MODEL`) no longer exist in code; 16 that do exist are undocumented. DESIGN.md "Which model does what" lists 8 stages; the code has about 20 jobs.
- Alternative: one table in `config.py` (`MODELS = {"estate": "claude-opus-5-5", ...}`; `config.model(stage)` reads `LORE_<STAGE>_MODEL` else the table). README rows come from the same table. Deletes ~60 lines.

### 2. `LORE_EFFORT` is a setting nobody reads — config
- `gateway.py:153-154` falls back to `config.effort()` only when `effort` is None. 21 of 24 call sites pass `effort="medium"` literally. README says it is "the default reasoning effort. Part of the cache key" — neither is true (there is no cache; see 5).
- Same for `LORE_MODEL`: used only by `gateway.ping` and as `json_call`'s fallback, which every caller overrides.
- Alternative: drop every literal `effort="medium"`; give the three that want `low` (`incident_types.py:389`, `ingest.py:384`, `gateway.py:179`) a per-stage override next to the model table.

### 3. Max tokens, retries, backoff, timeouts and fix loops decided in six places — config
- `gateway.py:80` (3 attempts), `gateway.py:91` (`sleep(20 * (attempt + 1))`), `model_route.py` (`max_retries: 8, timeout: 300.0`): one failing call can be tried 3 × 9 times over 15+ minutes; nobody can see that from `.env`.
- `adapter_builder.py:29` `FIXES = 2`, `estate_build.py:287` `range(2)`, `onboarding.py:329` `range(4)`, `interview.py:31` `MAX_STEPS = 8`.
- `max_tokens` literals: 64000 ×7, 48000, 32000, 16000 ×7, 8000 ×3, 4000, 2000.
- Alternative: `config.py` holds the defaults; the gateway applies them; a call that needs less passes it.

### 4. Twenty-four copies of the same job wrapper; four copies of the same text-call wrapper — structural
- Every agent writes: build `task`; `def make(): return gateway.json_call(None, gateway.cached(task, MARK), SCHEMA, max_tokens=..., effort="medium", model=model(), stream=True)`; `gateway.job(kind, {"v": n, "model": model(), "task": task}, make)`. 24 sites across learn, references, estate_build, onboarding, source_extract, runbook, runbook_merge, summarize, gates, procedure, incident_types, ingest.
- `gateway.job` (`gateway.py:163-170`) reads only `key_parts["model"]`. The `"v"` and the full `task` (often 100 KB) are passed everywhere and ignored — a fossil of the removed reply cache.
- Text calls duplicate a 12-line `stop == "refusal"` / `"max_tokens"` block: `adapter_builder.py:44-51`, `incident_graph.py:58-67`, `source_extract.py:72-80, 346-353`, a fifth variant at `onboarding.py:333-336`. `call()` itself does not raise on a cut-off reply.
- `estate_build._json_job` (`estate_build.py:236-242`) is already the helper everyone needs; it lives in the wrong module.
- Alternative: one `gateway.ask(kind, task, *, schema=None, system=None, mark=None, model=None, max_tokens=None, effort=None, stream=True)` that opens the job span, splits on `mark` for the cache, raises on refusal/max_tokens and parses when `schema` is given. `job`, `call`, `json_call`, `cached` collapse into it (`converse` stays for the two tool-using agents). ~150 lines gone across 15 modules; tests stub one seam instead of five per module (`engine/tests/conftest.py:55-80` patches `_call`, `_group_call`, `_render_call`, `_guard_call`, `_fork_call`).

### 5. The gateway docstring and the docs describe a reply cache that was removed — mechanical
- `gateway.py:5-8` vs `gateway.py:164` ("Every call is real; nothing is saved") and `engine/tests/test_framework.py:68-74`. README ("reply cache"), DESIGN.md ("Every model reply is cached on its input") repeat it. Removed in commit `1352eda`.

### 6. Prompts are filled four different ways, and a missing placeholder fails silently — structural
- `str.replace("{schema}"/"{task}")`: adapter_builder, onboarding, estate_build. `str.replace("<schema.yaml>")`: incident_graph. Concatenation `PROMPT.read_text() + MARK + context`: learn, references, source_extract, runbook, runbook_merge, summarize, incident_types, ingest. `rules.md` prepended by hand in five places with different separators.
- `str.replace` never complains: lose `{task}` from `prompts/estate/match.md` and `estate_build.py:237` sends a prompt with no records. `onboarding.py:341-344` chains six replaces, so a `{report}` inside the research text would be substituted too.
- Alternative: one `prompts.load(name, **fields)` that raises if a `{field}` the file names is missing or a supplied field is unused.

### 7. Code groups and assembles the model's output in references and estate matching (rule 1) — structural
- `references.py:156-182` `_repair`: merges the AI's groups that share a graph node, strips rows, invents groups "left out by the AI", rewrites `sure`/`why`. `references.py:312-313` `_thing_type` picks a type by `Counter.most_common`.
- `estate_build.py:306-326`: after the re-ask loop (287-305, the right pattern), code still fixes what the second answer gets wrong (`taken`, `banned`, `:split` keys, "the AI didn't place it"). `estate_build.py:565-567` picks the lead record by a vote.
- `runbook_merge.py:324-337`: the model's `runbook_node` is overwritten with no record; `272-275` sets a suggestion to `None` silently.
- `runbook.py:220`, `source_extract.py:523`: code sorts the model's steps/forks after the checks already flagged order.
- `estate_build.py:415-416, 465-466`: picks for unknown ids dropped without a flag.
- Alternative: keep the model's answer, add a `problems` list from the code check, re-ask once with the problems, else store `sure: False, why: <problem>` for the person.

### 8. Free-text parsing with regexes and silent fallbacks — mechanical
- `onboarding.py:282-291, 340`: `_json_block` tries every fence; if none parses the whole reply becomes `{"summary": text, "points": [], "open": []}` with nothing marking it unparsed.
- `adapter_builder.py:55-57`: `_yaml` takes the first fence or the whole text; prose becomes "YAML".
- `source_extract.py`: `json_call` results are `json.dumps`ed (241, 435, 496) only to be `_parse`d back (265, 462, 518) so test stubs can return strings.
- `source_extract.py:356-398`, `learn.py:70-83`, `references.py:49-66`, `learn.py:316-324`: markdown tables parsed by `split("|")` and header names; four modules depend on the exact table shape of `prompts/replay/write.md` and `prompts/summarize/render.md`; a renamed column silently drops rows. Keep the column names in one constant the parsers and checks share.

### 9. Two ways to get free text: raw `call()` vs `json_call(TEXT_SCHEMA)` — mechanical
Raw: `source_extract.py:74, 347`, `adapter_builder.py:45`, `incident_graph.py:60`. Envelope: `summarize.py:362-363`, `gates.py:34-35`, `procedure.py:86-87`. Pick the envelope and delete the other.

### 10. Prompt caching applied by hand and unevenly — mechanical
Six modules each invent a marker; `runbook_merge`, `summarize`, `gates`, `procedure`, `audit`, `incident_types`, `ingest` never cache though their prompts are large and repeated.

### 11. Dead and stale code around the agents — mechanical
`learn.py:21` `import re` unused; `learn.py:33` `THINGS_PROMPT` unused; `summarize._call(kind)` unused parameter; `source_extract.load(number, kind)` with one legal value; `incident_graph.build_graph` zero callers; `runbook.py:125-128, 228` mid-module imports; `model_route.py` imports `NoApiKey` from `gateway` (cycle); `references.py:23-24` imports eight private names from `learn` while `learn.py:223-225` imports `references` lazily; `gateway.py:77-79` and `108-109` build the same attribute dict twice.

### 12. Retry policy is route-specific though the route is a setting — config
`gateway.py:67` catches Anthropic exceptions only; on Bedrock the gateway retry never fires. Each retry calls `_reserve_call()`, so a call retried twice costs three of `LORE_MAX_MODEL_CALLS`.

### 13. Tool version pinned in a module — config (minor)
`onboarding.py:166` `SEARCH = {"type": "web_search_20260209", ...}`.

## Verdict
The gateway idea is right and mostly real: every call goes through `gateway.py`, structured outputs are used for almost every JSON reply (no JSON repair anywhere), traces carry only metadata, and the `check_*` functions are genuinely flag-not-fix. The disease is the gateway's edge: it exposes four primitives and leaves model id, effort, max tokens, cache marker, stop-reason handling and the job span to every caller, so 15 modules each rebuilt the same 10–20 lines with their own defaults. The second, smaller disease is rule-1 drift in the two newest agents (references, estate matching) and runbook_merge, where code quietly repairs model output instead of flagging it.

## Five changes with the biggest payoff
1. One `gateway.ask()` plus `prompts.load()` (findings 4, 6, 9, 10). ~15 modules, −200/+60 lines.
2. Model/effort/limits table in `config.py`, README generated from it (1, 2, 3, 13). 18 modules lose `model()`.
3. Stop fixing model output in code (7). ~4 modules, ~80 lines.
4. Fix the docs and delete the fossils (5, 11). ~10 files, ~60 lines removed.
5. Mark unparsed replies instead of defaulting them; one constant for the replay/render table columns (8).

## Could not judge without running
Whether prompt caching ever hits; which retry layer absorbs rate limits; SQLite contention in `_reserve_call` under parallel threads; whether `onboarding.research`'s four-iteration `pause_turn` loop is enough for an 8-use search.
