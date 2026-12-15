# Mechanical sweeps, 2026-12-15

Run by hand with the tools already in the repository (ruff, pytest, tsc, grep, small AST scripts). vulture, jscpd and deptry were not installed and nothing was downloaded, so dead code and duplication were measured crudely; the scripts are described beside their output. Facts only; the reviewers judge.

## Summary
- ruff clean; 232 tests pass, 28 skip (all live-store or live-model conformance tests gated on LORE_LIVE_TESTS); 20 s.
- UI typecheck clean.
- Import rules: 0 violations in core, api/mcp_server, assistant. 2 in adapters: both graph adapters import app.core.schema (the rule as written allows only app.core.ports and app.shared). 19 vendor imports outside adapters: web frameworks and the MCP/Anthropic clients in api, mcp_server, assistant; yaml in core/mapping and core/schema.
- No query text outside app/adapters. In app/adapters/falkordb/graph.py, 24 Cypher f-strings interpolate labels, relationship types, a where clause, a pattern or a mark; values travel as parameters.
- No hard-coded secret patterns; no logging call found carrying content-like variables (grep).
- Docs: CLAUDE.md names app/channels and app/worker, which do not exist; the plan names five paths that do not exist; README names two make targets that do not exist and one path that does not.
- Settings: 47 documented in .env.example, 34 read in app/; 24 documented but unread (mostly prototype-era), 11 read but undocumented (all the LORE_ASSISTANT_*, ports, MCP url, client id, env, object store).
- Duplication (8-line windows): one real cluster, the fake graph vs the FalkorDB graph adapter; UI views share small blocks.
- Unreferenced definitions (crude): 9, of which 4 are route handlers or jobs registered by decorator and 5 are private helpers that may be dispatched by table.

## 1. make test-app
```
$ make test-app
.venv/bin/python -m ruff check app tests
All checks passed!
.venv/bin/python -m pytest -q tests
.s.s.s.s.s.s.s.s.s.s.s.s.s.s.s.s.s.s.s.s.s.s.s.s.s.s.s.s................ [ 27%]
........................................................................ [ 55%]
........................................................................ [ 83%]
............................................                             [100%]
232 passed, 28 skipped in 19.84s
wall 23.49s
```
## 2. UI typecheck
```
$ cd ui && npm run typecheck

> lore-ui@0.1.0 typecheck
> tsc --noEmit

```

## 2b. Skipped tests
```
      1 tests/conformance/test_object_store.py:59: live S3 test: set LORE_LIVE_TESTS=1 and the LORE_S3_* settings
      1 tests/conformance/test_object_store.py:46: live S3 test: set LORE_LIVE_TESTS=1 and the LORE_S3_* settings
      1 tests/conformance/test_object_store.py:32: live S3 test: set LORE_LIVE_TESTS=1 and the LORE_S3_* settings
      1 tests/conformance/test_model_provider.py:62: live model test: set LORE_LIVE_TESTS=1 and an API key
      1 tests/conformance/test_model_provider.py:55: live model test: set LORE_LIVE_TESTS=1 and an API key
      1 tests/conformance/test_model_provider.py:42: live model test: set LORE_LIVE_TESTS=1 and an API key
      1 tests/conformance/test_model_provider.py:35: live model test: set LORE_LIVE_TESTS=1 and an API key
      1 tests/conformance/test_graph_store.py:87: live FalkorDB test: set LORE_LIVE_TESTS=1
      1 tests/conformance/test_graph_store.py:74: live FalkorDB test: set LORE_LIVE_TESTS=1
      1 tests/conformance/test_graph_store.py:61: live FalkorDB test: set LORE_LIVE_TESTS=1
      1 tests/conformance/test_graph_store.py:52: live FalkorDB test: set LORE_LIVE_TESTS=1
      1 tests/conformance/test_graph_store.py:374: live FalkorDB test: set LORE_LIVE_TESTS=1
      1 tests/conformance/test_graph_store.py:352: live FalkorDB test: set LORE_LIVE_TESTS=1
      1 tests/conformance/test_graph_store.py:346: live FalkorDB test: set LORE_LIVE_TESTS=1
      1 tests/conformance/test_graph_store.py:332: live FalkorDB test: set LORE_LIVE_TESTS=1
      1 tests/conformance/test_graph_store.py:31: live FalkorDB test: set LORE_LIVE_TESTS=1
      1 tests/conformance/test_graph_store.py:310: live FalkorDB test: set LORE_LIVE_TESTS=1
      1 tests/conformance/test_graph_store.py:292: live FalkorDB test: set LORE_LIVE_TESTS=1
      1 tests/conformance/test_graph_store.py:282: live FalkorDB test: set LORE_LIVE_TESTS=1
      1 tests/conformance/test_graph_store.py:267: live FalkorDB test: set LORE_LIVE_TESTS=1
      1 tests/conformance/test_graph_store.py:260: live FalkorDB test: set LORE_LIVE_TESTS=1
      1 tests/conformance/test_graph_store.py:230: live FalkorDB test: set LORE_LIVE_TESTS=1
      1 tests/conformance/test_graph_store.py:213: live FalkorDB test: set LORE_LIVE_TESTS=1
      1 tests/conformance/test_graph_store.py:194: live FalkorDB test: set LORE_LIVE_TESTS=1
      1 tests/conformance/test_graph_store.py:172: live FalkorDB test: set LORE_LIVE_TESTS=1
      1 tests/conformance/test_graph_store.py:159: live FalkorDB test: set LORE_LIVE_TESTS=1
      1 tests/conformance/test_graph_store.py:135: live FalkorDB test: set LORE_LIVE_TESTS=1
      1 tests/conformance/test_graph_store.py:115: live FalkorDB test: set LORE_LIVE_TESTS=1
```
## 6. Import rules (AST over app/)
```

### Rule: core  (0 violations)

### Rule: adapters  (2 violations)
app/adapters/fakes/graph.py:10: import app.core.schema
app/adapters/falkordb/graph.py:12: import app.core.schema

### Rule: api/mcp_server/worker  (0 violations)

### Rule: assistant/channels  (0 violations)

### Vendor imports outside app/adapters (19)
app/api/__main__.py:1: import uvicorn
app/api/app.py:8: import fastapi
app/api/app.py:9: import fastapi.responses
app/assistant/__main__.py:1: import uvicorn
app/assistant/claude.py:20: import anthropic
app/assistant/mcp_tools.py:17: import mcp
app/assistant/mcp_tools.py:18: import mcp.client.streamable_http
app/assistant/service.py:17: import fastapi
app/assistant/service.py:18: import fastapi.responses
app/assistant/web.py:9: import httpx
app/assistant/web.py:10: import fastapi
app/assistant/web.py:11: import fastapi.responses
app/assistant/web.py:12: import fastapi.staticfiles
app/core/mapping/__init__.py:26: import yaml
app/core/schema/__init__.py:11: import yaml
app/mcp_server/__main__.py:1: import uvicorn
app/mcp_server/__main__.py:2: import mcp.server.transport_security
app/mcp_server/server.py:8: import mcp.server.lowlevel
app/mcp_server/server.py:9: import mcp.types
```

### Query-language keywords in strings outside app/adapters
```
```
## 7. Secrets and logging
### Hard-coded secret patterns in app/
```
(end)
```
### Logging/print/telemetry calls carrying content-like variables
```
(end)
```

## 8. Query construction in app/
```
app/adapters/falkordb/graph.py:97:                    self._g.query(f"CREATE INDEX FOR (n:{t}) ON (n.id)")
app/adapters/falkordb/graph.py:121:            self._query(f"CREATE (n:{label}) SET n = $p", {"p": props})
app/adapters/falkordb/graph.py:124:            self._query(f"MATCH (n:{self._label(old.type)} {{id: $id, client_id: $c, domain: $d}}) "
app/adapters/falkordb/graph.py:127:        self._query(f"MATCH (n:{label} {{id: $id, client_id: $c, domain: $d}}) SET n = $p",
app/adapters/falkordb/graph.py:143:        rows = self._query(f"MATCH (n:{label}) WHERE n.client_id = $c AND n.domain = $d AND n.status = 'active' "
app/adapters/falkordb/graph.py:144:                           f"AND {where} WITH {by}, collect(n.id) AS ids WHERE size(ids) > 1 RETURN ids",
app/adapters/falkordb/graph.py:155:        self._query(f"MATCH (n:{label} {{id: $id, client_id: $c, domain: $d}}) SET n = $p",
app/adapters/falkordb/graph.py:166:        self._query(f"MATCH (a {{id: $f, client_id: $c, domain: $d}})-[r:{self._rel(type)}]->(b {{id: $t, client_id: $c, domain: $d}}) "
app/adapters/falkordb/graph.py:171:        self._query(f"MATCH (a {{id: $f, client_id: $c, domain: $d}}), (b {{id: $t, client_id: $c, domain: $d}}) "
app/adapters/falkordb/graph.py:172:                    f"MERGE (a)-[r:{self._rel(l.type)}]->(b) SET r = $p",
app/adapters/falkordb/graph.py:196:        self._query(f"CREATE (n:{label}) SET n = $p", {"p": {**_flat(new), "id": new_id, "client_id": scope.client_id,
app/adapters/falkordb/graph.py:217:        rows = self._query(f"MATCH (n:{label}) WHERE n.client_id = $c AND n.domain = $d AND n.status = 'active'"
app/adapters/falkordb/graph.py:227:        had = self._query(f"MATCH (a {{id: $f, client_id: $c, domain: $d}})-[r:{rel}]->(b {{id: $t, client_id: $c, domain: $d}}) "
app/adapters/falkordb/graph.py:231:        rows = self._query(f"MATCH (a {{id: $f, client_id: $c, domain: $d}}), (b {{id: $t, client_id: $c, domain: $d}}) "
app/adapters/falkordb/graph.py:232:                           f"MERGE (a)-[r:{rel}]->(b) SET r = $p RETURN count(r)",
app/adapters/falkordb/graph.py:256:        rows = self._query(f"MATCH (a {{id: $f, client_id: $c, domain: $d}})-[r:{rel}]->(b {{id: $t, client_id: $c, domain: $d}}) "
app/adapters/falkordb/graph.py:265:        rows = self._query(f"MATCH (n {{id: $id, client_id: $c, domain: $d}}) {mark} RETURN count(n)", where)
app/adapters/falkordb/graph.py:289:            rows = self._query(f"MATCH (n {{id: $id, client_id: $c, domain: $d}}) MATCH {pattern} "
app/adapters/falkordb/graph.py:303:            rows = self._query(f"MATCH (n) WHERE n.client_id = $c AND n.domain = $d AND n.id IN $ids "
app/adapters/falkordb/graph.py:304:                               f"MATCH {pattern} WHERE m.client_id = $c AND m.domain = $d AND m.status = 'active' AND r.status IS NULL {typed}"
app/adapters/falkordb/graph.py:330:        total = self._query(f"MATCH (n{label}) WHERE {where} RETURN count(n)", params)
app/adapters/falkordb/graph.py:331:        rows = self._query(f"MATCH (n{label}) WHERE {where} RETURN labels(n)[0], properties(n) "
(end)
```
### f-strings anywhere in app/adapters (any)
```
app/adapters/fakes/objectstore.py:1
app/adapters/identity/entra.py:3
app/adapters/fakes/graph.py:7
app/adapters/identity/stub.py:1
app/adapters/falkordb/graph.py:43
```
## 9. Docs path and make-target check
```
### docs/architecture.md: 3 paths named, 0 missing; make targets named [], unknown []
### docs/refactor-plan.md: 32 paths named, 5 missing; make targets named ['box-up', 'test-app'], unknown []
  missing: sources/confluence/index.json
  missing: sources/confluence/pages/
  missing: ui/api
  missing: ui/ops
  missing: ui/src-tauri
### CLAUDE.md: 15 paths named, 2 missing; make targets named ['api-serve', 'assistant-serve', 'lint-app', 'mcp-serve', 'test-app', 'ui-dev'], unknown []
  missing: app/channels
  missing: app/worker
### README.md: 10 paths named, 1 missing; make targets named ['lint', 'lore-edge-up', 'lore-edge-user', 'serve', 'setup', 'test', 'upload-lake'], unknown ['lore-edge-up', 'lore-edge-user']
  missing: data/state/telemetry/
```
### LORE_* settings: .env.example vs code
```
documented in .env.example: 47; read in app/: 34; named in ui/: 0
documented but not read in app/ or ui/: ['LORE_ADAPTER_MODEL', 'LORE_BEDROCK_MODELS', 'LORE_BEDROCK_REGION', 'LORE_EFFORT', 'LORE_ENVIRONMENT', 'LORE_ESTATE_GRAPH_NAME', 'LORE_ESTATE_MODEL', 'LORE_GRAPH_FAKE', 'LORE_LEARN_MODEL', 'LORE_MAX_MODEL_CALLS', 'LORE_MODEL', 'LORE_MODEL_RETRIES', 'LORE_MODEL_ROUTE', 'LORE_MODEL_TIMEOUT_S', 'LORE_ONBOARD_ADAPTER_MODEL', 'LORE_ONBOARD_QUESTIONS_MODEL', 'LORE_ONBOARD_RESEARCH_MODEL', 'LORE_OTEL', 'LORE_OTEL_ENDPOINT', 'LORE_OTEL_METRIC_INTERVAL_MS', 'LORE_S3_PREFIX', 'LORE_STORE', 'LORE_THINGS_MODEL', 'LORE_TRACES_URL']
read in app/ but not documented: ['LORE_API_PORT', 'LORE_ASSISTANT_EFFORT', 'LORE_ASSISTANT_MAX_ITERATIONS', 'LORE_ASSISTANT_MAX_TOKENS', 'LORE_ASSISTANT_MODEL', 'LORE_ASSISTANT_PROVIDER', 'LORE_CLIENT_ID', 'LORE_ENV', 'LORE_MCP_PORT', 'LORE_MCP_URL', 'LORE_OBJECT_STORE']
   LORE_API_PORT ['app/shared/config.py']
   LORE_ASSISTANT_EFFORT ['app/shared/config.py']
   LORE_ASSISTANT_MAX_ITERATIONS ['app/shared/config.py']
   LORE_ASSISTANT_MAX_TOKENS ['app/shared/config.py']
   LORE_ASSISTANT_MODEL ['app/shared/config.py']
   LORE_ASSISTANT_PROVIDER ['app/assistant/service.py', 'app/shared/config.py']
   LORE_CLIENT_ID ['app/shared/config.py']
   LORE_ENV ['app/adapters/identity/stub.py', 'app/shared/config.py']
   LORE_MCP_PORT ['app/shared/config.py']
   LORE_MCP_URL ['app/shared/config.py']
   LORE_OBJECT_STORE ['app/shared/config.py']
```

## 4. Duplication (crude, no jscpd available)
```
8-line identical windows (non-blank, no imports/comments), grouped by file set; count = overlapping windows, so a 15-line clone counts 8:
    6  app/adapters/fakes/graph.py | app/adapters/falkordb/graph.py
    1  ui/src/views/Candidates.tsx | ui/src/views/Duplicates.tsx | ui/src/views/Graph.tsx | ui/src/views/Matches.tsx | ui/src/views/Rejects.tsx | ui/src/views/Tickets.tsx | ui/src/views/Workspace.tsx
    1  ui/src/views/MappingDraft.tsx | ui/src/views/Run.tsx
    1  ui/src/views/Batch.tsx | ui/src/views/MappingDraft.tsx | ui/src/views/Preview.tsx | ui/src/views/Run.tsx
```

## 3. Dead code (crude, no vulture available)
```
763 top-level/nested defs in app/; 9 whose name appears nowhere else in app/, tests/ or ui/src (crude: string match, so registry- or getattr-dispatched names may be false positives):
  app/assistant/service.py:88 start_replays
  app/assistant/service.py:100 replay_job
  app/assistant/service.py:115 sign_in
  app/api/app.py:39 run_operation
  app/core/mapping/__init__.py:60 _one_condition
  app/core/mapping/__init__.py:90 _one_source_one_transform
  app/core/mapping/__init__.py:115 _one_target
  app/core/mapping/__init__.py:139 _one_type
  app/core/services/explore.py:40 _text_or_type
```
## 10. Size
### Lines per package under app/
```
app/__pycache__/              0
app/adapters/               880
app/api/                     52
app/assistant/              933
app/core/                  6623
app/mcp_server/              68
app/shared/                 225
app/source_templates/         0
ui/src                     2408
tests                      3986
```
### Files over 300 lines
```
  1049 app/core/services/onboarding.py
   558 tests/test_onboarding.py
   473 app/core/services/review.py
   466 app/core/services/work.py
   453 app/core/services/replays.py
   402 app/core/services/incidents.py
   384 tests/conformance/test_graph_store.py
   362 app/core/services/admin.py
   359 app/core/mapping/__init__.py
   355 app/adapters/falkordb/graph.py
   342 app/core/services/maintain.py
   329 app/core/services/graphview.py
   325 app/core/services/pending.py
   303 app/core/mapping/apply.py
```
### Def count in the five largest Python files
```
app/core/services/onboarding.py          1049 lines  50 defs
app/core/services/review.py               473 lines  28 defs
app/core/services/work.py                 466 lines  24 defs
app/core/services/replays.py              453 lines  24 defs
app/core/services/incidents.py            402 lines  25 defs
```
### Tools in the registry
```
57
```
