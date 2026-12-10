# Refactor plan

The working checklist for moving the prototype to the design in docs/architecture.md. Keep it current: tick items as they finish, update the inventory table when a function changes status, and put anything unexpected in Notes.

Items marked (owner) need a decision or review from the product owner. Everything else can be done by the developer or the coding agent.

## Targets

Proposed values. The owner sets the final numbers in phase 0.

| Target | Value |
|---|---|
| Evaluation pass bar, per group, on the reference model | 90% |
| Trials per evaluation task | 5 |
| Adversarial tasks | 100% pass |
| Sample load size for the ingestion acceptance test | 10,000 records |

## Phase 0: Groundwork

Nothing is moved in this phase. It makes the later phases safe.

- [ ] Fill in the commands in CLAUDE.md and confirm each one runs.
- [ ] Inventory the prototype. For every tab, list what a user looks at and what they do there. Enter each as a function in the inventory table, with the file where its queries live.
- [ ] Record how data gets into the prototype today, and whether any ingestion code exists.
- [ ] Compare section 2 of the architecture doc with the actual code. List the differences in Notes and propose updates to the doc.
- [ ] Write the standard schema file in app/core/schema/ from the existing FalkorDB schema: a description for every type and property, match identifiers, required fields, allowed values, relationship rules.
- [ ] (owner) Review the schema descriptions. The assistant's behavior depends on them.
- [ ] Create a synthetic seed dataset and a fixture graph for tests and evaluation.
- [ ] Set up CI: test runner, typecheck, and the import-boundary lint from the import rules in CLAUDE.md.
- [ ] Add the query-language lint: Cypher and SQL allowed only under app/adapters/, with a legacy allowlist for existing locations that may only shrink.
- [ ] Add a Stop hook so a coding session cannot end with failing tests or typecheck.
- [ ] Create .env.example listing every required variable, with no real values.
- [ ] (owner) Decide how existing prototype data gains core IDs, client ID, domain, and status: re-ingest from sources, or migrate in place.
- [ ] (owner) Get the FalkorDB licence reviewed. If it fails, a second graph adapter moves to phase 1.
- [ ] (owner) Confirm or replace the first version in section 20 of the architecture doc.
- [ ] (owner) Set the targets above.

## Phase 1: Skeleton and first slice

One read-only function working end to end. This phase builds most of the spine, so expect it to take longer than any later slice.

- [ ] app/shared: request context, configuration, error types, telemetry helper.
- [ ] IdentityProvider port, the development stub adapter (refuses to load outside development mode), and a fake.
- [ ] AuditSink port with a fake and a minimal append-only adapter. The hash chain comes in phase 3.
- [ ] Registry format, and the dispatcher: verify context, authorize (deny by default), validate, enforce tier, execute, audit.
- [ ] A role-matrix test: every role against every registered operation, proving nothing runs without a grant.
- [ ] GraphStore port (read operations), the FalkorDB adapter, the in-memory fake, and the conformance suite including scope isolation. Done 2026-12-09 for the write side (find by source key, upsert, link, retire, get, count) with the FalkorDB adapter, the fake and the conformance suite; the Explore reads are still to add.
- [ ] One API route generated from the registry.
- [ ] MCP server: one endpoint, token verification, a static tool list filtered by role.
- [ ] ModelProvider port, the Claude adapter, and a scripted fake model for tests.
- [ ] Assistant: a minimal loop with an iteration cap, forwarding the user's token to the MCP server.
- [ ] Evaluation harness in evals/: seeded dataset loader, task format, graders written as code, repeated trials, pass-rate report.
- [ ] First function end to end (proposed: explore_get_entity), following "Moving one function" in the architecture doc.
- [ ] The web panel renders the structured reply using an existing tab component.

### Acceptance for phase 1

- [ ] A signed-in test user asks for an entity in the web panel and sees it rendered.
- [ ] The same request with no token, or with a role lacking Explore, is refused and audited.
- [ ] The function's characterization tests pass against both the FalkorDB adapter and the fake.
- [ ] Its evaluation tasks meet the pass bar.
- [ ] No query language exists outside app/adapters/, apart from the allowlist.

## Phase 2: Explore

- [x] explore_search_entities (2026-12-09): by name, source name or source id, narrowed by type and source; GraphStore gained search(); entities view on the canvas.
- [ ] explore_search (vector search returning entity IDs, expanded through the graph).
- [x] Cross-source matching as Review tools (2026-12-09), replacing the code rule the run had for a few hours: the load never joins two sources' records. review_list_candidates finds pairs by the schema's match rules (code finds, never decides); review_propose_match records the assistant's judgement with a reason and who judged; review_approve_match and review_reject_match are a person's, in the panel, by proposal or by hand; review_delete_match splits a source's record out again. Rejections mark both entities not_this. GraphStore gained duplicates(), merge(), split(), mark_not_this() and sources on relationships; fields merge by who gave them (field_sources); the card shows missing schema fields as tbd and the proposals waiting on it.
- [x] Trust order per entity type (2026-12-09): admin_update_trust sets, per type, the sources most trusted first, admin_get_trust and the schema read show it. At every load and every approved match a field, the name included, comes from the most trusted source that gave it; a less trusted source fills gaps only; a type without a row keeps the first giver. Lives in workspace/trust.json. The port's merge_fields and merge_props take the order; upsert_entity and merge pass it through. The search results are collapsed cards with the proposals and unjudged pairs under them, and a proposal leaves the canvas on what the assistant was looking at.
- [ ] Lore's own identity (architecture.md, section 14, written 2026-12-09): a service principal with the Lore role (Explore, Review), context always naming the agent, for reading the channel, noticing, proposing and asking unprompted. Not in the code yet: no Lore role in the role map, no worker, no channel adapter. The product surface is a desktop assistant and/or a Teams/Slack persona; the web panel is the prototype.
- [x] explore_get_entity (2026-12-09): every field, the paired sources and every relationship in both directions with the far end; GraphStore gained neighbours(); entity view on the canvas.
- [ ] explore_get_neighbors
- [ ] explore_find_path
- [ ] explore_list_entities and explore_count, with the typed filter.
- [ ] explore_get_schema
- [ ] VectorStore and Embedder ports, FalkorDB vector adapter, fakes, conformance suites.
- [ ] Multi-step evaluation tasks across Explore tools.
- [ ] Adversarial evaluation tasks using planted instructions in fixture text.

explore_get_history waits for phase 3, since it reads assertions.

## Phase 3: Staging and review

- [ ] OperationalStore port and the SQL adapter, tested on two engines.
- [ ] Assertions, cross-references, and survivorship rules.
- [ ] Identity resolution with match rules and merge proposals.
- [ ] ObjectStore port, S3-compatible adapter, two configured instances (read-only source, read-write workspace).
- [ ] SourceConnector port and a file-based connector.
- [ ] Ingestion engine driven by a hand-written ServiceNow mapping file: two entity tables plus the relationship table.
- [ ] Proposals, auto-apply rules, review by exception.
- [ ] Pending actions and the confirmation card in the web panel.
- [ ] Journaled batch apply to the graph, and the change sequence feeding the vector index.
- [ ] Retirement proposals and the circuit breaker.
- [ ] Reversing a sync run.
- [ ] Hash-chained audit sink.
- [ ] Review group tools and explore_get_history.
- [ ] Fixture source files per the test-data list in section 13 of the architecture doc.

## Phase 4: Maintain

- [ ] Create, update, and delete for entities and relationships, through the confirm and review tiers.
- [ ] Human edits recorded as assertions.
- [ ] Data quality group tools.

## Phase 5: Assistant-driven onboarding

- [ ] Source profiler and field classification.
- [ ] Mapping drafts and the Mapping and Ingest tools.
- [x] Reset tools in Administration (2026-12-09): admin_get_workspace shows what the workspace and graph hold for a source, a dataset or everything; admin_delete_mappings, admin_delete_loads and admin_delete_graph remove that scope. GraphStore gained clear(scope).
- [ ] Mapping editor, test report, and version comparison views in the web panel.
- [x] ServiceNow source template (2026-12-09): app/source_templates/servicenow/cmdb.yaml, the standard CMDB mapped from the product's documentation; mapping_get_source_template returns it checked against the dataset's newest profile.
- [x] ITSI source template (2026-12-09): app/source_templates/itsi/services.yaml, written from the ITSI REST API schema (Service, Service KPI, KPI Threshold Settings, Entity Rules): a service is a Service/technical with enabled as its lifecycle state; each kpi_primary KPI a Signal/kpi with its own key as monitor id; HAS from the service; DEPENDS_ON from services_depends_on. The health-score KPI, entity rules, sec_grp and tags are left out, each with its reason in the file. Checked against tests/fixtures/itsi_services_sample.json (synthetic). Templates are product content: one per source system we support, researched and kept by us, never written at a client; onboarding starts from the template and adds the instance's own classes, values and columns.
- [ ] Secure connection settings form backed by the SecretStore port.

## Later

- Slack plug-in (direct messages only, with account linking).
- A second real graph and vector adapter.
- Kubernetes packaging.
- MCP-only and no-AI deployment profiles.
- Drift detection for mappings.
- One simulated source API.

## Function inventory

Filled in during phase 0. Status moves left to right: not started, captured, quarantined, ported, registered, exposed, done.

| Function | Prototype location | Group | Read or write | Tool name | Status |
|---|---|---|---|---|---|
| | | | | | |

## Legacy allowlist

Every file outside app/adapters/ that still contains query language. Entries are only ever removed.

| File | Functions depending on it | Removed on |
|---|---|---|
| | | |

## Notes

Bugs found during moves, differences between the architecture doc and the code, and anything out of scope for the current slice.

- 2026-12-09: ingest_run_load runs at direct tier; the architecture lists it as confirm tier. Pending actions are not built, so a run is a direct write the model makes only when the user asks for it. Move it to confirm when pending actions exist. Done 2026-12-10: it is confirm tier, with the batch run and the admin deletes.
- 2026-12-09: the trust order per type is built (Phase 5); the surviving node of an approved match is still the proposal's first entity, only its fields follow the order.
- 2026-12-09: the mapping format gained pick (a column holding a list of records becomes a list field of picked columns) and join (text from several columns), so ITSI's threshold levels become Signal.thresholds and its statistic, field and interval become the new Signal.measures; Signal also gained importance and query. FalkorDB holds a list of records as JSON text named in json_fields and decodes it on read. ITSI's documentation names the dependency item's field service_id once and serviceid once; the template uses serviceid and the checker tells an instance when its pull differs. Lesson recorded: a template is done when its cards tell a person something, not when its tests pass.
- 2026-12-09: administrators were given the Review group so one dev user can match and approve; the architecture's role table says so now. Proposals live in workspace/matches/ until the operational store exists. review_list_candidates reads each candidate entity singly; a port read that returns the duplicate records themselves would remove that loop.
- 2026-12-09: the three admin_delete tools run at direct tier with the prompt telling the assistant to show the workspace and get a yes first; they belong at confirm tier once pending actions exist.
- 2026-12-09: a run applies its load straight to the graph; the architecture has it pass through staging and review by exception first. The load in the lake is the staging copy; the review step is still to build.
- 2026-12-09: the trust placement is chosen on the mapping's approval, not in the chat. The preview's trust rows offer, per type another source already gives, the two resulting orders; the approval carries first_for and the approval record keeps it. The assistant no longer asks about trust.
- 2026-12-09: rejected rows are readable: ingest_list_rejects lists a run's rejects.jsonl, by reason or all, and a reject now carries the row's values of the columns its reason names; the run view opens the rows from a reason.
- 2026-12-09: the work list (app/core/services/work.py): one list of what waits on a person, computed from proposals, the graph's multi-source entities against the newest loads, and the newest run's rejects; dismissals in workspace/work/dismissed.json are its only state. A person's correction, review_update_field, records the value under the source human, which trust.order puts first for every type at loads and approved matches. Conflicts are found by scanning the graph through search with an empty text; a named port method should replace that when graphs grow. review_update_field sits in Review (reviewer, administrator), not Maintain, because it settles a conflict during review; the editor's general edit, maintain_update_entity, is still to build. Stale entities, pending actions and assistant-raised doubts are the next kinds.
- 2026-12-09: BELONGS_TO gained three rules, an application, a platform instance or a machine to the technical service that delivers it, as a CMDB's technical service contains its CIs; the ServiceNow template reads every Contains as BELONGS_TO child to parent (it had read platforms and machines as DEPENDS_ON the other way round). Additive schema changes do not bump the schema version. The fixture sample's three rejects were exactly these cases, so the apply and onboarding tests now expect none and a separate test makes rejects on purpose.
- 2026-12-09: explore_count_entities answers "what is in the graph" with a row per type (kinds, sources, last load); the status view keeps the connection line and folds the tools. A search may name a type alone to list it. Counting scans the graph through search; a counting port method should replace that when graphs grow.
- 2026-12-09: confirmations: review_approve_entity records who confirmed an entity, when, and the fields and link count they saw (workspace/confirmations/<id>.json); the entity read says whether it is current or what moved since; the work list's kind confirm holds lapsed confirmations and critical services (tier 1 or 2) nobody has confirmed; deleting the graph drops confirmations. The card shows the line under the sources with the Confirm button.
- 2026-12-09: a disagreement between sources is not work: the trust order chosen at approval is the pick. The conflict kind left the work list and the card's banner went; the other source's value sits on the field row (and under Also called for the name) as text; a person who wants the other value asks the assistant, so review_update_field is model-exposed (a direct write of one named value, recorded as the signed-in person's own).
- 2026-12-10: the confirmation line shows the button only when nobody has confirmed or something moved; "by you" for the signed-in person; review_delete_confirmation lets the assistant withdraw one at the user's word. The card lists fields no source gives in one line instead of tbd rows, and drops the "(most trusted first)" note. The assistant answers a panel act in one line.
- 2026-12-10: the graph view (app/core/services/graphview.py, ui/src/views/GraphView.tsx). Containment (BELONGS_TO) is the frame: the estate is lines of business then each level below while under the limit, with counts beneath; a focus draws its chain up and one lens, contains one level down with counts, or depends, owns, signals. New port method GraphStore.links(scope, ids, types) reads many entities' relationships in one call, with a conformance test, so a view walks a level at a time. ReactFlow 12 is the UI dependency. explore_count_entities' view kind is now counts.
- 2026-12-10: the depends lens walks down the dependency layers level by level while under the limit (DOWN = 4), with counts on the level that would crowd it, and draws every dependency among the drawn nodes, so a chain reads service, platform, host. The canvas lays the picture out itself in kind bands (line of business, business, offering, technical, platform, infrastructure, then the rest), a chain inside one band as sub-rows, nodes under the mean of their parents; dagre is gone.
- 2026-12-10: the graph view turns round. Two independent reviews (operations and interaction design) found the containment-plus-lens model answered "where does this sit", not "what breaks": impact is a DEPENDS_ON walk against the arrow that the view made one hop, the click reset to a contains lens empty for three service kinds, and other dependents of shared platforms were never drawn. explore_get_graph now takes up, down, width, open and limit instead of a lens: above the focus its impact walked level by level to the business, below its dependencies, each level bounded per kind by width with the rest as a group node the walk still goes through, every dependency among drawn nodes drawn, each node with dependents, dependencies, owner and signals, and the containment chain (BELONGS_TO only) above the focus and impact side. The offering-to-technical DEPENDS_ON step stays a containment step in the estate view only. The canvas lays the picture out in bands by kind with the level inside a band, so the shape is stable whatever else is drawn; a node shows its owner, signal count and dependency counts; a click moves the focus and keeps the depths, a group opens in place, two steppers set impact and dependency depth, and double click opens the card.
- 2026-12-10: the estate stops at lines of business and business services, each business service with a count of what sits beneath; the whole tree was too much for a big organisation. Estate nodes carry their owner too, and offerings have their own look on the canvas.
- 2026-12-10: the walk follows containment as well as dependency, both ways: a whole is impacted by its parts and needs them, so a business service's blast radius runs offerings, services, platforms, hosts, and a host's runs up to the line of business without a separate chain; down defaults to 4. The estate counts go. A click from the estate takes the default depths; it passed zeros before.
- 2026-12-10: user's three changes to the graph: no dependency counts on nodes; a confirmed node carries a check (green current, amber lapsed) from one listing of the workspace's confirmations, so explore_get_graph now takes the workspace; a click sends the assistant the node's facts (kind, tier, owner, signals, counts, confirmation) in the message, and the prompt has it describe the node in two or three sentences without a read, the graph still moving to it. The user offered a full entity read per click; I argued for facts in the message, a tool call per click being slow and costly, and they took it.
- 2026-12-10: every graph node carries a confirmation glyph, green check, amber check for changed since, grey circle for nobody yet, with the three in the legend; the user found a missing check not intuitive enough.
- 2026-12-10: the graph is the assistant's default view for a question about a thing in the graph or what surrounds it; the card only for a question about a field or a source value. The graph bar gets an Open card button for the focus. Decided for the channels (Slack, Teams), to build with the channel: no rendered image; the same read becomes a short card, the thing, owner, confirmation, what it would take down rolled up, dependencies by kind, with the drills as channel-native buttons on dispatcher operations and a link to the panel's graph.
- 2026-12-10: graph nodes are kind-coloured circles with the confirmation glyph inside, the name below, the owner under the focus only; the signal count left the node (user: too much info) and stays in the hover line and the click message. A group is a dashed circle with +N.
- 2026-12-10: the circle's fill carries the confirmation: solid for confirmed, hollow for nobody yet, solid with an amber ring for changed since; no glyph inside (user disliked the grey circle).
- 2026-12-10: the impact and dependency steppers go from the graph bar (user saw no purpose; the read keeps up and down for the assistant and the channels). The focus is a larger circle with a white halo; its orange ring read as the amber changed-since ring.
- 2026-12-10: the members a group just opened get a halo in their kind's colour until the next change, and the hint names them; the user clicked +2 and saw nothing happen. The legend's line/arrow note went too.
- 2026-12-10: group nodes become the exception: width defaults to 50 per kind per level (user: the +N node is not a good look; draw the graph and size it for the screen). The group and open mechanics stay for a level wider than that.
- 2026-12-10: the desktop window, step one (user: our own window, deployed to many desktops). ui/src-tauri is a Tauri 2 shell around the panel: a first-launch sign-in screen asks for the server address and, until an identity provider exists, the dev user, remembered until sign out; the window calls <server>/lore-ui/api and /lore-ui/ops with its own origin, which the assistant and API allow through LORE_CORS_ORIGINS. The Vite build targets the bundle root under Tauri and /lore-ui/ otherwise. Not built here: no Rust on this machine; the user builds on Windows (README in ui/src-tauri). Next steps: tray and hotkey; native confirmation for decisions; the real identity provider; signing and auto-update. Aside the user raised: the MCP-only profile, Lore's server in Claude Desktop or Copilot with every tool, needs the token story and a tested connection.
- 2026-12-10: desktop step two: the window lives in the tray (close hides, the icon or Open Lore brings it back, Quit Lore on the menu) and CmdOrCtrl+Shift+L brings it to the front from anywhere, emitting lore:focus so the page unfolds the chat and focuses the message box. tauri-plugin-global-shortcut and @tauri-apps/api added. Unbuilt here; the user built step one on Windows and the window opened.
- 2026-12-10: deployment direction, decided with the user. Lore is an accelerator installed at clients, not a hosted web app: one Lore server in a box inside the client, a container stack with one configuration file, serving the assistant, the API, the MCP server, the graph database, the lake and the graph page, signed in with the client's Entra ID and using the client's model gateway or a direct key. The doors all point at that server: a Teams app (bot persona plus the graph in a tab), a Slack app (bot persona, the graph opened in the browser on the client's server), and optionally the desktop window as a signed MSI. The desktop window stays a demo option only; its work stops after the tray and hotkey test. Build order from here: Entra sign-in with roles from groups; the server bundle with its one config file, run through on a clean VM; the Teams app; the signed MSI; Slack when a client asks.
- 2026-12-10: the desktop window is removed again (user: easy to redo if ever needed). Everything in commits 8f88980 and 76b5a36 that was for it is gone: ui/src-tauri, the sign-in screen, the desktop branches in the page, the Tauri packages, LORE_CORS_ORIGINS and the CORS middleware. Next: the server in a box, then Entra sign-in, then the Teams app.
- 2026-12-10: Lore in a box (deploy/box). Two images from one Dockerfile, lore-core (MCP server and HTTP API, two processes in one container) and lore-assistant (the conversation service, which now also serves the panel's built page at /lore-ui/ and forwards /lore-ui/ops to the core's API, in app/assistant/web.py); a compose assembly with FalkorDB and RustFS for the testers, driven by one lore.env; make box-up/down/reset/config. New settings: LORE_BIND, LORE_ASSISTANT_PORT, LORE_API_URL, LORE_UI_DIR, LORE_MCP_ALLOWED_HOSTS (the MCP SDK accepts only localhost Host headers by default; the box names the core core:8020). httpx made an explicit dependency (it was already a dev and transitive one). Verified here: the stack comes up healthy, the page is served, an operation goes through the forward to the core, and a message reaches the model and the core over MCP inside the box. Decided: the box runs as LORE_ENV=development while sign-in is the stub, which refuses production; the identity adapter lifts that. No worker process yet; nothing seeds data, the graph starts empty. Next: Entra identity, then the Azure store adapter and model route, then the Teams app.
- 2026-12-10: Entra sign-in. app/adapters/identity/entra.py verifies a tenant's JWT for Lore's app registration (signature against the published keys, issuer, audience, window), person = oid, roles = Entra app roles in the roles claim; LORE_IDENTITY=stub|entra picks the adapter in the wiring; tests use a fake issuer with its own key pair, no network. The assistant answers GET /sign-in with the mode and ids; the panel uses MSAL (redirect flow, token in memory, renewed every ten minutes, name and Sign out in the header) when the mode is entra and the picker otherwise. PyJWT[crypto] and @azure/msal-browser added. Not yet done: the real sign-in against a tenant (portal steps in deploy/box/README.md); the dev stack and box keep the stub.
- 2026-12-10: pending actions (the confirm tier). app/core/services/pending.py: a confirm-tier call writes workspace/pending/<id>.json (user, operation, arguments and their hash, the versions of the entities named and of a named dataset's active mapping, a preview, fifteen minutes) and the dispatcher returns {pending_action, title, preview, expires_at}, audited as proposed; Operation gained an optional `preview` handler, used by the load run (mapping version and the mapping's preview counts) and the admin deletes (what they would remove, counted); the plain preview is the arguments plus the names of the entities they name. Three panel-only operations: review_approve_action (same person, pending, unexpired, hash and versions unchanged; runs the operation on the dispatcher's path audited as committed; else void with why), review_delete_action, review_list_actions; the work list has a kind `pending` first. Moved to confirm: ingest_run_load, ingest_run_batch (else it was the way round the confirm), admin_delete_mappings, admin_delete_loads, admin_delete_graph. The assistant loop puts a returned pending action into Reply.actions; the panel opens the decisions view (Do it / Cancel) when a reply carries one; the prompt says to describe it in one sentence and leave the decision to the canvas. Tests: tests/test_pending.py; tests that ran the confirm operations now propose and commit them through a `commit` helper, and the role matrix accepts proposed. Left: unattended callers (confirm handled as review) since no such caller exists; the review tier; the group of the commit operation is Review, so when Maintain operations move to confirm an editor cannot commit their own, to decide then; a failed commit (the load's apply_failed) leaves the action pending so the person can try again.
- 2026-12-10: Entra sign-in tested against a real tenant from the box: the Microsoft hop and the return work and the name shows in the header. The app role assignment in the portal failed, so the token carried no roles and the assistant was offered no tools; to be redone (remove the row, add the user again with administrator, sign out and in).
- 2026-12-10: ingest_run_load and ingest_run_batch are back at direct tier (user: the gate on a load is a blocker). A load is repeatable and only re-reads a dataset through an approved mapping, so a gate on it adds a click; the three admin deletes stay at confirm, since they are not reversible. The load preview handler went with it; the deletes keep theirs. The 2026-12-09 note that asked for confirm on the load is overtaken.
- 2026-12-10: maintain, step one: maintain_update_entity (app/core/services/maintain.py), confirm tier with a preview (name, what changes from and to, how many links a retirement takes out of the pictures). A status change or one field, never both; the field path is the same code as review_update_field (work.correct), recorded under human. New port method set_status with a conformance test: a person's retirement marks status_by = human, upsert_entity keeps it, retire skips it, active clears it; neighbours, links and link_counts leave out a retired far end with its relationship, so the graph picture and the cards treat what is retired as absent. Roles: administrators have Maintain (as with Review, so one dev user can do everything); the three action operations sit in a Decisions group every role has, since an editor must commit their own proposal, and the operation itself is authorized again at commit. Pending titles come from the entities' names. Left: maintain_delete_relationship (a human removed mark on the link, the readers skip it), then maintain_create_entity.
- 2026-12-10: maintain, step two: maintain_delete_relationship. Not a deletion: remove_link (new port method, conformance test on both stores) marks the relationship removed by a person; link() from a load keeps the mark, and neighbours, links and link_counts leave removed relationships out, as they do a retired far end. Preview: both ends by name and which sources gave the link; title "Remove TYPE from A to B". Left: maintain_create_entity; a way to put a removed relationship back (a maintain_create_relationship, not in the architecture list) if a person ever needs it, the sources' word being kept for that.
- 2026-12-10: a person's retirement of an entity and removal of a relationship live as marks on the node and the link in the graph (status_by = human). Emptying the graph and rebuilding it from the lake loses them, since the loads carry only what the sources said. When the operational store exists, record these decisions there and replay them after a rebuild.
- 2026-12-10: admin_list_decisions (administrators only, by the user's word): what people set in the graph by hand, the entities a person retired, the fields a person corrected with values, and the relationships a person removed with both ends and the sources that still give them; canvas view "decisions", each row opens its entity. The entity card carries its own removed relationships in a "removed by a person" slot, visible to anyone who can open the card (readers see the whole graph). Two port reads, decided_entities and removed_links, with a conformance test on both stores. A restore for a removed relationship is still not built.
- 2026-12-10: maintain, step three: maintain_create_entity. Type, kind where the type has kinds, name and other fields by the schema's names, checked against the schema; the preview lists the entities of the type whose names look the same (search by name, folded), so a duplicate is in front of the person before they commit; the entity is recorded under the human source with Lore's id as its key, so no load touches it, and it counts as a decision. The three maintain operations in the architecture's starting set are built. Left in this area: a restore for a removed relationship; a person's links for a hand-made entity (no maintain_create_relationship in the architecture yet).
- 2026-12-10: the Data quality group (app/core/services/quality.py), three reads: quality_get_coverage (per type, the active entities, how many have no relationship, and per field how many carry a value with required marked; canvas view coverage), quality_list_duplicates (the undecided pairs the match rules find, reusing review_list_candidates, with the assistant's judgement when one waits; canvas view duplicates, sides open their entity; deciding stays on the matches view), quality_list_stale (entities a load retired, not a person, oldest first, with what still points at each; shown as cards). Administrators got the group too, as with Maintain and Review. Scans by type with the same SCAN bound as graphview and work; a port read per type replaces that when graphs grow. Every group of the architecture's starting set now has its operations except the unbuilt singles: explore_get_history, explore_get_neighbors, explore_list_entities, mapping_list_drafts, review_get_exceptions, review_get_proposal, review_list_batches, admin_propose_schema_change, admin_search_audit_log.
- 2026-12-10: tool scaling, laid before the next areas arrive (the administrator's list was 38 tools, about 20k tokens a call, uncached). Three things. The registry keeps a tool's name prefix apart from its group (roles.py: PREFIXES, GROUPS with a line each, ROLE_GROUPS), so a label can change without a rename; each operation carries loading core or deferred, default deferred. The groups were relabelled by what a person does: Explore, My work (the work list and the person's own proposals; was "Decisions"), Maintain, Match, Match decisions (panel), Confirm, Data quality, Mapping, Ingest, Reset, Settings, Audit; the old Review and Administration labels are gone. Role changes: every role has My work; reviewers gained Audit (admin_get_workspace, admin_list_decisions). review_update_field became panel-only: it is the conflict row's operation, and a model proposes a field change through maintain_update_entity, which removes the look-alike pair. The Claude provider sends the whole static list with deferred tools flagged defer_loading and the BM25 tool search beside them, caches the system prompt and the tool list, and puts the cache marker on the last message (claude.py request_for, unit-tested); the administrator's prompt went from 19,903 to 8,760 tokens (count_tokens), the second call of a conversation read 8,683 from cache, and the live assistant found and called deferred tools (admin_get_workspace, mapping_list_sources) by search. Not done, deliberately: moving each area's choreography out of system.md into tool descriptions, one area at a time once the evaluation set exists. Watch for discovery misses: the model failing to search and saying it has no tool; explore_get_status stays core and lists every tool by group.
- 2026-12-10: token use made measurable and bounded. Each turn's reply carries usage (calls, input, output, cache_read, cache_written, cleared) summed over the turn's model calls, and the assistant logs one line per turn with the same numbers, names and sizes only. The Claude provider moved to the beta messages endpoint for context editing: once a conversation's input passes 30k tokens, the oldest tool results are cleared server-side, at least 5k tokens at a time, the results of the last ten tool calls kept whole; the model's own sentences stay, so what it found and said is not lost, and it reads again when it needs a result it no longer has. Effort is a setting (LORE_ASSISTANT_EFFORT, medium by default) to be moved against the evaluation set. Output budgets: quality_list_duplicates and quality_list_stale take a limit (default 20, at most 200) and report the total; search, graph view and work list already paged and now declare their budget in the registry. Live, three turns as administrator: uncached input 6 to 8 tokens a turn, cache reads 9k to 33k; clearing was accepted by the API but not seen firing, since it needs more than ten tool calls and 30k tokens in one conversation. Coverage has no limit: it is bounded by the schema, one block per type and kind.
- 2026-12-10: the audit log left memory. FileAuditSink (app/adapters/files/audit.py): one append-only JSON Lines file, each line carrying the hash of the line before and its own SHA-256 over both, so the chain is what the architecture's AuditSink row asks for and `verify` finds the first altered or missing line; the chain continues across restarts. Settings LORE_AUDIT_SINK (file, or fake, which the tests pin) and LORE_AUDIT_PATH (data/state/audit/audit.jsonl); on the box a named volume holds it. Still to come, with the OpenTelemetry slice: a trace id on each record (the field exists, nothing fills it), forwarding, and admin_search_audit_log over the file.
