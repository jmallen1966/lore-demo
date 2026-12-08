# Reviewer 3: structure and maintainability (can a newcomer follow it?)

Independent review, 2026-12-08. Nothing edited, no server run, nothing installed.

## Tool counts
- `ruff`, `pyflakes`, `pylint`, `vulture`: not installed in `.venv`.
- `cd web && npx tsc --noEmit`: 0 errors.
- Stdlib AST pass: 3 unused imports (`routes_catalogue.py:6 json`, `routes_catalogue.py:13 lake`, `learn.py:21 re`); 2 dead top-level defs (`collection/estate.py:745 write_local`, `engine/incident_graph.py:82 build_graph`); 2 unreferenced constants (`config.py:8 SEED_DIR`, `learn.py:33 THINGS_PROMPT`).
- Tests: 26 files, ~134 tests; 10 files cover legacy modules.

## Findings, ranked

### F1. collection ↔ engine is circular; "layers" are a folder convention, not a dependency rule — structural
- `collection/ingest.py:19` `from ..engine import gateway`; `:245`, `:400` inline engine imports; `:113, 121, 129` inline `storage.db` imports. Reverse: `catalogue`, `incident_types`, `incident_graph`, `runbook_merge`, `source_extract`, `learn`, `virtual_runbook` all import `collection.ingest`.
- `ingest.py:346-437` (statement + index + `restate`, a model call with `LORE_STATEMENT_MODEL`) is engine work living in collection; `ingest.py:7` docstring still says "Incident types (not built yet)".
- Alternative: move `ingest.py:346-437` into engine; move the pure readers (`incident_dir`, `load_inputs`, `numbers()`) into `storage/`. Then collection → storage/config; engine → collection+storage; communication → engine. ~120 lines moved.

### F2. learn.py ↔ references.py are one module split in half, sharing privates — structural
- `references.py:23-24` imports 15 names from `learn`, 5 underscore-private; `learn.py:223-225` imports `references` inside a function (cycle).
- Both define `_on`, `_clean`, `chat`, `view` with different meanings.
- `learn.py:16` "Nothing goes on the graph here" — but `references.py:377` `decide_place` writes alias decisions to the estate.
- `learn.py:33` `THINGS_PROMPT` unused. `learn.py:90-91` constructs `estate_graph.FalkorEstate().read()` directly, bypassing `estate_graph.get()`, so `LORE_GRAPH_FAKE` is honoured in `estate_build.py:712` but not in Learn.
- Alternative: shared helpers in one place with public names; `things` and `steps` as the two halves; `view` renamed on each side; `learn.py:90` → `estate_graph.get().read()`.

### F3. The model-call "trio" is copied ~20 times; model defaults live in code — structural + config
21 `def *model()` copies; 16 copies of `PROMPTS = Path(__file__).resolve().parents[1] / "prompts" / ...`; 23 `gateway.job(..., lambda: gateway.json_call(...))` sites, 19 passing `effort=` literally so `LORE_EFFORT` is dead; 6 copies of the refusal/max_tokens block; 4 different hash helpers (`ingest._hash` sha256[:12], `source_extract._hash` [:12], `summarize._hash`, `gateway.stable_hash` full, `estate.py:47 _hex` md5, `estate_build.py:410, 461` inline [:16]). Code reads ~47 `LORE_*` names; README documents a handful.

Alternative: `gateway.ask(step, prompt_text, schema, *, max_tokens=None)` reading `config.model(step)`, `config.effort()`, `config.max_tokens(step)` from one table in config.py, loading the prompt from one root, doing job/json_call/refusal once. Deletes ~300 lines across 15 modules.

### F4. gateway.py's docstring lies about caching; key_parts carry the prompt for nothing — mechanical
`gateway.py:5-8` vs `:163-170`. `usage.cache_hits` column never written. Retry policy in two places. `model_route.py` imports `NoApiKey` from `gateway` inside a function (cycle).

### F5. The legacy chain is imported, routed and tested but the web never calls it — structural (deletion)
- `app.py:52-62` imports `routes_interview` (/api/experts, /api/interview/*), `routes_catalogue` (12 routes), `routes_runbook` (`/group`, `/flow`), `routes_summarize`. The web fetches only bare `/api/runbook` (Deliverables.tsx:95-98, orphan ArtefactViewer.tsx:96) and `/api/summarize/incident/{n}` (Ingest.tsx:37, Lake.tsx:175). Of routes_merge, only `/api/merge` and `/api/merge/incident/{n}/into` are used (Capture.tsx:12, 18).
- Engine modules behind them: `interview.py`, `experts.py`, `lifecycle.py`, `catalogue.py`, `incident_types.py` (`_own` uses `signature`, which `ingest.py:354` always sets to `""`), `runbook.py` (mid-file imports, own job registry), `virtual_runbook.py` → `gates.py`, `procedure.py`, `audit.py`, `framework.py` (LangGraph, used only here and by summarize), `summarize.py`. `incident_graph.build_graph` has zero callers.
- Menu label "Ask the experts" (`main.tsx:43`) opens `RunbookGraphScreen`, not the interview — a fossil.
- Alternative: delete the 11 modules, 4 route files and 6 test files; keep a 10-line `/api/summarize/incident/{n}` → replay.md. ≈ −4,500 lines, −15 modules.

### F6. Four ways to read/write a record — structural
(a) `storage/lake.py` `put/get/keys/delete/list_dir` — the real API. (b) `RecordStore` ABC `base.py`/`local.py`/`s3.py` — only `get_store().name`, `lake._s3()` and cli `upload_records` touch it; `RECORD_FILES` names files the lake no longer has; `S3Store` has an in-memory read cache (`s3.py:38, 63-74`) that `lake.py` bypasses. (c) `db.py` SQLite plus an ad-hoc `graph_index` table created in `ingest.py:109-132` on every call. (d) Three Falkor modules each with their own singleton and Memory twin, each repeating the `FalkorDB(host=..., port=...)` line; `estate_graph.py:13` imports `_flat` from `runbook_graph`. `storage/__init__` docstring stale; `lake.py:132` inline import.

Alternative: delete base/local/s3 (fold the client into lake.py); one `storage/falkor.py` with `connect()` and `_flat`; `graph_index` DDL into `db.py`. −250 lines, −3 modules.

### F7. Routes repeat cap-check, job dict, thread and error wrapper per module — mechanical
Cap check ×8 (`routes_ingest:41`, `routes_estate:94, 145`, `routes_runbook:69`, `routes_catalogue:101, 119`, `routes_merge:19-21`, `routes_interview:20-22`, `routes_onboarding:35`); background job dicts + daemon threads in six route files; ValueError→HTTP wrappers `_do/_checked/_guard` in five; cross-route private imports (`routes_learn:13, 130` from `routes_estate`; `routes_runbook:13` from `routes_catalogue`); `routes_onboarding.py:16-19` runs `onboarding.added()` at import.

Alternative: `communication/jobs.py` (~40 lines): `start(key, fn)`, `status(key)`, `require_capacity()` dependency, one `@app.exception_handler(ValueError)`. −150 lines across 7 files.

### F8. Config hidden in code, beyond models — config
`routes_traces.py:27` default URL; `app.py:22-28` reads `HOST`/`DEMO_PASSCODE` directly; `ThreadPoolExecutor(max_workers=4)` ×4; `adapters.py:54-55 MOVED, SHOWN`; `estate_build.py:39-41 FAMILIES/ORDER/LINKS_SHOWN`, `:485-493 TRUST` default table; `source_extract.py:29 MAX_TOKENS`, `:537 SHAPE = "3"`; `adapter_builder FIXES = 2`; `config.py:8 SEED_DIR` unused. FAMILIES/ORDER/TRUST are domain constants and may stay, in one place.

### F9. Rule-1 tensions: code deciding inside a synthesis step — structural
`estate_build.py:323-325` places records the model left unplaced into singleton groups ("the AI didn't place it"); `:313-314` overrides joins; `:145-152` `decide()` is one six-clause boolean. `source_extract.py:331-335` glues `_replay_core` and ABSENCE in code. Alternative: leave unplaced records in `unplaced: [...]` and show them in the Estate "Needs you" card; split `decide()` into named predicates.

### F10. Big modules that are two or three things — structural
- `adapters.py` (808): lake bookkeeping `:91-172`, interpreter `:175-723` (coherent, 440 lines), `shape` for the model `:726-808`; module-level registries `SOURCES/FEEDS/LABELS :36-43` mutated at runtime by `add_source`; docstrings in six modules cite "the process note" which lives under untracked `data/graph/.../process.md`.
- `estate.py` (751): faux-feed renderer plus the id oracle the incident clients use (`:404-462`); `FOLDERS :32-33` duplicates `adapters.SOURCES`; `write_local :745` dead.
- `estate_build.py` (749): `build() :675-729` writes 8 files; settle/measure/signal_kinds hash differently despite `_json_job` existing.
- `runbook_merge.py` (516): `merge() :374-489` 115 lines in one function; `_stamp :53-54` uses microseconds, breaking the "named by UTC time" convention everywhere else (seconds).

### F11. Four source clients are one client written four times — mechanical
`servicenow.py`, `itsi.py`, `pagerduty.py`, `slack.py` each: `PREFIX`, `FAUX` path, `get_x(id) = json.loads(lake.get(...))`, identical `seed()` loop (where `where` is unbound if the folder is empty), `_person` regex duplicated, `servicenow.record` re-reads the facts file three times, `slack.channel()` imports servicenow inline, `pagerduty.with_users` regexes ids out of `str(rec)`. Alternative: `collection/source.py` with `read`, `seed`, `person`; each client keeps only its link-following. −120 lines.

### F12. Web: one orphan screen, dead CSS, duplicated polling — mechanical
- `screens/ArtefactViewer.tsx` (158 lines): nothing imports it. Delete.
- `styles.css`: 685 lines, 404 class selectors, 67 with no literal match in any .tsx. Certain dead: the `.vr*` block (virtual runbook) and `.xp*` (interview), ~71 lines. The rest needs a runtime class audit before deletion.
- The same polling `useEffect` appears in Learn.tsx:86-91, 277-282, Estate.tsx:59-63, EstateGraph.tsx:219-224, Onboarding.tsx:71-76, Ingest.tsx:44-49, Traces.tsx:100-104 with intervals by taste. `components.tsx:26-41` already has `useData`; add a `poll` option (5 lines), delete 7 effects.
- `main.tsx:55` is a ~1,000-character routing ternary; a `SCREENS` map is 12 lines. `MONTHS`/`DAY` duplicated (Estate.tsx:34, EstateGraph.tsx:81); `when()` exists three times with different formats; Estate.tsx ↔ EstateGraph.tsx import each other; Onboarding.tsx imports `Report/ReportView/when` from Estate. Move the shared pieces to `components.tsx`.
- Learn.tsx (410) is 11 components; `GroupsStep :142-193` and `PlaceStep :195-251` are near-duplicates. EstateGraph.tsx (418): `Card :295-418` and the LOOK/EDGE/REL/HIDDEN tables want their own file. lakeViews.tsx (411) is coherent, leave it. Estate.tsx: the 40-line IIFE at `:103-145` wants to be `NeedsCards`.

### F13. Stale or lying docstrings and names — mechanical
`gateway.py:5-8`; `ingest.py:7`; `learn.py:16`; `storage/__init__` "one folder per incident"; `incident_graph.py:4-6`; `source_extract.load(number, kind)`; `ingest.py:231 failed` never appended, `:263 placed` never filled; six docstrings cite a note not in the repo; `main.tsx:43` "Ask the experts" ≠ what it opens; `Ingest.tsx:7` cites "DESIGN.md, 'Ingest'" and its heading is "Replay" while the menu says "Replay".

## Verdict
What is good: `lake.py` is small and honest; `gateway.json_call` with structured outputs is the right single seam; the newest modules (`estate_build`, `adapter_builder`, `references`, `onboarding`) follow a consistent "model proposes, person decides, code stores" shape; the web has a usable `useData` hook and the screens read well in isolation; the test count is real. The disease is not messy code: it is **two generations of the product living in one tree with no deletion**. The virtual-runbook/catalogue/interview generation (≈4,500 lines, 15 modules, 4 route files, 6 test files, 70 CSS lines, one orphan screen) is still imported at startup, still tested, still in the menu's words, and the current generation was built by copying its model-call boilerplate 20 times rather than lifting it into gateway. The circular imports, the undocumented env names, the per-module job dicts and the four hash helpers are symptoms of copying instead of extracting. Fix the gateway seam and delete the old generation and a newcomer can follow the remaining ~10,000 lines by reading `config.py`, `gateway.py` and one pipeline module.

## Five changes with the biggest payoff
1. Delete the superseded generation (F5, F12): ≈ −4,500 lines, −15 modules, −6 test files, −1 screen.
2. One `gateway.ask(step, text, schema)` and a `MODELS` table in config.py (F3, F4): ≈ −300 lines, +40 gateway/config, +30 README rows.
3. Straighten the layers (F1, F2): ≈ 200 lines moved, zero inline imports left.
4. One storage path per store (F6): ≈ −250 lines, −3 modules.
5. `communication/jobs.py` + `useData({poll})` + `SCREENS` map + shared web helpers (F7, F12): ≈ −150 Python, −60 TSX, +50 shared.

## Not judgeable without running
Whether the `S3Store` read cache ever returns stale data next to `lake.get`; races on the per-module job dicts under concurrent requests; whether `LORE_GRAPH_FAKE` being ignored in `learn.py:90` matters in tests; the exact dead-CSS list beyond `.vr*`/`.xp*`; whether parallel estate jobs overshoot `LORE_MAX_MODEL_CALLS`; whether `seed()`'s unbound `where` is ever hit.
