# Reviewer B: structure and maintainability

2026-12-15. Lens B, structure and maintainability. Line numbers are from today's working tree (HEAD f6f4f02, clean apart from the review folder).

What I ran: `make test-app` (result in B3), an AST pass over `app/` for imports, a registry dump (57 operations, their fields, their input schemas) with the fakes pinned, a comparison of the registry's display hints against `ui/src/Canvas.tsx`, and greps for every workspace key prefix, every `SCAN`, every duplicated helper. Everything else is from reading whole modules: the spine (registry, dispatcher, ports, wiring, shared), both graph adapters, explore, review, pending, work, trust, admin, maintain, incidents, replays, onboarding (in outline, plus the ingest path in full), the assistant service, loop, provider and replay job, the API, the MCP server, and the panel's api client and canvas.

Marks: **structural** (needs a redesign), **mechanical** (a safe local edit), **docs**, **ruling** (the owner decides first). Confidence: **certain** (seen, and run where it can be), **likely** (read, not run).

---

## Findings, most important first

### B1. Operational state has no port. Nine services each keep their own files in the workspace
**structural + ruling · certain**

The architecture's decision (section 3) reads "until it exists, proposals and decisions live as files in the workspace". That deferral never got an interface. Each service reads and writes the workspace `ObjectStore` directly, in its own JSON layout. I counted 14 key prefixes. Several modules know layouts that belong to another module:

| prefix | modules that know it |
|---|---|
| `loads/` | onboarding.py, work.py (`latest_records`, 63-80), summary.py |
| `active/` | onboarding.py, pending.py:136 |
| `matches/` | review.py:145-154, admin.py:170, 207 |
| `confirmations/` | work.py:37, 160, admin.py:171, 207 |
| `batches/` | onboarding.py:675, admin.py:159, 198 |
| `drafts/ previews/ approvals/ profiles/` | onboarding.py, plus admin.py:31-32 by name (`AREAS`) |
| `trust.json`, `work/dismissed.json`, `pending/`, `replays/`, `requests/` | one module each |

Why this hurts, against the project's own rules:
- **Every operational record must carry `client_id` and `domain`** (CLAUDE.md, Core rules). None does. `grep client_id app/core/services app/core/mapping` finds only the `Scope(ctx.client_id, ...)` constructions. `Proposal`, `Draft`, `PendingAction`, `Replay`, confirmations, dismissals and the trust table carry no scope at all.
- **"Check the operational store's SQL is portable."** There is no SQL, so the question has nothing to check. The real question is that the de facto schema is spread across nine files. No conformance suite pins it, so whoever writes the relational adapter later has to reverse-engineer it from the services.
- **Read cost.** Every read lists a prefix and then gets every object under it:
  - `review._all` (review.py:144) does this, and `explore_search_entities` calls it on every search through `open_proposals_among` (explore.py:83) and `unjudged_pairs` (84).
  - `explore_get_entity` on any entity with two or more sources calls `work.latest_records` (explore.py:168). That reads the whole newest `entities.jsonl` of every dataset on every card open.
  - `pending.mine` (pending.py:173-188) writes during a read: it voids expired actions as it lists them.
- **Concurrency.** `trust.json` (trust.py:84, 111) and `work/dismissed.json` (work.py:314) are single-file read-modify-write with no guard. Two administrators' edits can lose one another. This matters less while there is one demo user, but nothing records the limit.

Alternative: add an `OperationalStore` port now, with repositories named for what exists today (proposals, mapping drafts with their approvals and the active pointer, loads and runs, pending actions, confirmations, dismissals, trust order, replays and replay requests). Its first adapter is the current object-store JSON layout, moved verbatim, so behaviour does not change. Then add a fake and a conformance suite, and put `client_id`/`domain` on every record. The relational adapter later becomes a second implementation of a pinned interface rather than an archaeology project. Section 7 already names the port. It is a new port interface, so it is the owner's call (CLAUDE.md, Working rules).

### B2. Whole-graph scans and per-row reads, against "add a named port method; do not loop over single reads"
**structural + ruling · certain (read); cost on a real graph likely**

Each of these comments admits the gap:
- `SCAN = 100_000` followed by `graph.search(scope, "", ..., limit=SCAN)` in five services: graphview.py:32/151/158, quality.py:22/67/130, summary.py:14/42 (which counts sources by loading every entity, even though the port has `count`), and work.py:41/234.
- **Ingest is per row.** `onboarding._apply` (549-574) calls `find_by_source_key` per record (557), then `upsert_entity`. In FalkorDB, `upsert_entity` (graph.py:108-129) is a `get_entity`, an optional relabel and a `SET`: three or four round trips per row. `find_by_source_key` (104) is a label-less `MATCH (n)` filtered on `$k IN n.source_keys`, and the only index is on `id` per label (97). A 100k-row first load (architecture section 10) is several hundred thousand round trips, each scanning all nodes.
- Smaller loops of the same kind: explore.py:170 (`get_entity` per `not_this` id), pending.py:118-138 (`get_entity` per argument id, twice per create and again at commit), and incidents `list_tickets` (incidents.py:136-139), which gets every ticket object in the lake per call.

Alternative: the architecture's own port table already names `find_entities` (filter, paging, total), `count` (filter, group by) and a bulk `upsert_entities`. Add, with conformance tests:
- `list_entities(scope, type, include_retired, after, limit)`, cursor-paged, to replace the five `SCAN`s;
- `count_by_source(scope)` for summary;
- `find_by_source_keys(scope, source, keys) -> dict` and `upsert_entities(...)` for ingest, the second as one `UNWIND` query per batch in FalkorDB;
- an index on `source_keys`, or a source-key lookup node, built from the schema at `_ensure_indexes`.

### B3. `make test-app` reaches the running stack and is red today
**mechanical · certain (ran)**

```
$ make test-app
...
FAILED tests/test_service.py::test_the_system_prompt_file_is_sent_on_every_call
1 failed, 233 passed, 28 skipped in 24.27s
$ LORE_MCP_URL= .venv/bin/python -m pytest -q tests/test_service.py
4 passed in 4.22s
```

The cause:
- `app/shared/config.py:10-22` loads the repo's `.env` into `os.environ` at import.
- `tests/conftest.py:8-11` pins only four settings.
- `.env` sets `LORE_MCP_URL`, and the live MCP server is listening on 127.0.0.1:8020. So `Assistants.for_token` (service.py:63-70) connects to the running server, lists its tools, and the generated group line is appended to the system prompt the test compares.

The test is not wrong. The suite is reaching the live stack, against the memory rule "never the live graph or lake". Today only the MCP tool list is touched, but any test that goes through `Assistants` with a tool call would act on the live graph. The sweep's 232/232 was presumably taken with the stack down.

Alternative: stop loading `.env` inside `config` and let the entry points do it. The Makefile and the docs already say `set -a; . ./.env; set +a`. Failing that, have `conftest.py` blank `LORE_MCP_URL`, `LORE_API_URL` and `LORE_IDENTITY` and set an `LORE_NO_DOTENV=1` that `_load_dotenv` honours. About 10 lines in two files.

### B4. The spine depends on a service, and the service holds a back-reference to the spine
**structural + ruling · certain**

- `app/core/dispatcher/__init__.py:18` imports `services.pending`. Line 27 then does `pending.dispatcher = self`, and `approve_action` calls `pending.dispatcher.commit(...)` (pending.py:243) through an attribute typed `Any` (pending.py:101). That is a runtime cycle between the spine and a service, wired by mutation.
- `pending.describe` (pending.py:54-81) hard-codes a title for six operations that belong to maintain and admin. Adding a confirm-tier operation means editing pending.py, or it falls back to `"maintain update entity"`.
- `pending.versions` (136) knows onboarding's `active/<source>/<dataset>.json` key.
- `pending.ids_in` (84-91) is a copy of `dispatcher._target_ids` (102-110).
- The `pending is None` and review-tier branches (dispatcher:54-62) never run in a wired system. All 57 operations are direct or confirm.

Alternative: pending actions are tier enforcement, which is spine (architecture 5.4, step 4). Move `PendingActions` into `app/core/dispatcher/`. Have the dispatcher own both create and commit, and leave the three panel operations as thin handlers that call `dispatcher.commit_action(ctx, id)`. That needs no back-reference. Let the confirm operation's existing `preview` handler return the title as well (every confirm op already has a `preview`, so this needs no registry change), and delete `describe`. Keep one `_target_ids`. Touching the dispatcher needs the owner's yes.

### B5. Services reach into each other's private functions and files, with one import cycle
**mechanical · certain**

- `graphview.py:26` imports `work._confirmations` and `work._state`, and `work.py:34` imports `review._all`.
- `incidents.py:134` imports `replays` inside a function because `replays.py:28` imports `incidents`.
- `explore.py:21-23` imports from review, trust and work. `maintain.py:31` takes its write path from `work.correct`, so a Maintain operation's write lives in My work's service.

A newcomer changing a "private" helper in work.py breaks the graph view.

Alternative, before B1: make the shared reads public under honest names (`confirmations(workspace)`, `confirmation_state(...)`, `all_proposals(workspace)`), and move `correct` to maintain.py, which owns writes by hand. Break the incidents/replays cycle by passing `replays.statuses` into `incidents.list_tickets` from `wiring`, the way other dependencies arrive. After B1, these become repository calls and the cross-imports disappear.

### B6. The import rules contradict the design, and nothing enforces them
**ruling, then mechanical · certain**

Architecture section 6 says the hard rules are "enforced by lint rules and tests, not left to convention". Ruff selects only F/E4/E7/E9. There is no import-linter and no layer test. The sweep's AST script is the only check that exists, and it lives outside the repo. Three places where CLAUDE.md and the code disagree:
1. **Adapters importing `app/core/schema`.** "adapters import app/core/ports, app/shared, vendor libraries", yet "the FalkorDB adapter is built from `app/core/schema/`". `falkordb/graph.py:12` imports the schema, and the fake hides the same import under `TYPE_CHECKING` (fakes/graph.py:9-10) to stay inside the letter of the rule. **Ruling:** allow `app/core/schema` for adapters. The code is right and the rule is incomplete.
2. **Vendor clients outside `app/adapters/`.** CLAUDE.md says they appear only there, but `app/assistant/claude.py:20` imports `anthropic` and `mcp_tools.py:17-18` imports `mcp`. The assistant may import only `app/shared`, so its `ModelProvider` adapters cannot live in `app/adapters`. **Ruling:** say that the assistant holds its own adapters (`app/assistant/` is that boundary), or create `app/assistant/adapters/`.
3. **The assistant reaches the core over HTTP, not only MCP.** CLAUDE.md says the assistant reaches the core over MCP, but `assistant/replays.py:39-57` (`ApiCore`) and `service.py:135-140` call the HTTP API with the user's token. Architecture section 23 decided this deliberately. **Ruling / docs:** CLAUDE.md should say "over MCP, and over the API for panel-exposed jobs", or the job moves to the worker.

Also unenforced: "Tool schemas are flat". Three model tools are not: `mapping_create_draft` and `mapping_update_draft` (`$defs` and `anyOf`, about 5.5 KB each) and `ingest_run_batch` (`$defs`). The only flatness test checks one tool, `explore_get_status` (tests/test_mcp_tools.py:17-22, still named "placeholder tool").

Alternative: once the three rulings are made, add `tests/test_layers.py` of about 40 lines that walks `app/` with `ast` and asserts the rules as ruled, plus one registry test asserting no `$defs`/`anyOf`/`oneOf` in any model tool's input schema. Either fix the three schemas or record them as allowed exceptions in that test. Each rule then holds by test rather than by reviewers.

### B7. One record shape encoded as strings, parsed in many places; two adapters duplicate their helpers
**mechanical · certain**

- **"field:source" pairs.** These are parsed with `rpartition(":")[::2]` in ports/graph.py:84, work.py:85 and 348, admin.py:247, and explore.py:158. A source is taken from a key with `split(":")[0]` in review.py:137, summary.py:47, explore.py:146 and 168, and maintain.py:245.
- **The system-field list exists four times and the copies disagree:**
  - `ports/graph.py:46` `SYSTEM_FIELDS` has `status_by` but not `id`/`client_id`/`domain`;
  - `falkordb/graph.py:14` `SYSTEM` is never used;
  - `explore.py:134` `SYSTEM` adds `kind` and `name`;
  - `schema.yaml:11-21` `system_fields`, the list a mapping is checked against (mapping/__init__.py:286), lacks `status_by`.
- **Copied adapter helpers.** `_sources` is identical in both adapters (falkordb/graph.py:47-59, fakes/graph.py:13-25), and so is the schema field check `_fields(type, fields)` (falkordb:131-137, fakes:72-78). These are the sweep's one real clone cluster.
- Dead line: fakes/graph.py:118 `old["not_this"] = old["not_this"]`.

Alternative:
- Move `_sources` and the field check into `ports/graph.py` beside `merge_fields`, where the shared entity rule already lives.
- Give `EntityRecord` two methods, `sources()` (source names in key order) and `given_by()` (field to source), and replace the parsing sites.
- Derive one `SYSTEM_FIELDS` from `schema.yaml`, adding `status_by`, and delete the other three.

Net about −60 lines.

### B8. Composition is in one place for the core, but it is noisy and runs at import
**mechanical · certain**

`app/wiring.py` is the one composition root for the core, and the entry points use it. That holds, but:
- **Connects at import.** It builds every store at import (79-105), so importing `app.api.app` or `app.mcp_server.server`, or any test that does, connects to FalkorDB and S3 if configured.
- **No common dependency shape.** `build_registry` (43-76) passes dependencies positionally in five orders: `(graph, r)`, `(workspace)`, `(graph, schema, workspace)`, `(sources, workspace, graph)` and `(workspace, graph)`. It calls `load_schema()` 11 times, while onboarding loads the schema itself (onboarding.py:286, 466, 595).
- **A fake in the production path.** `graph=None` builds a fake inside the production root (47).
- Imports are interleaved, with adapters, ports and services mixed (5-24).
- **The docstring overclaims.** "the one place adapters are chosen" is not true for the model provider, which `assistant/service.py:77-91` chooses. That is legitimate given the import rule, but nothing says so.
- `Assistants._by_token` (service.py:61-70) keeps one assistant per token forever and holds raw tokens as dictionary keys.

Alternative:
- Add one `Deps` dataclass (sources, workspace, graph, schema).
- Have every service module expose `operations(deps)`, and make `build_registry(deps)` a loop over a tuple of modules.
- Move the module-level construction into a `build()` that the `__main__`s call, and keep a cached accessor for the route modules.
- Correct the docstring to name the assistant's own root.

About −30 lines.

### B9. `onboarding.py` is two groups in 1,049 lines
**mechanical · certain**

It holds 15 operations from two groups (Mapping and Ingest) and 50 definitions. The ingest half (`Run`, `_run_one`, `_apply`, batches and rejects, about lines 474-720) shares only `_current`/`_with_status` and the key helpers with the mapping half. Split it along the group line into `mapping.py` and `ingest.py`, with the shared draft lookups in mapping.py, which ingest imports. Do it together with B8, so that both receive the schema rather than loading it.

### B10. Registry fields that nothing reads, and fields that are not checked
**mechanical (drop) or ruling (keep and enforce) · certain**

- `excluded_roles` (operation.py:46, 63): none of the 57 operations sets it. This is speculative (brief rule 10).
- `output_budget` (44): declared on some operations, read by nothing (the dispatcher, the MCP server, the loop). Six list operations have none: `mapping_list_sources`, `mapping_list_templates`, `ingest_list_rejects`, `review_list_candidates`, `admin_list_decisions` and `review_list_actions`. Where a budget is enforced at all, it is by a pydantic `le=` on the input model, separately.
- `errors=()` on 14 operations. Some are right to be empty, but nothing distinguishes "has no named errors" from "not written yet".
- The `review` risk tier has a dispatcher branch and no operation.

Alternative: drop `excluded_roles`. Then either drop `output_budget` and say budgets live in the input model, or keep it and add a registry test that every `list`/`search` operation has one and that it equals its input's `limit` maximum. The registry format is the owner's call.

### B11. Small copies a newcomer has to keep in step
**mechanical · certain**

- **Ten empty input models.** `NoArgs` and `NoIn` both appear in admin.py (45, 211); the others are pending.py:198, `SchemaIn`, `CountIn`, `ListSourcesIn`, `ListTemplatesIn`, `GetGuideIn`, `StatusIn` and `TrustIn`. Use one `NoInput` in the registry package.
- **Clock helpers.** `_now()` is defined five times (pending:28, review:125, work:55, onboarding:211, replays:35) and inline in maintain.py:263, with one stamp format repeated. `_later_than` appears three times (review:129, replays:39, onboarding:273). Put both in one `app/shared/clock.py`.
- `Scope(ctx.client_id, ctx.scope)` is written out in 30 call sites. See B12.

### B12. Things the code does not say, that a newcomer must be told
**mechanical / docs · certain unless marked**

- **`domain` is the partition scope.** Every node's `domain` is filled from `ctx.scope`, which is `"all"` (context.py:13, and every `Scope(ctx.client_id, ctx.scope)`). The port docstring (ports/graph.py:3) says "client and domain" as if domain were a business domain. Add `scope_of(ctx)` in one place with a one-line comment, or rename the field to `partition`.
- **The canvas view for a write is found by naming convention.** `loop.view_for` (loop.py:170-192) derives the read for a write as `<prefix>_get_<thing>`, and failing that the first read with the same display hint and prefix. The docstring calls the prefix "group", which since 2026-12-10 is a different thing. The registry's `display_hint` strings are matched by a `switch` in `ui/src/Canvas.tsx` (about lines 115-163). The two agree today (I compared them: only `guide` falls to `Generic`), but no test pins it. Either add a registry field naming the view operation (ruling) or a test that every model write resolves to a view, and fix the docstring's word.
- **A tool name triggers a background job.** `ReplayStarter` (assistant/replays.py:132-162) wraps the tool runner and watches for one tool name, `incident_run_replay`, to start a background job holding the user's token. It is the worker (architecture section 4) in disguise. Keep it, but name it in the plan's Not built list as "the replay job stands in for the worker", so the next agent does not copy the pattern.
- **`ingest/__init__.py:1` overclaims.** It says the package holds "applying a mapping, identity resolution, survivorship". It holds only `profile.py`. Applying is in `core/mapping/apply.py`, resolution is in `onboarding._apply`, and survivorship is `ports/graph.merge_fields`. One line fixes it.
- **A person's correction becomes a source.** `work.correct` (work.py:342-354) writes through `upsert_entity` with source `"human"`, key = the entity's own id, and run id = the current time. The entity therefore gains a `human:<id>` source key and its `last_seen_run` becomes a timestamp. **likely**: I read this, I did not run it. Neither the port docstring nor the explore output explains this.
- **The UI's output types are hand-written.** They live in `ui/src/views/*Data`, while architecture 5.1 says the input and output models are "one source for … TypeScript types". Either generate them from `model_json_schema()` at build time, or say in 5.1 that they are hand-written for now.
- **Possible masked errors.** `FalkorGraphStore._query` (82-89) returns `[]` for any exception whose text contains "empty" or "not exist". A genuine query error with either phrase in its message would read as "no rows". Narrow the check to the "graph does not exist" error type, or check that the graph exists once at start. **likely**.

### B13. The design doc describes ports and a data model that are not what is built
**ruling / docs · certain**

- **Section 7's port table does not match the port.** It lists GraphStore as `get_entities, find_entities, count, upsert_entities, delete_entities, …, apply_batch`. The built port (ports/graph.py:167-276) is `find_by_source_key, upsert_entity, link, merge, split, retire, set_status, neighbours, links, link_counts, search, …`.
- **Ports in the design that do not exist:** OperationalStore, VectorStore, Embedder, SecretStore and SourceConnector.
- **Survivorship is built differently.** Section 8 says synced facts are per-source assertions in the operational store, with the graph derived from them. What is built is `field_sources` on the node and `merge_fields` applied in the adapter. A newcomer who designs to the architecture doc, as CLAUDE.md tells them to, will build to a model that does not exist.

**Ruling:** either section 7/8 describe the built shape, with assertions marked as planned, or the plan schedules the move. This overlaps Lens D. I raise it here because it decides where B1's and B2's new methods go.

---

## One operation, panel to graph and back: a person changes a field

1. **Panel to API.**
   - `ui/src/views/Entity.tsx` calls `act("maintain_update_entity", …)`.
   - `Canvas.tsx` `act` passes it to `api.ts:83` `runOperation`, which POSTs to `/lore-ui/ops/operations/maintain_update_entity`.
   - The request is forwarded by Vite in development, or by `assistant/web.py:32-38` (httpx) in the box.
   - It reaches `api/app.py:39`, where `wiring.context_for` (wiring.py:108) builds the context from the token alone.
2. **Dispatcher.** `dispatcher.run` authorizes, validates and sees the confirm tier. It calls `PendingActions.create` (pending.py:104), which calls `maintain.preview_update` and `describe`, and writes `pending/<id>.json`. It returns `{pending_action, title, preview}`.
3. **Approval.** The `Pending` view calls `act("review_approve_action")`, which takes the same hops as step 1 back to `dispatcher.run` (direct, panel-only). That runs `pending.approve_action` (235), then `check` (hashes compared again), then `pending.dispatcher.commit`.
4. **Commit to graph.** The commit runs `maintain.update_entity` (176), then `work.correct` (342), then `GraphStore.upsert_entity(source="human")`. In FalkorDB that is `get_entity`, `merge_fields` and `SET`.
5. **Back to the panel.** `Updated` is wrapped in `Decided.result` and returned as JSON. The canvas bumps `fetched` and runs the view's read again.

Where it is hard to follow:
- one write passes through seven Python files in four modules;
- the hop from Maintain into My work's `work.correct` (B5);
- the dispatcher-to-pending back-reference (B4);
- the title being made in pending.py rather than by the operation (B4);
- the correction turning the person into a source with a key (B12).

None of this is wrong. It is just discoverable only by reading all seven files.

---

## Verdict

The spine is real and good:
- one registry whose naming rules fail at construction;
- one dispatcher that every entry point uses, with denied and invalid calls audited;
- ports with shared conformance suites for graph, object store and model;
- a FalkorDB adapter that refuses any label not in the schema and passes every value as a parameter;
- 57 operations that all look alike, with docstrings that say why.

The disease is deferral without an interface. Several things were rightly left for later: the operational store ("files in the workspace until it exists"), the graph's bulk and listing methods ("a named port method replaces this when graphs grow"), the worker, and the layer checks ("enforced by tests"). Each deferral was written down in prose, but none got a seam. So each new slice grew its own key layout, its own `SCAN`, its own helper copies and a reach into a neighbour's privates. The rules that would have stopped this exist only as sentences, and nothing runs them. The fix is not more layers. It is the two seams the design already names (an OperationalStore port, the GraphStore's listing, counting and bulk methods) and one test file that turns CLAUDE.md's import and schema rules into failures.

## The five changes with the biggest payoff

1. **OperationalStore port (B1, ruling first).** Repositories for what exists today, with a first adapter that is the current workspace JSON layout moved verbatim, a fake, a conformance suite, and `client_id`/`domain` on every record. About 300 lines moved out of nine services into one port (~80 lines), one adapter (~200) and one suite (~120). It removes the cross-module key knowledge, B5's private imports and most of B4's.
2. **Named GraphStore methods instead of `SCAN` and per-row loops (B2, ruling first).** `list_entities` (cursor-paged), `count_by_source`, a bulk `find_by_source_keys` and `upsert_entities`, and an index for source keys. About 150 lines across the port, two adapters and the conformance suite, then simplifications in six services.
3. **Make the suite hermetic and make the rules executable (B3 and B6).** Stop `config` loading `.env`, or pin it off in `conftest.py`. Add `tests/test_layers.py` for the import rules as the owner rules them, and a flat-schema test over every model tool. About 60 lines in three files, and the red test goes green.
4. **Put pending actions in the dispatcher package (B4, ruling: it touches the dispatcher).** No back-reference, titles from each operation's own preview, one `_target_ids`. About 80 lines moved across three files, with `describe` deleted.
5. **De-duplicate and compose (B7, B8, B9, B11).** A `Deps` dataclass in wiring, built by a function rather than at import. Shared adapter helpers in `ports/graph.py`, `EntityRecord.sources()`/`given_by()`, one `SYSTEM_FIELDS`, one `NoInput`, one clock module. Split `onboarding.py` into mapping and ingest. Roughly −150 net lines across about 15 files, all safe local edits under the existing tests.

## What I could not judge without the live stack

- **The FalkorDB adapter's behaviour.** All 21 graph conformance cases for it are skipped without `LORE_LIVE_TESTS=1`, so everything above about it is from reading.
- **Real costs on a populated FalkorDB:** the label-less `source_keys` scan, the per-row ingest round trips, and the `SCAN` reads at 100k entities.
- The S3 adapter's `head`/version behaviour (3 skipped cases).
- The Entra sign-in path end to end.
- Whether the panel's forwarding behaves the same through Vite and through `assistant/web.py`.

## Seen outside my lens, one line each

- **Security:** the MCP server sets `calling_agent="assistant"` for every MCP caller (mcp_server/identity.py:13), so an outside agent is recorded as the assistant. Separately, `dispatcher.commit` re-validates the action but does not re-authorize the committer's role at commit time.
- **Assistant:** three model tools have nested or union input schemas (B6). The core parses the replay's markdown sections by fixed headings (replays.py:33), which is a parser contract with the owner's prompt.
- **Docs:** CLAUDE.md names `app/channels` and `app/worker`, which do not exist. The `config.assistant_provider` docstring (config.py:33) still says "default until the Claude adapter exists".
