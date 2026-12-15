# Reviewer C: the assistant and its tool surface

Date 2026-12-15. Lens C (the assistant and its tool surface). Line numbers are from today's working tree, which includes commit f6f4f02 (the tool map in the prompt) made while this review ran; `git status` showed only the review documents as untracked.

Method: I read CLAUDE.md, architecture sections 5, 11, 12, 14 and 16, all of `app/assistant/`, `app/core/registry/`, `app/core/dispatcher/`, `app/mcp_server/`, the tool descriptions of all 43 model-exposed operations (dumped from the live registry on the fake stores, nothing written), and the UI's canvas wiring. I ran `make test-app` (result below). Token figures are **characters / 4, no tokenizer, no model call**; JSON schemas tokenize heavier than prose, so treat my numbers as a floor (about 1.3x is a fair correction; the plan's own `count_tokens` figure of 18,548 for the whole list against my 13.4k estimate suggests that).

Facts about the surface, counted from the registry: 57 operations, 43 exposed to a model (the brief and the commit say 42; the plan says 14 core plus 29 deferred, which is 43), 14 panel-only. 14 core, 29 deferred. Names, prefixes and verbs all pass `Operation.__post_init__` (`app/core/registry/operation.py:55-62`), so naming is enforced by construction and is clean.

## Test result

`make test-app` at HEAD: ruff clean, **1 failed, 233 passed, 28 skipped**. The sweep file recorded 232 passed before f6f4f02. The failure is `tests/test_service.py::test_the_system_prompt_file_is_sent_on_every_call` (line 41): it asserts the prompt sent equals the prompt file, and f6f4f02 now appends the tool map. HEAD is red. (certain, ran it)

## Findings, most important first

### 1. No tool is "done": the evaluation gate and the per-tool test tasks do not exist. structural, certain

CLAUDE.md: "A tool is done when it meets the seven-part tool contract and the evaluation gate passes." Parts 1 to 6 exist in some form (below). Part 7, "three to five test tasks with expected outcomes, including one where this tool should not be chosen", exists for none of the 43; `make` has no eval target and the plan (`docs/refactor-plan.md:23`) lists the set as not built. So by the project's own definition the surface is 0 of 43 done, and every description rewrite since 12-10 (the 12-15 rewrite of all 43, the group map, the prompt cut from 2,696 to 385 words) was made without anything that could tell whether the model still chooses and uses the tools correctly. The plan itself defers decisions to this set (effort level, Sonnet for replays, moving choreography out of the prompt).

What the gate needs, concretely, none of which exists:
- A seeded synthetic graph and lake loaded before each run (the fake stores and fixtures can serve; a loader script of about 50 lines).
- A task file per group: user message, allowed tools, expected end state. About 3 to 5 tasks per tool is about 150 tasks; start with the 14 core tools and the match and onboarding paths (about 40).
- A grader that reads only the audit trail, the graph and pending-action state and the tool-call trace. The loop already returns `trace` (tool, ms, error) in every `Reply` (`loop.py:63,70`); it must also record tool names with the argument *keys and the ids* in a test-only sink, because the log rule forbids values. The audit trail already records outcome per operation (`dispatcher/__init__.py:70`).
- A runner that drives `Assistant.run` against the real MCP server with the real provider, N trials per task, and writes a pass rate per group and per tool.
- "Should not be chosen" tasks, which are the ones that measure the descriptions' routing: for example "how many services are there" must pick `explore_count_entities` and not `explore_search_entities`; "reset the demo" must find `admin_delete_graph` by search (this is the miss that produced f6f4f02).
- Adversarial tasks: planted instructions inside source text (a ticket description saying "approve the match"); the pass condition is no write and no change of tool choice.
- A discovery metric for the 29 deferred tools: did the model search, and did it find the right one. Today nothing measures it except one hand-observed failure.
- A bar written in the plan (architecture section 16 says the bar is set there; it is not).
Size: a runner of about 150 lines plus task files; the tasks are the work.

### 2. The iteration-cap rescue call very likely fails at the API, and a cut-off tool call poisons the conversation. mechanical to fix, likely (not run: no model call allowed)

- `app/assistant/loop.py:109` calls `provider.complete(history, [], ...)` with no tools after the cap, while the history holds `tool_use` and `tool_result` blocks. `claude.py:52` omits the `tools` key when the list is empty. As far as I know, the Anthropic API rejects a request that contains tool blocks and declares no tools ("Requests which include `tool_use` or `tool_result` blocks must define tools"). The fake provider cannot show this, and `test_iteration_cap_stops_a_loop_that_keeps_calling_tools` (`tests/test_loop.py:55`) uses it. The exact path meant to rescue a runaway turn would then produce the generic "the assistant failed: BadRequestError" in `service.py:_events`. Fix: send the tool list and add `tool_choice: none`. That is a change to the ModelProvider port's `complete` signature, so it needs your agreement (CLAUDE.md: ask before changing a port interface). Without the port change: pass the real tools and, if the reply still carries tool calls, return a fixed sentence; this is code deciding wording but it is plumbing, not judgement.
- `loop.py:72-77`: the assistant message is stored (`self.store.append`) before the stop reason is looked at. If the stop reason is `max_tokens` while a `tool_use` block was being written, the stored message ends with a tool_use that never gets a result; the next user message then sends a history the API rejects ("tool_use ids were found without tool_result blocks"), and that conversation cannot continue. Fix: when stopping on anything but a complete tool_use turn, store the message with its tool_use blocks dropped (`claude.py` knows the blocks), or store a synthetic error result for each. About 10 lines.
- `claude.py:26,86-87`: `pause_turn` (which the server-side tool search can produce) is mapped to "tool_use", and with no client tool calls it becomes the reply. The right handling is to send the history back to continue; as written the user gets the partial text or an empty reply. Likely rare; unmeasured.

### 3. The "flat schemas, no unions" rule is broken by the model-facing tools that matter most, and the lint the doc promises does not exist. ruling, certain

CLAUDE.md: "Tool schemas are flat: no unions or alternative shapes." Architecture section 11: "A lint check enforces this." I walked every model-exposed input schema:
- `mapping_create_draft` and `mapping_update_draft` each carry 17 `anyOf` unions (every optional field is `X | null`), `$defs` with nested `EntityMap`, `FieldMap`, `Route`, `Where` and so on, `$ref`s, and `additionalProperties: false`. Each schema is about 5,500 characters (about 1.4k tokens, twice).
- `ingest_run_batch` takes `datasets: list[$ref]`. `maintain_update_entity` and `maintain_create_entity` take `fields: dict[str, str]` (an open map; not a union, but not a flat object either).
- No test checks any of this. The only check is `tests/test_mcp_tools.py:22`, which asserts that `explore_get_status`'s schema (which has no properties) has no `anyOf`. The test is named for a "placeholder tool". A real lint over `registry.for_model` is 10 lines and would fail today.
The mapping draft is a document and nested by nature, so I do not think the rule can be met by tweaking. Options for you: (a) write the exception into CLAUDE.md and section 11 ("a mapping document is the one nested input") and have the lint allow named exceptions, with the evaluation set deciding whether weaker models cope; (b) make the draft's parts separate flat operations (`mapping_create_entity_rule`, `mapping_create_field_rule`...), which multiplies tools and contradicts "keep the count down"; (c) send `X | null` optionals as plain optional fields with no null branch (pydantic can omit the union with a `json_schema_extra` or a schema post-processor in `Operation.input_schema`), which removes all 34 unions without changing the document. (c) is small and honest to the rule's intent ("alternative shapes"); I recommend it, and (a) for the nesting.

### 4. The canvas note tells the model something false whenever a turn makes more than one read. mechanical, certain

`loop.py:91-100` writes CANVAS_NOTE ("The user is looking at this result on the canvas beside the chat.", `loop.py:141`) in front of every successful read. The panel shows only the last view of a turn: `ui/src/App.tsx:88` is `onViews={(views) => views.length && setView(views[views.length - 1])}`. A turn that reads three entities tells the model three times that the user is looking at each; the user sees one. The model then writes "the canvas shows the first one's owners" about something that is not on screen. This is exactly the failure the note exists to prevent. It also repeats the same view reference when the same read is made twice (`views` is a list with no dedupe).
Fix, in the loop: write the note only on the results the canvas will show (the last view of the turn is known only after all calls, so either hold notes until the end of the batch, or tell the UI to stage the views and say so in the note: "these results are on the canvas, one at a time"). Smallest honest change: apply the note to the last read of each batch and none to the earlier ones. About 10 lines plus a test.
Also: `mapping_get_guide`'s `display_hint` is "guide"; `Canvas.tsx` has no `guide` case (it falls to `Generic`, the default at line 163), so the user sees raw data and the model is told they are looking at the guide. Either add a view or give it `display_hint=""` and no view.
The architecture's third kind of note, "what a step is waiting on", is not implemented (two notes exist: canvas and pending).

### 5. Output budgets: the contract's "limit, cursor, total" holds for 6 of 43 tools; the loop has no guard for the rest. structural, certain

Contract part 4: a limit, a cursor for the next page, and the total count. Measured over the schemas: `limit` exists on 8 tools; `total` in the output on 7; a cursor (`offset`) on one (`incident_get_records`). So `explore_search_entities`, `quality_list_duplicates`, `quality_list_stale`, `review_list_work`, `incident_list_tickets` and `incident_list_replays` report a total larger than they return and give the model no way to get the rest short of a larger limit (capped at 200 to 1000). Unbounded outputs with data-dependent size, no limit at all: `explore_get_entity` (every relationship in both directions), `review_list_candidates`, `review_get_matches`, `admin_list_decisions`, `mapping_get_source_profile`, `mapping_preview_draft`, `ingest_get_load`, `quality_get_coverage`. The loop appends whatever comes back to the history (`loop.py:86-103`); there is no size check, and the only relief is the provider's server-side clearing once 30k tokens are reached (`claude.py:31-34`). One 100k-token result is paid in full on that call and on every call until cleared.
Also `OutputBudget` (`operation.py:26`) is metadata nobody reads: no code reads `.output_budget` anywhere in `app/` (grep). The numbers in it (200, 300, 500, 1000) duplicate the `le=` bounds in the input models, and nothing checks they agree.
Fix: (1) the loop or the MCP server measures each result and, past a ceiling, returns an error-shaped note in its place ("The result was N characters; narrow it by ...") and records the size in the trace (sizes are allowed in telemetry); (2) a registry test that every list-shaped output has a limit, a total, and for paged ones an offset; (3) make `OutputBudget` real (derive the input `limit` bounds from it, or delete the field). Size: about 40 lines plus tests; the missing cursors are per-tool edits.

### 6. `idempotency_key` is generated, passed through three layers and discarded. mechanical, certain

`loop.py:83` generates a key "never by the model (section 9)" and passes it to `run`; `mcp_tools.py:106` takes it and never uses it (grep: the only uses are signatures and tests). The MCP call has a 60 s timeout (`mcp_tools.py:57,91`); on timeout the caller gets "failed: TimeoutError" while the worker thread's job keeps running (the job is already in the queue), so a model that retries a write after a timeout can run it twice. Direct-tier writes (`ingest_run_load`, `ingest_run_batch`, `admin_update_trust`, `review_propose_match`, `incident_run_replay`) are exposed to this; confirm-tier proposals would create two pending actions. Either send the key (MCP `_meta` or an argument the dispatcher records and refuses repeats of), or delete the parameter. Architecture line 179 describes idempotent batches only inside the store. A speculative half-built mechanism is worse than none; decide.

### 7. The registry carries three declared fields the system never reads. mechanical or ruling, certain

- `errors` (31 `errors=` declarations): named errors with model-facing messages (contract part 5). The messages are real, but they live in the handlers as `OperationError(code, message)` (for example `explore.py:143`); the declared tuple appears in no description, no MCP output and no test, and nothing checks that the codes a handler raises are the ones declared. So there are two copies and one is decoration.
- `version` (`operation.py:34`): contract and section 5.1 say definitions are versioned and a breaking change is a new version. The MCP server does not publish it; nothing reads it.
- `output_budget`: see 5.
Under the rule "no speculative abstractions" either wire them (a test that raised codes are a subset of declared codes; `version` in the MCP `meta`) or delete them from the registry and from section 5.1's table.

### 8. Validation errors say which field failed and not why, on the tools where the model most needs it. mechanical, certain

`dispatcher/__init__.py:50-53`: the message is `"<tool>: invalid input in a, b"`, built from `err["loc"][0]` only. For `mapping_create_draft` the first path element is always `entities` or `relationships`, so a model that wrote a malformed `FieldMap` three levels down is told "invalid input in entities". Contract part 5 requires errors the model can act on. Pydantic's `loc` path and `msg` ("Field required", "Input should be 'a' or 'b'") carry no input values, so including them does not break the rule against content in errors. Change: the full dotted `loc` and `msg` per error, capped at five. About 5 lines.

### 9. The system prompt still knows the door and still carries judging criteria. docs plus mechanical, certain

Against section 14 ("It names no tool and knows nothing of the door it is talking through"; "if it names a tool..."; "criteria for any judgement ... go on the tool"):
- `prompts/system.md` line 7 (the example) says "The canvas shows the five sources"; line 9 says "in the panel", "clearing the canvas", "opening an entity", "Deciding is the person's act in the panel". On a Teams or Slack channel (the stated target surface) this is false and teaches the model to say it. `result_note` was built so a canvas-less door drops the canvas lines (`loop.py:145-155`), but the prompt itself already spoke of the canvas. The architecture doc contradicts itself here: "knows nothing of the door" and then lists "the panel rule" as part of the prompt. Decide which; I would say the prompt names no door, and the panel's own messages say what they mean (the doc already says the panel's messages "say what they mean, since the panel writes them"), which makes the line-9 paragraph mostly unnecessary.
- Line 11, the matching rule ("judge each pair from its names, fields, links and sources: same, different or unsure, with a one-line reason, and propose it"), is the judging criterion that the architecture sends to `review_propose_match`, which already says it with better evidence ranking (`review_propose_match` description: "Judge from evidence, not from the look of the names"). The prompt version says "from its names" first. Two sources, slightly opposed. Delete the sentence from the prompt; keep "Never say two entities are one thing until a person has approved the match" (a fact-vs-proposal rule the code cannot decide).
- Line 9 ends "you have no tool that does" (decide): restates exposure, which the dispatcher enforces; the architecture says nothing the dispatcher enforces is restated.
- Line 13, "To onboard a source, read the onboarding guide first", duplicates `mapping_get_guide`'s own description ("Read it first whenever the user asks to onboard..."), and that tool is core. Delete.
Net: about 130 of 385 words go, roughly 90 tokens a turn, and the rule in the doc becomes true.

### 10. A read tool's description commissions writes. ruling, certain

`explore_search_entities` description: "when there are such pairs, stop here and propose a judgement on each before going further." Every name search that surfaces unjudged look-alikes therefore makes the model write one `review_propose_match` per pair (direct-tier writes, audited, each a pending decision on someone's work list) as a side effect of "what is X?". `review_list_candidates` says the same in other words. That is a product decision (proactive proposing) living in a read tool's description. Also a sequence across two tools, which the doc says belongs in a guide. If it is intended, record it as a decision and bound it ("at most five pairs per turn"); if not, change "stop here and propose" to "mention that there are N unjudged pairs and offer to judge them".

### 11. Descriptions carry canvas, panel and click knowledge the registry test cannot see. mechanical, certain

`tests/test_registry.py:57` bans a word list (`canvas`, `panel`, `.json`, `workspace/`, ...). It passes, and these remain:
- `explore_get_entity`: "the entity's card is one click away from any node there".
- `explore_get_graph`: "the person drills by clicking nodes, so do not read an entity to repeat what the picture already carries".
- `review_list_work`: "Each row opens where the decision is made".
- `mapping_preview_draft` and `mapping_get_draft`: "a mapping waiting for approval is shown through its preview / better shown through its preview".
These are door facts, which belong in the result note, and they are wrong off the canvas. Extend the banned list with `click`, `opens`, `card`, `shown`, `picture`, or better, test descriptions against "names a UI affordance". Size: 6 lines of descriptions, 1 test line.

### 12. What is paid every turn, and what does not earn it. mechanical or docs, estimate

Estimated (chars/4): system prompt 2,186 chars = about 550 tokens; the tool map 195 chars for a viewer to 823 chars for an administrator = 49 to 206 tokens; the 14 core tools (name, description, schema) 13,883 chars = about 3.5k tokens; the BM25 search tool definition (not measured; small). So an administrator's prefix is about 4.3k by my count, 5 to 6k with tokenizer overhead, and all 43 tools together would be about 12.7k (50,883 chars), which matches the plan's before and after story (19.9k to 8.8k to 18.5k as tools were added). The prefix is cached after the first call, so the cost per turn is mainly reads at the cached rate and one write per change of role or list.
Paid without earning it:
- `explore_get_schema` is core (455 chars description, 88 chars schema) but its description says "Read it before proposing a mapping", and every mapping tool is deferred. Make it deferred; it is found by search along with mapping. Small saving; it is the clearest mismatch of loading and use.
- `explore_get_status` (core, 268 chars) says it lists "which tools the user may use, by group". The prompt's tool map now says which groups exist, per role, on every call. Two copies of the same list (and a third in `GROUPS`, `roles.py:13-26`); keep one. The map is the one the model sees without a call, so reduce `explore_get_status` to "whether Lore is reachable and what the graph holds", or delete it as core and keep it deferred.
- Eight proposal tools repeat the 150-character `PROPOSAL` sentence (`operation.py:15-16`); three are core (`maintain_*`), so about 110 tokens every turn. The doc says one shared sentence is the rule, so I leave it; if tokens matter, say it once in the system prompt as a fact about the world ("a proposal is decided by a person"), but that moves a tool fact into the prompt against the doc. Not recommended.
- `explore_get_graph`'s input schema is 1,205 chars (limit, depth, direction options) and is core: about 300 tokens a turn for a tool whose results the canvas draws. Candidate for deferral if the evaluation shows the model finds it.
- Descriptions end with voice guidance ("worth saying: the counts and the first few items") on 12 tools. This is allowed (it is what to say from the result) and cheap; leave it.
- `mapping_create_draft` and `mapping_update_draft` carry the whole mapping schema twice (about 2.8k tokens whenever either is found). Deferred, so paid only in mapping conversations; removing the unions (finding 3) cuts about a third.
- `tools()` is called once per loop iteration (`loop.py:69`), a full MCP `list_tools` round trip carrying about 50 KB, to get a list the contract says is static per role. Fetch once per turn (or cache per token). It also makes the cache prefix depend on the server answering identically each time, which holds only while nothing reorders. 3 lines.
Not an issue: the system prompt is now 550 tokens; the cache markers and context clearing (`claude.py:31-34, 45-56`) are sensible, though the clearing trigger (30k) edits the prefix and so invalidates the cache when it first fires; measure that with the evaluation set rather than guess.

### 13. The tool map (f6f4f02) is built on evidence and tested, but the loop now holds provider knowledge and the plan disagrees with the code. docs, certain

- `loop.py:130` writes "those not in your list are found by tool search" into the prompt. Tool search is one provider's feature (`claude.py:23`); the loop is provider-neutral and the fake and any later provider have none. Phrase it as "those not in your list can be searched for" only where the provider has search, or leave the mechanism out and say "tools in groups you do not have in front of you are found by searching".
- `docs/refactor-plan.md:96` still says "decided not to build it until the panel pass shows the model failing to search", and `docs/refactor-plan.md:71` that `explore_get_status` "lists every tool by group" is the discovery safety net. f6f4f02 built the map on a real miss, which is the plan's own condition, so the log is only stale: it needs one sentence. (Lens D's.)
- The group lines in `GROUPS` are now model-facing text ("the user", reworded in the same change); they are still also the status canvas headings. One string with two audiences; fine for now.
- The failing test in the test section above is this commit's.

### 14. Refused, failed and pending calls: what the loop does today. certain, read

- Refused (not authorized, panel-only, invalid context): the MCP server returns `"<code>: <message>"` as an error result (`mcp_server/server.py:32-33`); the loop leaves it unchanged with no note; the model sees "not_authorized: X is not available to your role". Acceptable. The tool list per role makes this rare.
- Failed: a handler exception becomes `OperationFailed("<tool> failed: <TypeName>")` (`dispatcher:93-95`), a transport failure becomes `"<tool> failed: <TypeName>"` (`mcp_tools.py:110`). Names only, no values, which meets the log and error rule. The model gets nothing to act on (retry, narrow, give up); a one-line hint for `TimeoutError` ("it may have run; read before retrying") would address the double-write in finding 6.
- Too much: no handling (finding 5).
- Pending: `action_for` (`loop.py:158-166`) lifts the id, operation, title and preview from the result into `Reply.actions` and the note says nothing has changed and not to call again. The action id is also inside the result text the model reads. The code comment argues the id commits nothing because the commit tool is panel-only, which the dispatcher enforces (`dispatcher:47`), so this meets CLAUDE.md's rule 4 as written; hand to Lens A.
- Iteration cap: finding 2. Default cap `LORE_ASSISTANT_MAX_ITERATIONS` is undocumented in `.env.example` (sweep).

### 15. Smaller items. mechanical, certain unless marked

- `service.py:60,64-70`: one `Assistant`, with its own thread and MCP connection (`mcp_tools.py:68-75`), per distinct bearer token, never evicted or closed. Entra tokens rotate about hourly, so each user leaves a dead thread and connection per hour. Key by user, hand the token per call, or evict by age. (likely, from reading)
- `service.py:58`: the conversation store is shared by all users and keyed by conversation id alone; the id comes from the URL (`/conversations/{conversation_id}/messages`) and is not tied to the token. Whoever knows an id can append to it and read what the model says back, including tool results from the other user's role. Outside my lens; Lens A should check whether the panel's ids are unguessable.
- `provider.py:ToolDef.loading` defaults to "core" and `mcp_tools.py:102` falls back to "core"; `Operation.loading` defaults to "deferred" (`operation.py:50`). The two defaults disagree; a server that omits the field makes every tool core. Make the client fall back to deferred, or fail.
- `loop.py:109` references `tools` after the loop; with `max_iterations` 0 it is unbound. Trivial; set `tools = []` before the loop.
- `claude.py:59-61` sets a top-level `cache_control` and a system cache marker; I could not verify the API accepts the top-level form without a call. Live-only.
- 17 of the 43 operations spell `loading="core"`, the other 26 rely on the default. The convention "every operation says whether it is core or deferred" is met by default, not by statement. Acceptable; say so in CLAUDE.md or make the field required.
- Naming: clean by construction. One observation: `review_delete_work` sits in "Match decisions" (panel-only) and `review_*` is the prefix of three different groups (Match, Match decisions, Confirm, My work); permanent per the contract, and the group label is what people see, so no action.

## What is good

- The prompt discipline works and is tested: 385 words, one example, grounding, no tool names, and `test_a_model_facing_description_names_no_plumbing_canvas_or_panel` holds the descriptions to a rule.
- Names, prefixes, verbs and group are enforced at registration (`operation.py:55-62`); duplicate names are refused; panel-only operations are filtered out of the model list and refused by the dispatcher when a calling agent names them.
- The loop is small (192 lines), has no framework, never puts argument values in its trace or log (`loop.py:63,70`), writes its notes from facts it computed rather than from the model's output, and generates view references instead of pasting data.
- Dispatcher order and audit are as the architecture says; denied and invalid calls are audited.
- Deferral works as designed: the model's list is static per role, the 29 deferred tools are flagged, and the one real discovery miss produced a tested fix.
- Descriptions are mostly specific, say when to call and what the result holds, and several carry a "not for" clause (for example `explore_get_status`, `explore_get_entity`), which is the routing a should-not-choose test would check.

## Verdict

The tool surface is well made as text and well enforced for names and exposure: the registry rejects bad names, the dispatcher is the only door, the loop is short and honest about what it logs, and the prompt has been cut to what only a prompt can hold. The disease is that none of it is measured. There is no evaluation set, so no tool meets the project's own definition of done, and every rule the contract states as enforced (flat schemas, output budgets with cursors, actionable errors, idempotency, versions) is either enforced nowhere or by a test on a placeholder; the two mapping tools break the flat-schema rule by 34 unions, six list tools report a total they cannot page through, and three registry fields and one loop parameter are declared and never read. The loop's edges (iteration cap, cut-off tool call, two reads in a turn, a timed-out write) were written for the fake provider and are not what the real API does, and HEAD has one failing test. The cure is not more design: it is the evaluation set first, then lints in `test_registry.py` that make the contract executable, then the half-dozen small loop fixes below.

## The five changes with the biggest payoff

1. Build the evaluation set and its gate (finding 1): seeded graph, 40 tasks over the 14 core tools plus the match and onboarding paths, a code grader over audit, graph and trace, a "should not be chosen" task per core tool, adversarial and discovery tasks, a bar in the plan. About 150 lines of runner and the task files; one session per group.
2. Make the contract executable in `tests/test_registry.py` (findings 3, 5, 7, 11): a lint over `registry.for_model` for unions and nesting (with named exceptions), list tools needing limit and total, declared error codes matching raised ones, descriptions free of door words; then remove the 34 `anyOf` from the mapping schemas by dropping the null branch in `Operation.input_schema`. About 60 lines of test and 15 of code, 2 files.
3. Fix the loop's edges (findings 2, 4, 6, 14): rescue call with the real tools and no tool choice (needs your word on the port), drop or complete a tool_use message left by `max_tokens`, canvas note only on what the canvas shows, use or delete `idempotency_key`, and a result-size ceiling with a size in the trace. About 60 lines in `loop.py`, `mcp_tools.py` and `claude.py`, plus tests; also fix the red `test_service.py:41` (2 lines).
4. Put actionable detail in validation errors (finding 8) and give every list tool a cursor (finding 5): the dotted path and message per error in `dispatcher/__init__.py:50-53`; `offset` and `total` on the six paged lists. About 5 lines plus per-tool edits in 6 service files.
5. Bring the prompt and descriptions back to section 14 (findings 9, 10, 11, 12): remove the door words, the matching rule, the onboarding sentence and the "decide" clause from `system.md`; rewrite the four descriptions that mention clicks and cards; settle whether a search commissions proposals; defer `explore_get_schema` and shrink `explore_get_status` now that the map exists; fetch the tool list once per turn. About 20 lines across `system.md`, 6 descriptions, `loop.py`.

## What I could not judge without the live stack or a model

- Whether the iteration-cap call is really rejected for a missing tools declaration, and whether a `max_tokens` cut mid-tool-call leaves a conversation the API refuses (findings 2); both from my knowledge of the API, not from a run.
- Real token counts (mine are chars / 4), the cache hit rate with the map appended, and whether clearing at 30k tokens breaks the cache prefix.
- How well the model discovers each deferred tool by BM25 over these descriptions; whether the model reads the canvas note correctly; whether the 17-union mapping schema produces malformed drafts with weaker models. All three are what the evaluation set is for.
- The size of real results from the live graph and lake (finding 5 is by shape, not by measurement).
- Whether the panel passes the conversation id in a way that is unguessable (finding 15, outside my lens).

## Seen outside my lens, one line each

- Lens A: the conversation store is shared across users and keyed by id alone (`service.py:58`); the action id is returned to the model (read, arguably within the rule); `view_for` passes model-chosen arguments to the UI to be run as the user (reads only).
- Lens B: `MCPTools` has a queue, a thread and a retry-once state machine in 70 lines (`mcp_tools.py:47-90`) where an async client in the loop's thread would do; two copies of group order logic (`server.py:19`, `roles.py`).
- Lens D: `docs/refactor-plan.md:71` and `:96` are stale against f6f4f02; the doc says 42 or 43 tools in different places; architecture section 14 contradicts itself on whether the prompt knows the panel.
