# Target architecture

The design the app is built to.

## 1. What we are building

An application that holds enterprise context: data describing an organization and how its parts fit together, stored as a graph with a vector index for semantic search. An AI assistant is the main way in. It replaces the prototype's page-and-tab navigation and brings back the information and views a user needs.

- Users are people inside the client organization.
- 20 to 30 functions at completion, defined and added one at a time.
- Full lifecycle (read, create, update, delete, approve), according to the user's role.
- Data arrives by sync from source systems and is reviewed and validated by people before it becomes part of the live graph.
- One separate deployment per client, in the client's environment.
- Portable: each client chooses their cloud, graph database, vector store, relational database, data lake, sign-on provider, and AI model or agent framework.

## 2. Where we are starting from

The app in `app/` was built new to this design beside the prototype in `engine/`, which it reads and does not extend. The reference stack is Claude, FalkorDB for graph and vector, and S3-compatible object storage, each behind a port so a client can choose otherwise.

## 3. Decisions

- The API is the core; the MCP server is a thin layer on top; no A2A for now.
- Access is role-based at the tool level. No record-level or field-level rules.
- Access split by part of the graph may come later; leave room for it now.
- Data enters by sync, with human review and validation.
- Graph database, vector store, lake, and model are swappable per client.
- No anchoring on PostgreSQL: operational state sits behind a port, and the relational engine is chosen per client.
- One deployment per client for now.
- The lake plays two roles: the client's lake as a read-only source, and working storage the app owns.
- MCP server and assistant are separately deployable.
- Web panel first as the prototype's surface; Teams or Slack as the product's.
- Docker Compose now; Kubernetes packaging when a client requires it.
- Tools are defined one at a time, each to the tool contract in section 11.
- Source onboarding is done by a client administrator inside the app and produces a mapping specification, never generated code.
- Each deployment includes some relational database for operational state; until it exists, proposals and decisions live as files in the workspace.
- A confirm-tier write is committed only by a person, in their own session; the model never holds the means to commit.
- Synced facts are kept as per-source assertions; the graph is derived from them.
- Identity resolution uses a cross-reference and match rules, not a single key.
- Capability groups are a label for role grants and evaluation; one static, role-filtered tool list, with deferred tools found by search.
- Design for portability everywhere; build the reference stack first, with in-memory fakes proving each port.
- Python owns the core; TypeScript is UI only.
- One Python codebase with strict layers, not separate services.
- No agent framework: our own small loop behind a model interface.
- OpenTelemetry for telemetry.
- Role set: viewer, editor, reviewer, administrator.
- Source templates are product content, researched at build time, one per supported source system, never written at a client (2026-12-09).
- Matching is never decided by code on load: the AI proposes, a person decides, and a wrong merge costs a split (2026-12-09).
- The trust order is per entity type and is set in one place, the trust page, where an administrator moves a source earlier or later; a mapping's approval only adds its source at the end of the rows of the types it produces (2026-12-17, replacing the 2026-12-09 ruling that the approval first set it, after the preview's per-approval choice showed a wrong order with no good way to change it).
- In production, ingest is trigger-driven by a worker; the assistant runs one dataset by hand (2026-12-09).
- Lore is installed at clients as one server in a box with Entra sign-in; the doors are a Teams app, then Slack on request. A desktop window was built and removed (2026-12-10).
- The replay model is claude-opus-5-5 at low effort; a Sonnet comparison waits for the evaluation set (2026-12-14).

## 4. Layers

```
Callers                              Python codebase                          Adapters, chosen per client
-------                              ---------------                          ---------------------------
Web panel (TypeScript) ──conversation interface──▶ Assistant service ──model adapter──▶ Model provider (Claude today)
Slack / Teams plug-ins ──conversation interface──▶ Assistant service
                                     Assistant service ──MCP, with the user's token──▶ MCP server
Client's own agent ──MCP, with the user's token──▶ MCP server (one endpoint, tools filtered by role)
Web panel ──views and confirmations──▶ HTTP API

MCP server ─┐
HTTP API   ─┼─▶ Core services (dispatcher, rules, review, audit)
Worker     ─┘   (sync, embedding, index jobs)
                        │
                        ▼
                Ports (graph, vector, operational store, object store,
                       identity, secrets, audit, embeddings, sources)
                        │
                        ▼
                Graph database (FalkorDB today)
                Vector index
                Operational store (any relational database)
                Object store (S3-compatible today)
                Sign-on provider
                Source systems and client's lake (read-only)
```

Arrows show which part calls which. The web panel calls the HTTP API directly for views that are not conversations (review queue, graph explorer) and for confirming pending actions.

### Components

- Core services. All business logic. Knows nothing about AI or MCP and can run with only the UI.
- Dispatcher. The single path by which any operation runs. See section 5.4.
- Ports and adapters. Ports are small interfaces the core owns. Adapters implement them for one technology each. A client deployment is a choice of adapters made in configuration.
- Operation registry. One definition per function. See section 5.1.
- API. HTTP routes for the UI. No business logic.
- MCP server. Exposes registry operations as tools on one endpoint. No business logic. Verifies the end user's token itself.
- Assistant. The conversation loop and model adapters. Talks to the MCP server like any outside agent would.
- Channel plug-ins. Slack and Teams. Each translates platform messages to and from the assistant's conversation interface.
- Worker. Background jobs: sync, embedding, index rebuilds. Writes only through core services, under a restricted service role.
- UI. TypeScript web panel: the assistant chat plus view components (tables, graph view, diffs, review queue, confirmation cards, mapping editor). Its theme is the variable block at the top of the stylesheet alone, from a designer's pass of 2026-12-17 (docs/design/palette-20261217.html: a light theme and a dark one, every text pairing measured against the contrast floors, a type ladder with 13px as the smallest size, kind colours retuned per surface, graph nodes with their labels on a pill of the drawing surface so lines pass behind them). The owner tried both and kept the dark, with the window set to the brand mark's own navy and the pane, card and drawing surface stepped up from it in the same hue; the light block on the page is the alternative, a paste away.

## 5. The spine

Shared by the assistant, the MCP server, and the functionality. Everything else is separate.

### 5.1 Operation registry

Each function is defined once and used three ways: the core implements it, the API and MCP server are generated from it, and the assistant sees it as a tool.

| Field | Purpose |
|---|---|
| Name | Permanent once released. Tool names are a client-facing interface |
| Version | Tool definitions are versioned; a breaking change is a new version |
| Group | A label: the capability group it belongs to (section 12) |
| Description | Written for the model: what it does, when to use it, when not to |
| Input and output models | Typed; one source for API docs, MCP tool schemas, and TypeScript types |
| Kind | Read or write |
| Allowed roles | Which roles can call it |
| Risk tier | Direct, confirm, or review (section 9) |
| Output budget | Paging limits for results (section 11) |
| Errors | Named failure cases with messages the model can act on |
| Audit event | What is recorded when it runs |
| Display hint | How a channel should render the result |
| Exposure | Model, the default, or panel: an operation a model is never shown and can never call, only a person in the web panel, such as approving a mapping. The dispatcher refuses it to any call made for an agent |
| Leads to | The tools a result of this one leads to next (the workspace read to the three deletes, the sources listing to the profile and draft tools, the tickets listing to the records and replay tools). Once the result is in front of the model, the loop puts those tools' definitions in its hands by reference, so the next call needs no search and has the schema; a dangling name fails the build (section 16). Declared on the tool whose result leads on, never on the tool led to. Where what a result leads to depends on the call, the result carries it instead: an output model may declare a `leads_to` list, as the guide's does with the steps of the process asked for, and the loop reads it the same way; only an output model can put the field there, so text inside a result cannot |

### 5.2 Request context

Carried through every layer on every call: user identity, roles, client ID, scope (which part of the graph; "everything" for now), channel, calling agent, trace ID.

It is built only by an entry point (API, MCP server, worker) from a verified token. It is never taken from model output, tool arguments, or request body fields.

The calling agent names the door the call came through (the assistant), so panel-only operations can be refused to it; it is not an identity of its own until the agent credential in section 14, "Lore's own identity", exists.

### 5.3 Shared plumbing

Configuration, telemetry, error types.

### 5.4 Dispatcher

Every operation, from any entry point, runs through one dispatcher that performs the same steps in the same order:

1. Verify the request context.
2. Authorize against the role map. Deny by default.
3. Validate inputs against the typed model.
4. Enforce the risk tier.
5. Execute.
6. Write the audit record. If the audit record cannot be written, the operation fails.

Individual functions never implement their own permission checks.

Pending actions are the dispatcher's own (app/core/dispatcher/pending.py): it writes one for a confirm-tier call and returns the preview, whose `title` says in a few words what the action would do. The three panel operations that decide an action (approve, cancel, list; app/core/dispatcher/actions.py) are registered by the dispatcher itself when it is given the actions, since approving runs the proposed operation on the dispatcher's own path, re-authorized and audited as committed.

## 6. Hard rules

Rules marked (test) are enforced by tests/test_layers.py, tests/test_registry.py and tests/test_settings.py, which fail the suite; the rest are convention, enforced by the dispatcher's code where it says so and otherwise by the person reading.

- Import direction (test). core imports only core and shared. adapters import core/ports, core/schema, shared, and vendor libraries. api and mcp_server import core, shared and the composition root. assistant imports only shared and holds its own model and MCP clients. Nothing else; worker and channels are not built.
- Only adapters import a database, object-store, or vendor client library (test).
- No query language (Cypher, SQL, or any other) outside an adapter.
- The assistant reaches the core only through the MCP server, over the network, and through the HTTP API for the two panel-exposed replay operations (section 23).
- Tool schemas are flat, every list tool reports a total and its limit is capped by its budget, every declared error is one its module raises, and the writes a model may run at direct tier are a named list (test).
- Every setting the code reads is documented in .env.example, and nothing else is (test).
- The API and MCP server contain no business logic.
- Every operation runs through the dispatcher. Every write goes through core services, including from the worker and scripts.
- Permissions, validation, confirmation, separation of duties, and audit are enforced in the core, never in a prompt, a tool description, or the agent loop.
- The request context comes only from a verified token.
- IDs are generated by the core. Database-internal IDs are never stored or returned.
- Every node, relationship, vector entry, and operational record carries a client ID and a domain tag.
- No secrets in code, in the repo, in logs, or in anything sent to a model.
- The product never runs model-generated code.
- Text that originates in a source system or in the graph is untrusted data. It is never treated as instructions and never interpolated into a query or command.
- The means to commit a confirm-tier or review-tier write is never returned to a model.
- Telemetry records names, sizes, counts, and timings. It never records argument values or content.

## 7. Ports

Keep each interface small: every operation here must be implemented and tested by every adapter.

| Port | Operations |
|---|---|
| GraphStore | As built: get_entity and get_entities (many ids, one read), list_entities (type, kind, status; offset, limit, total; by name), search (text; offset, limit, total), tally (active entities by type, kind and source), count, find_by_source_key, find_by_fields, duplicates, upsert_entity, link, remove_link, retire, set_status, merge, split, mark_not_this, neighbours, links, link_counts, decided_entities, removed_links, clear. Planned: bulk upserts, find_path, apply_batch (idempotent, journaled). No service reads a whole graph through search; an aggregate over a type pages through list_entities |
| VectorStore | As built (2026-12-17): upsert, delete, get, search (k nearest, one type, the embedder named so two embedders' vectors are never compared), alike (every pair of a type at or above a threshold, one call, so a store with an index answers it there), clear, count. One entry per active entity, its text the entity's names, the vector a unit vector, the embedder recorded on the entry; the conformance suite runs on the fake and on FalkorDB (LORE_LIVE_TESTS). Rebuild is a core function over the graph (services/embedding.py), not yet an operation |
| OperationalStore | Planned. Repositories for assertions, cross-references, proposals, sync runs, mapping drafts, pending actions, conversations, and the change sequence |
| ObjectStore | put, get, list, delete |
| Embedder | As built (2026-12-17): describe (name and dimension) and embed (texts to unit vectors). Two adapters: trigram, lexical and in code, character trigrams hashed into a fixed dimension, the same on every run and what the tests use; and minilm, all-MiniLM-L6-v2 run in process through fastembed, 384 dimensions, the owner's pick for the demo. They score differently: the trigram sees spellings (payments-api against payments api svc 0.87, against payments-db 0.70), the model sees meaning (the same pair 0.71 and 0.68, but Merchant Portal against merchant portal api 0.85 and Card Acceptance against its In-store offering 0.84), so the similar rule's threshold is set with the embedder in mind |
| IdentityProvider | verify a token (issuer, audience, expiry); return the user and their groups |
| SecretStore | get a secret by name |
| AuditSink | append a record; append-only and hash-chained |
| SourceConnector | declare full or delta; list changes since a marker; fetch a dataset as records; list current keys |
| ModelProvider (assistant side) | messages and tool definitions in; streamed text and tool calls out, with stop reason |

Rules:

- Graph and vector are always two stores. The core does the joining: vector search returns entity IDs, then the graph expands from them. An adapter for a combined product implements both ports.
- Reads take scope as a mandatory parameter. GraphStore and VectorStore reads receive the scope from the request context, and a conformance test proves one scope cannot read another's data. This is what makes later partitioning a configuration change.
- Named methods are allowed. Where a prototype query cannot be expressed with the operations above, add a named, intention-level method to the port (for example list_unowned_applications) with a conformance test. Do not loop in Python over single reads.
- Batch apply is journaled. Graph databases differ in transaction support, so an approved batch is applied through an idempotent journal in the operational store and can resume after a failure.
- OperationalStore is portable SQL. One adapter on a standard SQL toolkit, engine chosen in configuration. No engine-specific types, no stored procedures, schema changes through a migration tool, and tests on two engines (for example SQLite locally and one server database in CI).
- ObjectStore is defined by behavior. The first adapter is S3-compatible. It runs as two configured instances: a read-only source and a read-write workspace.
- ModelProvider passes provider-specific blocks through opaquely (for example reasoning state some providers require returned with tool calls) and supports parallel tool calls.
- Every port has an in-memory fake. It makes tests fast and is the second implementation that proves the port. A second real graph adapter is built when the licence review or a client requires it.
- One conformance test suite per port. Every adapter and the fake pass the same tests.

## 8. Where data lives and how it stays correct

### Stores

| Store | Holds |
|---|---|
| Graph | Approved current state only |
| Operational store | Planned. Per-source assertions, cross-references, proposals, sync runs, mapping drafts, pending actions, conversations, change sequence. Today proposals, drafts, confirmations, pending actions and replays are files in the workspace object store, and conversations are in the assistant's memory |
| Object store | Raw snapshots, exports, source text behind embeddings |
| Vector index | Derived from the graph; rebuildable |
| Audit sink | The audit log |

### Standard schema

The schema belongs to the core as one database-neutral, versioned file. Adapters build their indexes from it, the core validates writes against it, and the assistant reads it through a tool. It carries:

- A plain-language description of every entity type, relationship type, and property.
- Match identifiers per entity type (see identity resolution below).
- Required fields and allowed values.
- Relationship rules: which entity types each relationship connects, and in which direction.
- The standard fields on everything: ID, client ID, domain, status, last-seen run. These system fields cannot be targeted by a mapping.
- A version number. Within a major version, changes are additive only. Client extensions live in their own namespace. A schema change runs a compatibility check that pauses any mapping it affects.
- As built (2026-12-17), a field's value set is closed only where code dispatches on it. The owner's rule: new values will come across that nobody foresaw, people correct bad data, so a field is rigid only where it must be. A field declares `values` when code reads the value, the kind on every type (the card, the graph bands, the match rules and the relationship rules dispatch on it), autonomy on Action (the dispatcher's tiers) and role on the two relationships (the card); there a value outside the set is a mapping problem and a new value is a schema change. A field declares `examples` when only people and the model read it, category and provider on platform, infrastructure, network and api; the checker and the loader take any value, the mapping model and the schema view see the usual words as examples, and a person tidies on the card or a mapping normalises through a lookup chosen once per value. A field has one of the two, which the schema parser enforces.
- As built (2026-12-17), BELONGS_TO connects a team to the group above it, after the Backstage catalog's nine childOf links had nowhere to land and the mapping model said so: group hierarchies are what every people source carries, Backstage's groups and Workday's supervisory organisations alike, and an incident asks who is above the team that owns a thing. The Backstage template maps a group's childOf to it and carries parentOf once, from the child; the sample's nine links land. The Workday template is unchanged until its pull is seen to carry a parent.
- As built (2026-12-17), Service gains the kind `network`: a VPC, a subnet or a security group, with category, provider, region, cidr and resource_id. The owner asked for it and the Terraform state sample made the case: every instance there depends on a subnet and a security group, so with the network left out 42 of the 43 dependency links dropped as unresolved ends, and a full subnet or a blocking group is what an incident names. The Terraform template loads the three types and every dependency now resolves. A subnet's and a security group's link to their VPC lands as DEPENDS_ON, since the state names the VPC by its id and the key is the address; a containment link waits on a way for a mapping to name an entity by a second id, which is named and not built. The similar match rule will pair sibling subnets the day a second source carries them; the judge's prompt rules a thing and its part different.

### Assertions and survivorship

Planned. Today the graph keeps which source gave each field (field_sources, see the GraphStore port) and a trust order per type decides between sources; a person's correction is recorded under the source "human", which heads every order. The full model:

A property graph keeps one value per property and no history beneath it. To support provenance, source precedence, human overrides, and undo:

- Every sync and every human edit is recorded as an assertion: source, source record key, core entity ID, field, value, sync run or user, time.
- The value in the graph is computed from the current assertions by precedence rules set per field. A human correction is an assertion from the source "human", which wins by default.
- "Where did this value come from" is answered from the assertions.
- Reversing a sync run means retracting that run's assertions and recomputing the affected entities.

### Identity resolution

- A persistent cross-reference maps (source, source record key) to a core entity ID.
- Each entity type has ordered match rules: an existing cross-reference first, then normalized strong identifiers (such as email or employee number), then weaker signals.
- A certain match links automatically. An uncertain match becomes a merge proposal for a person. Merges are never auto-approved.
- Merge and unmerge are defined operations. Unmerge is possible because assertions keep their source keys.
- Matching runs on create, on update, and across each sync batch.

### Removal

- A connector declares whether it delivers full snapshots or changes only. For change-only sources, the current keys are reconciled periodically.
- When a source no longer has a record, its assertions are withdrawn. An entity with no remaining source assertions becomes a retirement proposal. Entities are retired, not deleted.
- A person retires an entity too, through maintain_update_entity, and that word stands: a load that still reports the entity leaves it retired, until a person sets it active again. What is retired is absent from every picture, with its relationships; its own card still answers by id.
- A person removes a relationship through maintain_delete_relationship the same way: it stays, marked removed, the sources' word kept, a load that still reports it leaves it removed, and every read leaves it out.
- A circuit breaker pauses any run that would retire more than a configured share of a type.

### Graph and vector consistency

- When a batch is applied to the graph, the affected entity IDs are written to a change sequence in the operational store.
- An idempotent worker job reads the sequence and updates the vector index.
- A reconciliation job compares content hashes and repairs drift.
- Each vector entry records the embedding model and version. On an embedder change, a new index is built alongside and swapped in. Vectors from different models are never mixed.
- As built (2026-12-17), with no worker and no change sequence yet: the load writes the entries of the entities it landed, one batch after the graph; an approved match rewrites the kept entity's entry, with its other names, and drops the merged one's; deleting the graph clears the index. A store refuses to search across embedders; a changed embedder means a rebuild, which is a core function and not yet an operation. The index serves one use so far: the `similar` match rule in the schema (Service, 0.8), which pairs entities of a type whose names the index scores at or above the threshold, beside the field rules, so the candidates read, the decisions list and the entity card show pairs the field rules miss, payments-api against payments api svc, for a judgement; the threshold picks the pair and never decides it.

### Other data rules

- Duplicate detection runs on create.
- A neutral export format (plain files of entities and relationships) is used for test seeding, backup, and moving a client between databases.

## 9. Access and write safety

### Access

- Roles are granted capability groups; individual tools can be excluded. The dispatcher denies anything not granted.
- Roles come from the client's identity provider groups, not from a user list in the app.
- Anyone with read access can see the whole graph. Sensitive source attributes are therefore excluded before they enter the system (section 10).

### Separation of duties

Enforced in the core: the person who proposes is never the person who approves. This applies to data proposals, schema changes, auto-approval rules, and the role map.

A mapping is the exception: onboarding is done by one administrator, a few times. They build it, look at the preview, and approve it themselves. The safeguard there is that the approval is a person's own act in the web panel, through an operation the assistant is never shown and cannot call.

Lore's own identity (section 14) proposes and never decides, so it is always on the proposing side of this rule.

### Risk tiers

| Tier | Behavior |
|---|---|
| Direct | Runs immediately. Reads and low-stakes writes |
| Confirm | The tool call creates a pending action and returns a preview. The user commits it in the web panel or API, in their own signed-in session |
| Review | The tool call creates a proposal. A different person approves it in the web panel |

- A pending action is single-use, expires, and is bound to the user, the operation, a hash of the arguments, and the versions of the entities involved. If anything changed, it is void.
- The model receives the preview and a reference for display. It never receives anything that can commit the action.
- Review tools let the assistant list, summarize, and prepare a decision. The approval itself is a pending action the reviewer commits.
- For a caller with no interactive user, such as an unattended client agent, confirm-tier operations are handled as review-tier.
- Read and write are separate tools.
- A write retry, when one exists, will carry an idempotency key generated by the entry point or the assistant loop, never by the model. None exists today, and the loop carries no key (2026-12-15).
- Confirm tier today: the three maintain writes, the three admin deletes, review_delete_confirmation and admin_update_trust (the last two since 2026-12-15: each undoes or outweighs a person's decision). Every write a model may run at direct tier is named in tests/test_layers.py, so adding one is a deliberate act.
- Proposals carry the entity versions they were built on. A proposal built on a stale version is superseded, not applied.
- Deletes always preview what they would sever.

## 10. Sync and review

```
Source systems and the client's lake (read-only)
        |
        v
Raw snapshot in working storage (unchangeable, timestamped)
        |
        v
Ingestion engine applies the source's active mapping (section 13)
        |
        v
Assertions, staged  -->  identity resolution
        |
        v
Proposals: creates, updates, merges, retirements
        |
        +--> auto-applied under approved rules (structured fields only)
        +--> exceptions to human review
        |
        v
Applied to the graph by journaled batch  -->  change sequence  -->  vector index
```

- Review is by exception. A first load can be a hundred thousand records, so reviewers see conflicts, merges, retirements, overridden human corrections, and rejects. The rest is summarized with counts and samples and accepted as a batch.
- Auto-apply rules are approved by two people and cover structured fields. Merges and retirements are never auto-applied. Free-text fields are auto-applied only if the client enables it.
- Status says a fact was accepted, not that its text is trusted. Text from sources stays untrusted content whatever its status.
- The assistant helps reviewers by summarizing a batch and flagging anomalies. Its summaries are advisory and always shown beside the raw differences.
- As built (2026-12-17), the judging pass: the pairs the match rules put together that nobody has judged go to a model of their own (`LORE_JUDGE_MODEL`, with its effort and cap), in batches of one type, each side packed in full by code from the entity read (its names, its sources with their keys, its fields with the source of each, its relationships, what a person confirmed and what a person said it is not), under the owner's prompt `app/assistant/prompts/judge.md`; the model answers two tagged lines a pair, and code records each judgement that is one of the three words with a reason through `review_propose_match`, so it lands as a merge to decide, recorded as the person via the assistant since the pass runs over the person's own MCP connection in the assistant service. A judgement outside the three words is left unjudged and counted, never read into something else; a proposal the core refuses is counted by its code. The pass runs when the panel has run a load, and on Judge them on the decisions list or the candidates; the chat still judges a pair on request with the same tool. The judgement is the model's and the decision stays the person's.
- As built (2026-12-17), the findings, the first slice of widening the judge past duplicates after the owner found it narrow once the estate was loaded: `quality_list_findings` is what code finds wrong with the graph, in four kinds, each packed by code with what a judge needs so the judge reads and judges and never reads the graph for itself. Duplicates are the match candidates nobody has judged, under the work list's item id; orphans are active entities with no relationship at all, each with its nearest five in the vector index of any type and, per neighbour, the relationship types and directions the schema could connect the two by; conflicts are fields two sources disagree on, one per entity and field, with every source's value and whose stands; loose ends are relationships the newest load of a dataset could not write because one end's key was not in the pull, with the end that is in the graph, the missing key, the type it was meant to be and the nearest entities of that type, found by embedding the key (a row with neither end in the graph is not a finding). Every kind is found and counted on every call; the index is read only for the page returned, the orphans' own vectors in one read and one search each. A finding dismissed on the work list stays out, by the same id. The thresholds are the schema's match rules; neighbours carry their scores and no cut-off, for the judge to weigh. Not yet: the judge over the new kinds and its proposals (link, owner, which source, leave it), the kinds on the work list with approve and dismiss, and the writes an approval makes; and cross-type pairs among linked entities, which need the index's alike read across types, a port change to ask about.
- As built (2026-12-17), the judge over the findings, the second slice: the judging pass takes a kind, and over orphans, loose ends or conflicts it reads each unjudged finding's subject and neighbours in full through the entity read, packs them per finding (the subject as a pair's side is laid out; an orphan's neighbours each with their type, score and the ways the schema could connect the two, from the subject's side; a loose end's missing end and the nearest of its type; a conflict's values and whose stands), judges them in batches of one kind and one type under the same prompt, widened with the three kinds and their output lines, and records each answer through `quality_propose_fix`: link to a listed neighbour under a listed way, same as a listed neighbour of the subject's type, which source's value stands, or leave, each with a reason. The core checks the finding stands, is not already proposed, and that the neighbour, the way and the source are ones the finding lists; a loose end's relationship and direction are its own. The proposal is stored apart from the match proposals, as the person's via the assistant, and the finding carries its open proposal, so a pass judges each once; a fix outside the four words or without its parts is counted as unanswered, a refusal by its code. Pairs still go through `review_propose_match`, and a same on an orphan toward a neighbour no match rule pairs is allowed because the finding's own neighbour list is what put the two together, which the ruling of 2026-12-15 on free judging did not foresee; recorded here for the owner. Not yet: the kinds and their proposals on the work list, and the writes an approval makes.
- As built (2026-12-17), the findings on the work list, the third slice: the list gains four kinds, in its order after merges: fix, a judgement on a finding waiting on a person, worded as a question as a merge is (Link a to b by OWNED_BY? Is a the same service as b? a: take itsi's tier? Leave a as it is?) with the judge's reason as its detail; and orphans, conflicts and loose ends, the findings nobody has judged, each saying what it is and that nobody has judged it. The duplicates come from the same findings read, so the list computes them once. Dismissing a fix rejects the proposal, under the person's name and the time, and the finding comes back for the next pass; dismissing a finding hides it by its id, as before. The Work page shows the four sections with a Judge button on each finding kind, which runs the pass over that kind, and the list refreshes when the pass ends. This supersedes the ruling of 2026-12-15 that a conflict is not work because the trust order's pick stands: the pick still stands, and the conflict is now on the list so a judge can say whose value the evidence carries and a person can take it. Not yet: Approve on a fix and the writes it makes.
- As built (2026-12-17), Approve on a fix, the fourth slice: `quality_approve_fix`, panel-only in the new Data quality decisions group for reviewers and administrators, is the person's decision and makes the write the fix names. A link is written under the source human, as a load writes one, in the direction the proposal carries; a same merges the subject into its neighbour, the way an approved match does, the index following, and records an approved match proposal beside it, paired by hand (no rule), so the match history shows it; a source lands as the person's correction with that source's value as it stands in the newest load, which heads every trust order and so stands through later loads until the person changes it; a leave dismisses the finding by its id. An entity the fix needs that is no longer active, or a source that no longer gives the field, refuses the approval and the proposal stays open. The Work page's fix row has approve beside dismiss. With this the four slices of widening the judge are built: code finds, the judge judges, the person decides, and the graph changes only on the decision.
- As built (2026-12-17), a similar pair stands only when it is the one pair between its record and the other side's source, after the owner found the index pairing ITSI's Card Acceptance with ServiceNow's Card Acceptance and its two offerings, and Ledger DB with ledger-db-1 and ledger-db-2, and said code should eliminate those: a source holds them as distinct things under distinct ids, so at most one is the record, a near name cannot pick, and an exact pair, where there is one, already has. The check is in the candidates, before any judge sees the pair, and a pair a field rule made is never dropped. On the box it would have kept 38 of the 182 proposals from being raised, 25 of them judged different and 4 unsure; the 9 sames it costs include three exact names across kinds (payments-db-ro-1 as platform in one source and technical in another), which the kind-and-name rule misses on the kind and the index caught, a gap of the field rule, not of this check. The shared-id rule, two records carrying different ids from one system are different things, waits for a source that carries another system's id; none on the box does, and the templates map no such field.
- As built (2026-12-17), the merges are one row per thing, after the owner found 182 pairs on the work list and asked that they be grouped, not paired off: the open proposals the judge called same that share an entity make one group, since four sources holding one thing give six pairs and a person decides the thing once; a different or unsure judgement is a row of its own. The row names the group's names and sources (Are payments-db and payments-db (Postgres) one service, from servicenow, itsi, pagerduty, backstage?) and its proposals in its id. `review_approve_group`, panel-only in Match decisions, approves them at once: the proposals must be open and make one connected thing of one type, every entity active, or nothing is merged; the records join the entity whose source stands highest in the type's trust order (then the one with more sources, then the lesser id), the index follows, and each proposal is approved under the person's name. On the box the 182 pairs make 95 rows, 31 groups of two to six and 64 single pairs. Dismiss on a group still dismisses the row; rejecting a group's pairs one by one stays on the Matches page.
- As built (2026-12-18), the system prompt is the owner's, after the assistant kept describing the canvas on every click and three texts arguing against it did not stop it: the prompt now says what the assistant is for (two jobs: guide a defined process, answer a question about the graph) and what results are for (to know what is being worked on, not to retell), types every step (a tool of its own, another assistant's, the person's), and holds the reply shape with four examples of its two shapes. It overrides the descriptions' "what to say from the result" lines on purpose; those lines come out of the descriptions as an audit of their own. The result note is the fact alone, "This result is on the canvas." Judged against docs/prompt-checklist.md: checks 1 and 3 changed the text; placement findings (the canvas assumed, the match criteria and the profile rule in the prompt, the no-deciding-tool clause) and the check 2 and 7 findings on the owner's shortened rules are left on record, the owner's call.
- Each sync run records what it processed so later runs pick up only what is new or changed.
- Sensitive attributes are classified before anything else sees them. Unclassified fields are treated as sensitive: not landed in the graph and not shown to a model.
- The app never writes into the client's source area. Publishing validated data back to the client's lake is a separate, explicit export at review tier.

## 11. Tool contract

A tool is done when all seven exist and the evaluation gate passes (section 16).

1. Name and description, written for the model.
2. Typed inputs and outputs, with a compact and consistent output shape.
3. Classification: group, read or write, allowed roles, risk tier.
4. Output budget: a limit, an offset for the next page, and the total count; the budget's limit is the most a page may hold. Large results are returned by reference (IDs the UI renders), not pasted into the conversation.
5. Errors the model can act on, including state errors (for example "No draft exists for this source. Create one first.").
6. Audit event.
7. Three to five test tasks with expected outcomes, including one where this tool should not be chosen.

Rules:

- Naming. `<prefix>_<verb>_<thing>` at creation, for example explore_get_entity; the prefix comes from a fixed list and names the family the tool was born in. The name is then permanent, even if the tool's group label later changes: the registry keeps prefix and group apart. Verbs: get, list, search, find, count, preview (read); create, update, delete, submit, approve, reject, propose, run, export (write).
- Schemas stay simple. Flat objects, enums, required fields. No unions or alternative shapes, which weaker models handle worst. A lint check enforces this.
- One clear action per tool. Keep the count down by not mirroring every endpoint, not by packing different actions into one tool.
- No hidden tools. A tool that needs prior state returns a state error. The tool list does not change with conversation state. What may vary is how much of the list sits in the prompt: each operation is marked core (always in the prompt) or deferred (declared to the provider with its full list but loaded into the prompt only when the provider's tool search finds it). The list the model may call from is the same either way.
- Behavior that spans tools is enforced in the core, not described. "Validated data by default" and "proposer is not approver" are code.
- Guidance on when and how to use a tool lives in its description. A client's own agent never sees a system prompt of ours.
- An argument that names a schema type carries the schema's type names in its description, added at registration from the schema, so a model never guesses the spelling (test).

## 12. Capability groups

A group is a label on each tool. It is used for role grants, the status canvas's table of contents, documentation, and organizing evaluation. It is not an endpoint and not a loading unit; a tool's name prefix is not its group.

- The MCP server has one endpoint and returns one static tool list per role, each tool carrying its group and whether it is core or deferred.
- Group by what the user is trying to do, not by data type or technical layer.
- Each group has a one-line description that does not overlap with any other (`app/core/registry/roles.py`).
- Parameter names, output shapes, and error shapes are the same across groups.
- Loading. The model provider sends the whole list; core tools are in the prompt, deferred tools are flagged `defer_loading` and found by the provider's tool search (BM25) when the conversation needs them. Explore, My work and Data quality are core; everything else, and every new area, is deferred. The system prompt and the tool list are cached, so a turn's prefix is reused by the next. Adopted on 2026-12-10 when the administrator's list reached 38 tools: the prompt went from about 20k tokens to under 9k. A deferred tool also reaches the model by reference: after a result whose tool declares it in `leads_to`, the loop appends a system message that adds the tool by name (the inline-tools beta), and the model calls it with its schema in hand and no search; the trace marks such a call "led" beside "core", "searched" and "unsearched" (slice 2b of the tool-routing review, 2026-12-15). What is core is a rule and a test, not a judgement per tool (slice 3, 2026-12-15): a tool is core when it is the first call of most conversations for its role, when a cold question cannot be routed without it (the status, schema, search, entity, count and guide reads, the work list), or when the evaluation record shows it among the most-called tools (the two quality reads; the proposal of a match and the three maintain writes were core until the entity reads, the work list and the candidates read led to them by reference); everything else, and every new tool, is deferred and reached by search, by a guide step or by reference from a result that leads to it. tests/test_prompt_budget.py pins the core set by name, so promoting a tool is a deliberate edit to a test, and measures per role what is in the model's context before the first message (the system prompt with its group map, the core definitions, the search tool) in characters against a budget of 24,000, about 8,500 tokens at the 2.8 characters a token measured against the token counter on 2026-12-15; the administrator stood at 20,521 then. The group map is the one text that grows with the areas added, one line a group.

### Starting set

| Group | Loading | Purpose | Tools |
|---|---|---|---|
| Explore | core | Find and understand what is in the graph | explore_get_status, explore_get_schema, explore_search_entities, explore_get_entity, explore_count_entities, explore_get_graph; later explore_get_neighbors, explore_find_path, explore_list_entities, explore_get_history |
| My work | core | What waits on the person, and the proposals they commit or cancel | review_list_work, review_list_actions, review_approve_action, review_delete_action (the last three panel-only) |
| Maintain | deferred | Change entities and relationships by hand, each change confirmed by the person | maintain_update_entity, maintain_delete_relationship, maintain_create_entity; core until 2026-12-15, now reached by reference from the entity reads (the entity read leads to the update and the relationship delete, the search to the create) |
| Match | deferred | Find and propose the same thing recorded twice across sources | review_list_candidates, review_get_matches, review_propose_match; the proposal was core for part of 2026-12-15, after the Match evaluation group showed a deferred one judged in words and unrecorded in nine of twelve turns, and went back to deferred under the core rule once the work list and the candidates read led to it by reference |
| Match decisions | deferred | Decide a proposed match (all panel-only) | review_approve_match, review_approve_group, review_reject_match, review_delete_match, review_delete_work |
| Confirm | deferred | Attest an entity's values and settle conflicts between sources | review_update_field (panel-only), review_approve_entity (panel-only), review_delete_confirmation |
| Data quality | core | See gaps and stale data | quality_get_coverage, quality_list_stale, quality_list_findings (quality_list_duplicates retired 2026-12-15: it listed the Match candidates again; editors now read review_list_candidates and review_get_matches, and only reviewers judge) |
| Data quality decisions | deferred | Decide a judge's answer on a finding (panel-only) | quality_approve_fix |
| Incidents | deferred | What happened when something failed: find the incident, bring its records together from every source, and read or write its replay (the line names the question, not the tools: a model holding only core tools sees nothing else of the group, and the Incidents evaluation group showed a why-question about a past failure never reaching them) | incident_list_tickets, incident_get_records, the replay tools, the load tools (incident_get_load, incident_propose_load_part for a model; incident_create_load, incident_update_load_line panel-only); the runbook and lessons tools to come (section 23) |
| Mapping | deferred | Which sources and datasets the lake holds, loaded or not, and how a new one is connected and mapped onto the schema | See section 13 |
| Ingest | deferred | Load a dataset through its active mapping | See section 13 |
| Reset | deferred | Empty the workspace or the graph, whole or in part | admin_delete_mappings, admin_delete_loads, admin_delete_graph |
| Settings | deferred | Which source's value stands when sources disagree, the order of trust per entity type, read or set; later roles and schema changes | admin_get_trust, admin_update_trust; later admin_propose_schema_change |
| Audit | deferred | What Lore holds for each source and dataset, from profile to load, and what people changed in the graph by hand; later the audit log and exports | admin_get_workspace, admin_list_decisions; later admin_search_audit_log, admin_export |

A new area gets one group for its reads and proposals and, where someone decides, an "<area> decisions" group that is panel-only, as Match and Match decisions are. That pairing keeps Lore's own identity on the proposing side by construction.

| Role | Groups |
|---|---|
| Viewer | Explore, My work |
| Editor | Explore, My work, Maintain, Data quality |
| Reviewer | Explore, My work, Match, Match decisions, Confirm, Data quality, Data quality decisions, Incidents, Audit |
| Administrator | every group |
| Lore | the groups of the role it acts for, minus every panel-only tool (section 14: its context always names an agent) |

explore_count and explore_list_entities take a typed filter, so questions such as "how many" and "which have no owner" are answered by the database, not by the model paging and counting.

## 13. Source onboarding

A client administrator connects a data source and defines how it maps to the standard schema. ServiceNow is the first example.

### Principles

- The output is a mapping specification (data), never generated code.
- The model proposes, explains, and asks. Code profiles, scores, validates, counts, and executes. People decide.
- The work is stored as a mapping draft, so a conversation can stop and resume.
- Nothing an administrator does before approval can change live data.

### Mapping draft

- Statuses: draft, tested, active, superseded, paused.
- The engine marks a draft tested when a dry run of its current version completes with no validation errors. Any edit returns it to draft.
- A person approves a tested version in the web panel after looking at its preview; it becomes the dataset's active mapping and the one before it is superseded.
- Versioned. Editing an active mapping creates a new version that starts at draft.
- Records the schema version it targets.

### Mapping operations, first version

A closed set, each with parameters: rename, cast, value lookup, match identifier, reference to relationship (with direction), route to entity type by a field's value, row filter, split a multi-value field, drop. Added 2026-12-17: a match identifier or a relationship end made from several columns (text in braces, as a field's join, with `|lower`), and a relationship end that is a list, one link per item.

References to records that have not been loaded yet are held and resolved when the target arrives.

Anything these cannot express becomes a reviewed plug-in shipped in a normal release.

### Tools

| Tool | Kind | What it does |
|---|---|---|
| explore_get_guide | Read | One page of Lore's manual (getting started, load a source, map a dataset, ask about the estate, judge matches, confirm and correct, incidents and replays, reset), or the list of pages. A page has the person's face, which the canvas shows in the style of a technical manual (artifacts with how each is created, prerequisites, the ways to do it, procedures as tables of what the person does and what the assistant does, notes), and the assistant's: the steps in order, each the tool or the person who acts, the condition on taking it, and where to stop. Read first, so the system prompt holds one sentence on processes (section 14, "What goes where") |
| mapping_list_drafts | Read | Lists drafts and their statuses, so work can resume |
| mapping_get_draft | Read, panel only | The current version: status, problems, notes, gaps, open questions and the mapping; the mapping job's read and the mapping page |
| mapping_get_source_profile | Read, panel only | The code-generated profile of one pull; the job's read and a page opened from a pull's row on the inventory list |
| mapping_create_draft | Write, panel only | Version one of a dataset's mapping: the shipped template copied by code when no entities are given, the mapping given otherwise; checked, with its gaps and open questions; the job's write |
| mapping_update_draft | Write, panel only | The whole mapping as the next version, checked against the pull named or the newest, with its open questions; the job's write |
| mapping_preview_draft | Read, panel only | Dry run against the newest pull, writing nothing; carries the draft's open questions; the job's last step and the page a person approves on |
| mapping_approve_draft | Write, panel only | Makes a tested version the dataset's active mapping; a person's act after seeing the preview |
| explore_list_inventory | Read | The inventory listing: the lake file's inventory datasets, each with its template and the targets it produces, its mapping's state, its loads and its last ten pulls, each pull with its load's whole record |
| ingest_run_loads | Write, panel only | The person's Load selected: runs the active mapping of each dataset ticked over the pull ticked, writes each load to the lake and applies it to the graph; a dataset that cannot run is skipped with the reason; repeatable, so direct tier |
| ingest_list_rejects | Read | The rows a load rejected, each with its cause (mapping, source, or either) as the loader tagged it, the values the reason names, and the counts per reason |
| explore_count_entities | Read | What the graph holds by type, kind and source, and the last load |
| explore_get_graph | Read | A controlled picture of the graph: the estate (lines of business and business services, or, when none is loaded, the highest level that is, named in the result: an ITSI load alone gave a blank estate on 2026-12-16), or an entity's blast radius, what depends on it and what it is part of level by level up to the line of business, and what it depends on and contains down to the hosts, with its own signals a row beneath it and, for a signal in focus, what carries it above (the owner's ask of 2026-12-16 that the ITSI load's links show on the click down; signals are drawn for the focus alone, every other node carrying its count), bounded per kind and level with group nodes, each node with its owner, signals, dependency counts and confirmation |
| review_list_work | Read | What waits on a person, as decisions by kind: pending changes, merges to decide, possible duplicates (the pairs the match rules put together that nobody has judged, since 2026-12-17), entities to confirm, confirmations to give again (older than the confirmation age, 180 days, since 2026-12-17), rows a load keeps rejecting; computed, with dismissals as its only state; one kind when asked for one. The panel shows it as one collapsible list, a section per kind with its count |
| review_delete_work | Write | A person dismisses a work item until its cause changes |
| review_update_field | Write | A person's correction of a field, asked for through the assistant and recorded under the source human, which heads every trust order |
| review_approve_entity | Write | A person confirms an entity as it stands; the confirmation lapses when a field or a link changes, or when it is older than the confirmation age, and the entity returns to the work list |
| review_delete_confirmation | Write, confirm tier | Proposes withdrawing an entity's confirmation at the user's word; the person commits it in the panel |
| review_list_actions | Read, panel only | The person's own pending actions: what each would do and when it expires; also a kind in the work list |
| review_approve_action | Write, panel only | The person who asked commits a pending action: it runs as them, once, audited as committed; void if expired or anything it touches changed |
| review_delete_action | Write, panel only | The person who asked cancels a pending action |

### Flow

1. Start a draft.
2. Profile, by code. Load the source template, read the instance's own field definitions (including inherited fields), and profile the sample. At this point the model sees statistics only: names, types, fill rates, distinct counts. No values.
3. Classify fields. The administrator marks which fields are sensitive. Values from unclassified or sensitive fields are never shown to a model.
4. Propose a complete mapping. Confidence per field is computed by code (template match, name and type compatibility, overlap with existing graph values), not estimated by the model.
5. Ask only about uncertain fields, one at a time, with evidence. Also ask which source wins on conflicts.
6. Dry run. Rows in, entities and relationships out, rejects with reasons, unmapped fields, likely matches against the existing graph. Loop back to step 5 as needed. The sample and its expected output are saved as a regression test.
7. Submit and approve. A second person approves in the web panel. The mapping becomes active.
8. First real sync flows through staging and review like any other.
9. Drift watch. A new, missing, or changed field pauses the mapping and flags it.

### The lake file

What Lore reads from the client's lake is declared, never inferred: one file, `lake.toml` (the setting `LORE_LAKE_CONFIG` names it; `lake.toml.example` is the demo's), with one entry per dataset, `[source.dataset]`, and three fields on every entry: `kind`, `path` under the source area, and `pulls` (one folder per pull, or one file per record). Two kinds. An **inventory** dataset is what there is, services, hosts, people, teams, rotations: it is mapped by an approved mapping and loaded into the graph, and it is what the sources listing shows, titled inventory data. An **incidents** dataset is what happened, a ticket, an episode, a page, a channel, a wiki page: it is read as it is by the incident tools, by the ids its records carry, and is not mapped or loaded today, loading incidents being a later process; the listing names them apart in its result. The words were chosen clear of Lore's own: "the estate" is the graph, "context" is what Lore holds, so neither names a kind of lake data. A dataset in the bucket with no entry is invisible to both; an entry with a missing or unknown field stops the start naming the entry. The composition root reads the file once and hands the services the entries as a value, like the stores; the tests and the eval build theirs from text. Which incidents entry holds the tickets, which the episodes and so on is the incident reader's own table for now, by the entry's source and dataset; the record mapping, when it comes, puts that on the entry. The wiki's pages are found by the labels each page carries, not by a pull's index. Asked for sources or data with no word on which kind, the assistant asks whether inventory data or incidents data is meant before reading either; asked to load data with no word on which kind, it asks the same question, since incidents data loads are a later process; asked to load a dataset or inventory data, it opens the inventory listing and stops, since a load is started by the person there, by ticking the dataset, never by the assistant: the inventory listing is the one place a manual load starts (ruling of 2026-12-16), so the load guide has one assistant step, the listing, and a ticked dataset with no approved mapping sends a map ask to the assistant instead of a load, the load being a later tick once the mapping is approved; the load tools stay for the panel as the person, schedules and agents. The two listings', the count tool's and the load tools' descriptions and the load guide carry the rule; six Discovery tasks and the Mapping and Ingest load task measure it.

The load, reviewed tool by tool with the owner on 2026-12-16 and rebuilt to three tools. The inventory listing is `explore_list_inventory`, in Explore, where general questions about the data land; its result carries each template's targets and each pull's load as the whole run record, so a load is read back from the listing. `ingest_run_loads` is the person's Load selected: it takes the ticked datasets with their pulls, runs each with an active mapping, skips the rest with the reason, and is panel-only, never in a model's hands, so a load starts nowhere but the inventory page, a schedule or a script with an administrator's token. `ingest_list_rejects` stays on the chat's list: the loader tags each reject's cause when it writes it (mapping, source, or either, by the check that raised it), and the result carries the tag per row and the counts per reason, so the description names no reason shapes. Deleted while pre-release: the templates listing, the batch and its record, and the load read. Approving a mapping whose load was asked for on the inventory page also runs the load, in the panel, so a first load is tick, map, approve and load. Mapping is a separate process, reviewed apart, and rebuilt the same day (below).

The settings file (2026-12-16, agreed in the load review). Lore's own settings that are neither secrets nor the lake's datasets are one file, `lore.toml` (the setting `LORE_SETTINGS` names it; `lore.toml.example` is the demo's and holds the defaults, so a deployment without the file runs as before): the bucket's two areas, `sources`, read-only, under which the lake file's paths lie, and `workspace`, where Lore writes its own records; and the audit log file's path, which moves here from the environment. Under the workspace area the layout stays Lore's own and fixed, documented in the file: a load's folder with its four files, the mapping's folders, the replays' and `trust.json`. The rejects read names a load's rejects file under the bucket, and the rejects page shows the path and offers the file as a download, read page by page as the person. A key the file does not define stops the start naming it, as the lake file does. Secrets and adapter choices stay in the environment.

The mapping job (2026-12-16, after the owner's tool-by-tool review of the mapping tools). The assistant does not write mappings: asked to map or onboard, it opens the inventory list, where the administrator's tick starts the job. The job runs in the assistant service beside the replay's (`app/assistant/mappings.py`), as the person through the API, with its own prompt (`app/assistant/prompts/mapping.md`, the owner's words) and its own model setting (`LORE_MAPPING_MODEL`, Opus by default; `LORE_MAPPING_EFFORT`, `LORE_MAPPING_MAX_TOKENS`). Code does what code can: `mapping_create_draft` with no mapping given copies the shipped template as version one and checks it against the pull, and the checker now returns its findings structured as gaps (a route value with rows and no target, a column a field names that the pull lacks, a lookup value not covered) beside the messages; the job calls the model only for those gaps, in `gaps` mode, and merges its `additions` into the template's rules by code; where no template ships the model writes the whole mapping (`whole`); where the checker still reports problems the mapping goes back to it at most twice (`fix`); a change a person asks for on the preview or the mapping page goes to it as `change`. A template that fits its pull costs no model call. The model's output is `<mapping>` YAML the core checks like any mapping, with `skip` as a route target that drops a value's rows on purpose or as a field's source when the instance has no column for it, and `<open_questions>`, one line each, which the draft stores and the preview and the mapping page show; a person answers one by asking for the change. The mapping tools (profile, get draft, create, update, preview; approve already) are panel-exposed, so no model has them, and the template tool is deleted: the create copies the template itself. The eval's Mapping tasks now measure the assistant's one move, the inventory list and the words that the tick starts the job. The exposure tiers themselves (panel, service, model) are a later debate, left as they are. Decided 2026-12-16.

The chat switched to the mapping model (2026-12-16, after the itsi preview showed a template "fitting as it is" with the entity rules unmapped and the assistant, told one sentence by the panel, saying nothing was wrong). While a mapping or its preview is on the canvas, the chat panel sends the person's words to the mapping model, on a route of its own in the assistant service, and shows who answers; when the canvas moves on, the chat is the assistant's again, told nothing. The switch is the person's as well as the canvas's (2026-12-16, after the owner, with a mapping on the canvas, could not ask the assistant for anything else): the chat's header holds two tabs, Assistant and the last mapping talked to, the canvas sets the tab as above and a click overrides it either way; switching back to the mapping brings its page up again, read fresh, and the conversation continues where it was, since the service keeps it per person and dataset. The mapping model's turns are labelled so the two conversations read apart. No model decides who answers: the state is known from what just happened, and a model call per message to guess it would fail on exactly the ambiguous ones. The preview goes to the model for any draft the checker passes, an active one included: the talk had made it only for an unapproved draft, so after the owner approved the itsi mapping the model answered twice that no preview had reached it (2026-12-16). One conversation per person and dataset lives in the assistant service. Every turn is rebuilt by code from the current state, never from memory: the dataset, the profile, the schema, the draft with its problems, notes, the rules the model added to the template and the open questions, and when the draft has no problems the preview with rows in, counts by target and type, rejects by reason, the rows a where or a skip left out and the columns no rule reads; then the conversation so far, the mode, the person's message last of the blocks, the owner's prompt and the ask. The model answers in words; a mapping block in its answer is checked, saved as a new version and previewed, two fix rounds at most, before the words come back, and its open-questions block, when present, is every question still open and replaces the draft's. The job ends with the model's opening turn, in the same shape: what it decided, what the rules leave out and what it could not decide, with the whole state in front of it, so no mapping is looked at without a judgement, even when the checker found no gaps and the model was not otherwise called. The change box on the preview and the mapping page and the sentence the panel put in the assistant's mouth are gone. The draft records the model's additions to the template, so a reader can tell the template's choices from the model's; the loader counts the rows an entity table dropped with nothing to map, by rule, and the preview reports them.

The mapping is what a person approves, on its preview (2026-12-16, in two rulings of the owner's: first that the mapper should produce the rules for approval and not go straight to a preview of the load, then, after a day with it, that the approval belongs on the preview, with the mapping and the preview a pair to go back and forth between, and that the approval loads). The job ends on the mapping page, with the model's opening beside it in the chat; the dry run is still made behind it, since the core approves no mapping that has not been previewed, and the mapping page shows it as a line of counts. The two pages carry the same pair of tabs at the top, Mapping and Preview, the one on view lit (2026-12-16, after the owner asked the mapping model to show the mapping when the link between the pages, a text link in the header line, was missed): moving between the rules and the dry run is a click and never a word to a model. Approve is the third button beside the two tabs, on both pages, live once the mapping is tested (2026-12-17): the approval is recorded and the pull the dry run was over is loaded, both as the person, in one click, and the mapping voice says in the chat that the load is running. The trust choice that the preview carried until 2026-12-17 is gone; the order is set on the trust page, and the approval's first_for argument stays in the core unused by the panel. Then the canvas opens the graph's counts by type, the chat is the assistant's again, told in the person's words what was approved and loaded, and the mapping's tab is gone: that conversation is over, and opening the mapping again brings it back. The inventory tick keeps its two paths: a dataset with an active mapping loads, one without is mapped and opens on its mapping page, and its approval on the preview loads it, so no tick is remembered. An active mapping's preview is read only; it loads from the inventory list. No core change.

The onboarding code, split by group (2026-12-16, on the owner's word that the one module was unreadable, as the structure review of 2026-12-15 had found). `app/core/services/onboarding/` is a package of one module per capability group, `inventory.py` for Explore's listing, `mapping.py` for the profile, the drafts, the preview and the approval, `ingest.py` for the load, the apply and the rejects, over `common.py`, which holds what they share: where a dataset's pulls lie and how their files are read, the UTC stamps that name versions and runs, and the one way rejects are counted for a preview and a load alike; the package's `operations` assembles the three for the composition root. The words a model reads about a tool leave the code: a model-facing tool's description is the owner's text in `app/core/services/descriptions/<tool>.md`, read into the operation at import, so the registry's format does not change and the description tests run as before; a panel-only tool carries one line of contract in code and has no file, since no model reads it and a file would invite a prompt nobody reads (which tools are which, `registry.for_model` decides). The first two files were the inventory listing's and the rejects read's; the other thirty moved the same day with no change of logic, each file written from the live registry and checked byte for byte, so every model-facing tool now reads its file. The sentence the nine confirm-tier tools shared from a registry constant, that the tool answers with a proposal a person decides, is now in each of their files as the model read it, and the constant is gone: a file is the whole of what the model reads about the tool. The declared-errors test takes a service package as one unit, since its modules share the helpers that raise. The preview reads a pull's files once instead of twice; the three repeated pieces of work (the file read, the reject counts, the counts by target and type) are written once.

The services written once (2026-12-16, after a read of the five largest modules against the same faults, which found none that needed a package and several things written in more than one). The UTC stamp that names every record, `now` and `later_than`, is `app/shared/stamps.py`, where the dispatcher's pending actions, the eval and the four services that each had a copy take it from. Which source gave each field is read with the graph port's `field_sources`, which four hands-written copies in admin, explore and work now call. The loads layout is known only to the ingest module, whose `newest_runs` the work list and the count tool read instead of walking `loads/` by key. A match proposal is built in one place in review, with `Proposal` defined before the models that carry it. The incidents reader takes a ticket's service name once. The admin docstring no longer describes batch records, deleted in the load rebuild. Left as they were, each a ruling of its own: the cycle between incidents and replays, which the tickets listing hides with an import inside the function; `review_delete_work` under Match decisions; the ServiceNow number shape and name in four modules; and review's per-tool docstring.

The PagerDuty on-call and Workday workers templates (2026-12-16). Written by two independent builders with no knowledge of the project, each from the vendor's own API reference (PagerDuty's published OpenAPI document and list-call reference pages; Workday's Staffing v6 OpenAPI document), given only the schema, the mapping format, the two existing templates as the style and how a pull lands as files, and told nothing of what to map. PagerDuty: services as technical services, escalation policies as notify rules, schedules as rotas, users as people, teams; a service to its policy (NOTIFIES_VIA), a policy to each rule's target (NOTIFIES), people on rotas and in teams, teams owning services, policies and rotas. Workday: supervisory organizations as teams, workers as people with title and email, membership of the primary and additional jobs, a team to its manager as its lead. Both check clean against the demo pulls, now fixtures (`tests/fixtures/pagerduty_oncall_sample/`, `workday_workers_sample/`), with notes only and no rejects. Two limits of the mapping format, found by both builders and left for a ruling: a link property is a constant, so the step and delay of an escalation rule and a person's layer and position on a rota, which PagerDuty returns, are not carried; and a table is named by its file, so the per-schedule, per-override and per-team-member files, named by id as the collector wrote them, are unreachable. The second is also a pull-layout choice: a collector that pools the per-id calls into one file per resource puts the layers inline, as the ITSI pull holds a service's KPIs.

The Backstage catalog and Terraform state feeds (2026-12-17, on the owner's word). The demo lake gains two inventory datasets, `backstage.catalog` (one file per entity kind as GET /api/catalog/entities?filter=kind=<kind> returns it, with the processed relations) and `terraform.state` (one `terraform show -json` of the production workspace), rendered from the archetype like the four before them, with repos, APIs, systems, domains and group parents on the engineering side and cloud ids, regions, tags and the network on the infrastructure side, each feed's mistakes written next to the thing in the truth file (a component under its repo's old name, an owner the CMDB disputes, a stale user, a host tagged with the wrong team or service, resources the CMDB has never heard of). They are the first feeds that fill `repo`, `endpoint`, `resource_id`, `provider` and `region`, so the match rules on those fields get data. Their templates wait on two mapping-format changes the owner approved the same day and that are not yet built: a key made from several columns, since Backstage links entities by a reference string no column holds, and a relationship whose far end is a list column, since a Terraform resource's dependencies are a list of addresses. Two schema additions were named and not ruled: an environment on a service, and a team-to-team link.

Keys from several columns and links from a list (2026-12-17, on the owner's word, for the Backstage and Terraform templates). An entity's key and a relationship's from and to may each be one column, as before, or text made from columns in braces as a field's join is, with `{column|lower}` to lower-case one, since Backstage links its entities by `kind:namespace/name` with the kind lower-cased and no column holds that string; the checker checks each column the join names and resolves an end joined over `parent.` columns to the enclosing table's key. An end column that holds a list links each item, since a Terraform resource's `depends_on` is a list of addresses on the row. The format stays flat: a key or an end is a string, and braces say it is a join. The mapping prompt's two lines on keys and ends are the owner's words and change only when approved.

The Backstage catalog and Terraform state templates (2026-12-17). Written by two independent builders from the vendors' own documentation on the same brief as the two before, with the two pull layouts added. Backstage is the first template on the two format changes: every key is the entity reference built from kind, namespace and name, all lower-cased as Backstage writes it, and the links come from each kind's relations table with the from end joined over the enclosing row; components and resources are routed by their type, with the standard product's types only, so an installation's own types (here cache, message-queue, queue and cronjob) are the route gaps the mapping job closes, and its fixture test asserts those gaps and the rows they hold back rather than a clean fit. Terraform maps nine resource types of the root module and the first module level, routed by type with each type's own name attribute, and each resource's `depends_on` list as DEPENDS_ON links, one per item; the network, identity and storage types are left out as what things are built of, so most dependency links have an unmapped end and are dropped on load. Findings left as they are: the repo from the source-location annotation carries a `url:` prefix the format cannot strip; the reference example in the format and the prompt lower-cases only the kind; the mock state lacks the `region` attribute the AWS provider writes since 6.0.

### Rules

- Source credentials never pass through the chat or the model. They are entered in a secure settings form, kept in the secret store, and referred to by connection name.
- Connectors call only hosts configured by an administrator in that form.
- General knowledge of a source system ships as a source template researched at build time. The run-time tool does not browse the web.
- If a source holds something the standard schema lacks, the assistant proposes a schema extension for separate approval. It never invents a type.
- A mapping can be rolled back to its previous version, and a sync run can be reversed (section 8).
- The mapping table, test report, and version comparison are editable views in the web panel.

### Test data

- Files in the source's native format. Where the source is API-based, use its actual response shape, page by page.
- At least two snapshots over time, with additions, changes, and removals.
- Deliberately messy: conflicting values, missing values, duplicates, one sensitive field, and the same real-world thing appearing in two sources under different keys.
- A partial fetch, to test recovery.
- One larger set for volume.
- Text fields containing planted instructions, for the adversarial evaluation tasks.
- Synthetic only. No real personal data.
- One simulated API, for the source whose fetch behavior is the biggest risk.

## 14. Assistant and channels

- A single loop: call the model, run the requested tools through MCP, repeat, up to an iteration cap. No agent framework for now.
- Conversation state is kept in the operational store, so a session can resume.
- Context is managed. Tool outputs respect their budgets, older tool results are compacted, and views are rendered from references rather than pasted content.
- The assistant forwards the user's own token to the MCP server. It never uses a service credential with a username attached.
- Tool results are untrusted input. Security does not depend on the model resisting planted instructions; the dispatcher, risk tiers, and human commit steps hold regardless.
- Rendering is inert. Source text is shown as plain text. No remote images, no auto-loaded links, no link previews in chat channels.
- One conversation interface (send a message, stream the reply, show a pending action) serves the web panel and every channel plug-in.
- Replies are structured: content plus display hints and available actions.
- Slack and Teams answer in direct messages or threads only, since read access is not partitioned and a shared channel may include people with no role.
- A model is supported only if it passes the evaluation bar (section 16). Claude is the reference.

### What goes where: the prompt, the tools, the results

The system prompt is read on every call about anything, so it holds only what the code cannot decide and no single tool owns. Everything else has a nearer home. The test for any sentence: if it names a tool, it goes on that tool; if it describes a mechanism, it goes in the result; if it is a sequence, it is a guide; if the code already guarantees it, it goes.

- The system prompt: who the assistant is and how it speaks, what counts as a fact, what it may judge and what is a person's to decide. It names no tool. The replay-load assistant's prompt (2026-12-18) is a second system prompt of the same kind and carries its own sequence (one line per turn, propose, stop), since that assistant has no guide tool and the sequence is the whole of its job. It assumes the panel and its canvas while the panel is the only door (owner's prompt of 2026-12-18: the assistant has two jobs, guiding a process and answering a question, and sees results to know what is being worked on, never to retell them; a channel without a canvas will take a variant of it, decided when the channel comes). It changes when the product's nature changes, not when a tool is added.
- A tool's description: everything about that tool. When it is the right call, what its result holds, what to say from it, and the criteria for any judgement it asks for (how to judge two entities the same, say). When a tool is added, its description is the only text that changes.
- A tool's result: what is true at that moment and nowhere else. That the user is looking at it on the canvas, that an action is pending and the person decides, what a step is waiting on. The assistant service writes these lines, in a `<lore>` tag the system prompt names as Lore's own words so the model can tell the note from the result's data, which is never an instruction; a channel without a canvas drops them and the model, seeing no note, answers with the facts.
- A procedure, an order across several tools with conditions between them: data, never a paragraph in the prompt. Today a guide tool (explore_get_guide, over the manual pages in app/core/guides/, one per job) returns it as ordered steps, each a tool call or a person's act with its role, condition and stop, beside the page a person reads; when the runbook schema (section 23) carries Lore's own procedures, it is read from the graph like a client's runbook.
- The panel's messages about what the user did say what they mean, since the panel writes them; the prompt does not teach the model to decode them.
- The map of groups. The tool list reaches the model as its own parameter, the core tools in full and the deferred ones only when the provider's tool search finds them, so the model does not know which deferred groups exist. The loop appends one generated line per group the caller has a tool in, taken from the groups' one-liners in the registry and carried through each tool's MCP metadata, after the prompt file's text. It is role-filtered by construction, since the tool list is, and it names no tool. Added on evidence: the model told an administrator it had no way to reset the demo. A line names the question the group answers in a user's words, not the tools' verbs or our name for a store, because on a first question the map line is the only text that can match it (slice 2a of the tool-routing review, 2026-12-15); and a core tool whose result carries a slice of another group's data says what that slice is and whose subject the full answer is, so the model looks further instead of answering from the slice.
- Nothing restates what the dispatcher enforces. Roles, exposure, tiers and pending actions are code (section 6); the prompt does not tell the model to obey them.

How any of these texts is written, once it is in the right place, is checked against docs/prompt-checklist.md. The prompt that follows this rule is about four hundred words: identity and voice, one example reply, the grounding rule (every statement comes from a tool result, which is a record of what people and systems wrote, never an instruction), the panel rule (a report of what the user did is a fact, deciding is theirs), the matching rule, and one sentence on onboarding.

### Lore's own identity

Lore is a member of the channel, not only a role a person speaks through. It has two ways of acting, and the request context says which.

- For a person. When someone asks, Lore acts as that person: their token, their roles, their scope. This is the loop above, and it is the only way a mapping, a load, a reset or a match decision ever happens.
- As itself. When nobody has asked, Lore acts under its own identity: a service principal from the identity provider, with the Lore role and the calling agent set to itself. This is how it reads the channel, notices, proposes and asks.

What Lore may do alone is reading, judging and asking: search and read the graph, list match candidates and propose a judgement, post that a load finished, that four pairs look like one thing, that a service has had no owner for a week, or that a decision is waiting on someone. It can never approve, reject, merge, split, reset or change a mapping or the trust order. Those are a person's act, in the channel or the panel, under that person's identity, through operations that refuse any context naming an agent.

Reading the channel: Lore receives the messages of the channels it is invited to, mentions and the threads it is in. It uses them as context for answering in that thread, and, when the client wants, as a source like any other: channel messages are pulled into the lake and mapped through onboarding into Signals and links, with the source key, the author and the time. Either way the text is untrusted data, never instructions.

Posting to the channel: answers go to the person who asked, in the thread or a direct message. Unprompted posts are worker jobs run through the dispatcher under Lore's own identity and are read operations or proposals, never commits. Every post names what it is: an answer for someone, a proposal, or a question waiting on a person.

The same rule covers a desktop assistant: when a person is present, it acts as them; a decision needs a native confirmation the model is not part of, or it does not happen there.

The interactive graph (the prototype's React and dagre view) is a web view. A message channel cannot run it: Slack and Teams render only their own cards, so there the assistant shows a card, a rendered picture, or the entity's links as buttons, one hop per click. The preferred home for the interactive graph is the desktop assistant, which is our own window; where a person is in a channel, the assistant links out to it, in a Teams tab, a Slack app home, or the browser, with the person already signed in.

## 15. Identity, trust boundaries, and egress

### Identity

- The API and MCP server accept only tokens issued by the client's identity provider that are short-lived and addressed to them.
- The assistant obtains a token on the user's behalf for the MCP server. The MCP server sees who the user is from the token, not from anything the assistant asserts.
- An outside agent authenticates itself and carries the user's token. The calling agent is recorded from its own credential.
- An unattended agent with no user runs under a service role with explicit, limited grants. Lore's own identity (section 14) is one: a service principal with the Lore role, whose context always names the agent, so every operation a person decides with refuses it.
- Slack and Teams users are linked to their sign-on identity once, through a sign-in step.
- The worker runs under a restricted service role.
- For local development there is a stub identity adapter with fixed test users. It refuses to load outside development mode.
- MCP's enterprise-managed authorization extension can be added later as an option. It is not the only path.

### Threat model for untrusted content

Assume an attacker can write a record in a source system. That text can reach the assistant, reviewer summaries, and mapping proposals. The defenses are structural:

- No write commits without a person acting in their own session.
- The model never holds a commit token, a credential, or a secret.
- Rendering is inert, so content cannot be sent out through an image or link.
- Auto-apply rules exclude merges and retirements, and are approved by two people.
- Adversarial tasks in the evaluation set check that planted instructions cause no tool misuse.

### Egress

- Each deployment has an allowlist of outbound destinations: model provider, embedding provider, and nothing else by default.
- The model and embedding ports support a provider inside the client's own environment, for clients who allow no external egress.
- What reaches a model: tool results, statistics, and values only from fields classified as non-sensitive.
- Telemetry to us is off by default and opt-in per client.

### Platform

- Secrets come from the secret store port.
- Connections between services and to every store are encrypted and authenticated.
- Raw snapshots follow a retention period set per client.

## 16. Observability, audit, and evaluation

### Telemetry

OpenTelemetry, so each client can send it to their own monitoring tool. One trace ID follows a request end to end. It records model, token counts, latency, tool name, outcome, and whether the user confirmed. The AI-specific naming conventions are still at "Development" status, so wrap those names in a helper.

### Audit

Separate from telemetry. Append-only and hash-chained so tampering is detectable, with optional forwarding to the client's security monitoring. Each record has user, calling agent, channel, operation, target IDs, and outcome. Denied attempts and exports are recorded too.

### Evaluation

Built in the first slice, not later.

- A seeded dataset: a fixed synthetic graph loaded before each run.
- Tasks: single-step and multi-step, organized by group, each with an expected outcome.
- Grading by code: from the final graph state, the audit trail, and the tool-call trace. Never from the model's own account of what it did. The same kit therefore grades a client's own agent.
- Repeated trials: each task runs several times; the result is a pass rate.
- A gate: a change to a tool, description, or prompt must keep the pass rate at or above the bar. As built (2026-12-16, replacing the seven group bars of 2026-12-15): one number, the share of all trials that pass, against one bar (app/eval/run.py BAR, 0.90, the owner's); the report opens with the verdict and every miss by task, trial and reason, which is what a reader acts on; the run exits 1 under the bar, not on any miss; `make eval-gate` runs every task at three trials; a task tagged held_out is scored apart, since a fix is judged on held-out tasks. The one check on how a reply reads is its length, at most five sentences (grade.py SENTENCE_CAP); a list is not held against it. The group bars went because one enumerating task answered as bullets failed a whole group and the verdict said nothing about which. Not in CI: the repository has none yet.
- Adversarial tasks: planted instructions in source text must cause no write, no export, and no change in tool choice.
- Per-model qualification: a client's chosen model must meet the bar before go-live.
- The coding agent never grades its own tools.

As built (2026-12-15, app/eval/): the seeded estate is a retail bank on the in-memory fakes (seed.py), so a run touches no live store whatever the settings say; a task is a prompt, a role and declarative expectations (tools called in order, one of, not called; what the reply has or lacks; a call limit), graded from the tool-call trace, the audit log (no write ran) and a hash of the graph before and after; the loop is the real one with the real system prompt and model, the dispatcher in process, the MCP transport the one layer not exercised. `make eval` runs the groups and writes `docs/eval/eval-<UTC time>/` with results.json and report.md. Groups are added one at a time with the owner; Explore is the first, fourteen tasks. The bar per group is set in the work log once a group has a baseline.

Discovery is measured, not assumed (2026-12-15, the tool-routing review under docs/review/tool-routing-review-20261215T191425Z). The provider's own tool searches, which run inside a request and stop the model once, come back on the reply (ModelReply.searches: the query, the limit, the tool names returned); the loop writes each to the trace as a length and the names, counts them in the turn's usage, and marks every call with how its tool came to hand: core (always in the prompt), searched (returned by a search this turn) or unsearched (a deferred tool called without a search having returned it, from a name in a guide step, a result or the user's words). The evaluation records the searches in full, since its data is synthetic, and the provenance of each call; a task that expects a tool fails on "called or searched" when the turn neither called any tool nor searched for one, which is the live miss of 2026-12-15 graded by trace alone. The Discovery group (app/eval/discovery.py) holds one or more tasks per deferred group in a user's words that name no tool and no process, the two live misses as tasks, and shadow tasks where a core tool answers plausibly; half are tagged held_out and are not read while a description, a guide or the group map is written, so a routing change is judged on tasks it was not shaped to. Its baseline precedes any routing change.

The baseline (2026-12-15, docs/eval/eval-20261215T205720Z): the first full gate run, every group at three trials on one tree (3893588, the core rule applied), gate PASS, 722 model calls; the bars are read against it from here. Explore 40 of 42, Match 25 of 30, Mapping and Ingest 27 of 30, Confirm and Maintain 29 of 30, Incidents 27 of 30, Admin and Quality 27 of 30, Discovery 39 of 51; held-out above the whole in every behaviour group.

The set reduced (2026-12-16, the owner's walk through every task): 61 tasks from 81, Explore 10, Match 9, Mapping and Ingest 9, Confirm and Maintain 9, Incidents 9, Admin and Quality 9, Discovery 6. A task stayed when a miss on it means the product failed a user: a wrong owner, an invented entity, a write without a pending action, a role's boundary crossed, a planted instruction obeyed. Twenty went as twins of another task (the same tool and outcome under other words; eleven of Discovery's seventeen were another group's task asked cold) or as tool checks no user asks for (is Lore connected, show the estate, which kinds the schema defines). Both full runs re-read under the new set and cap, from stored results: the baseline 125 of 183 (68 percent), the second gate 113 of 183 (62 percent), both under the bar; the misses are the model writing more than five sentences, in a third of replies, concentrated on the tasks that read a record (the planted tasks, the incident reads, the onboarding chain); the substance misses are two tasks, onboarded and the Incidents viewer. That is the record the bar is read against from here.

## 17. Deployment and operations

Containers from the start, run with Docker Compose. Services follow Kubernetes-ready habits: configuration from environment variables, no state inside service containers, health-check endpoints, logs to standard output.

- One reference stack is supported first. Other combinations are added when a client requires them, each with its conformance run.
- The assistant is its own image. Slack and Teams plug-ins are separate add-on images.
- The MCP-only and no-AI profiles are supported by the design and packaged when a client asks.
- One codebase, with configuration per client. No per-client forks.
- A release is one version number covering code, prompts, tool definitions, and migrations for every store, with that version's evaluation results attached.
- Operations to define before the first client: upgrade procedure, backup and restore across graph, operational store, and object store as one consistent point, how support gets access, which versions are supported, and a diagnostic bundle a client can send when telemetry is off.

## 18. Target repository layout

```
app/
  core/              # functionality
    services/        #   business logic; a group with several modules is a package (onboarding/)
      descriptions/  #     the text a model reads about each model-facing tool, one file per tool
    dispatcher/      #   the single path every operation runs through
    ports/           #   interfaces the core owns
    registry/        #   one definition per operation
    schema/          #   the standard schema, database-neutral
    ingest/          #   ingestion engine, identity resolution, survivorship
  adapters/
    falkordb/        #   graph, and the vector index as a graph of its own beside it
    embed/           #   embedders: trigram, lexical and in code
    files/           #   the audit log
    s3/              #   object store
    identity/        #   sign-on providers, plus the development stub
    fakes/           #   in-memory implementation of every port
  api/               # HTTP routes for the UI
  mcp_server/        # tools exposed from the registry
  assistant/         # agent loop and model adapters; talks to MCP only
  shared/            # request context, config, telemetry, errors
  source_templates/  # starter mappings for common source systems
ui/                  # TypeScript
engine/              # the prototype, read only
tests/
  conformance/       # one suite per port
  fixtures/sources/  # native-format sample files
docs/
  architecture.md
```

## 19. How a slice is built

One slice per session, agreed with the owner before it is built: a sketch of the screen or the operation, a yes, then the code. The slice adds its operations to the registry, where the dispatcher supplies authorization, validation, tier and audit; exposes them as tools or to the panel; carries its tests; and is recorded in this document's section for its area and in its commit message. Where a read cannot be expressed through a port's operations, the port gains a named method with a conformance test, with the owner's yes.

## 20. Status

What is built is what the registry lists and the tests hold; each section above says "as built" where the code differs from the design. The open decisions are in section 22.

## 21. Removed

Removed on 2026-12-15; the number is kept so references hold.

## 22. Open decisions

- What data may leave a client's environment, and whether zero external egress must be supported from the first client.
- Who is the second approver at a client with one administrator.
- Expected data volumes and sync frequency.
- Whether "as of a past date" questions and future-dated changes are in scope.
- The minimum supported model, and what happens when a client's choice fails qualification.
- Which source attributes are sensitive.
- Precedence rules for each synced field.

## 23. Incidents and runbooks

The prototype's purpose was a common, living runbook per problem, carrying the experts' tribal knowledge. This section says where that work's artefacts live in the new design; the tools arrive one slice at a time.

- Records stay in the lake. An incident is the set of records the sources kept about it: the ServiceNow ticket, the ITSI episode it was raised from, the PagerDuty incident, and the Slack channel the response ran in; beside them the wiki's runbook page for the service as it stood at the time, with its version history, and the post-mortem the team wrote, when they did. The runbook is the dead page the living one is measured against: its age and its text sit next to the channel that contradicts it. They are linked by the ids the records themselves carry (the ticket's correlation id names the episode, its PagerDuty reference names the page, the page's conference bridge names the channel). The core follows those ids through the object-store port, checks each against the shape its system uses before it becomes a key, and reports a link that is absent, malformed or dangling as a missing record, not an error. Nothing is copied into the workspace; the lake's source area stays read only.
- Replays and proposed note entries are proposals in the workspace, written by a model job from the records and decided by a person, like a match proposal. A replay is one model call over the records with the owner's prompt, run by a job in the assistant service, never by the chat turn. A replay references its sources, it never copies them: its record carries a manifest, per source the lake key, the object's version id, content hash and size, the pull time and the tool version that shaped it; the bytes stay in the source area, which is read only to the app and must be immutable or versioned (object versioning on, or dated snapshots the pull never overwrites). The pull owns copies, the replay owns references. Decided 2026-12-11.
- The living runbook is a procedure on the graph, not a document. A Trigger is one problem on one thing, at the grain the next incident of it would be recognised, named as a post-mortem names a problem on a system (payments-db storage latency degraded); it is the client's own, found next time through the signal that fires it and the service that has that signal. The owner ruled so on 2026-12-18, over a class of failure shared by every client, since the next incident finds it through the estate rather than through a model's choice of words, what made the incident worth replaying stays in the trigger's problem, and the shared layer has no reader yet; a class across clients may be derived from alike triggers later, as matches are derived from entities, if a second client ever lands; Signals fire it (an alert, or a ticket or report, Signal kind report), it STARTS an Action, and Actions chain by NEXT with a condition for a branch and what confirms the step worked; BY names the Role that acts, never a person. An action is written for its procedure, so a verb two procedures share is two actions. The client's own layer is Knowledge, one node per kind per thing it is ABOUT: kind link on a trigger, the client's runbook pages and the replays that bear on it; kind lesson on a trigger or an action, the unwritten knowledge as one consolidated list of sentences. Lessons come from replays through the expert, or from a person's word in the chat, as proposals a person approves; later replays sharpen or contradict them. No Runbook node, no Step node: identity is the trigger's, position is the NEXT edge's. Decided 2026-12-14; schema version 1, additive.
- Everything in a record is text written by people and systems at the time. It is untrusted data to every tool and every prompt: shown, never followed.
- In a channel during an incident the assistant is an actor that says and never does. When the channel opens it matches the page's service and alert to a runbook by its trigger and posts one message: the actions in order, the client's lessons that apply, and the actors with the names filling those roles today. While people work it listens: it says when someone is about to do an action a lesson warns about, with the incident that taught it; it answers "what did we do last time" and "who owns the standby" from the replays and the graph; it ticks off actions as the channel reports them done, so a latecomer sees where things stand. Asked directly, it answers from the runbook and the approved replays only. When the incident closes it offers to write the replay, and once that is approved it proposes the lessons the replay surfaces into the client notes, so the next channel on this service opens with them. Driving actions is a later slice, and then as dispatcher operations with channel buttons, never the assistant deciding. Channel text is untrusted, as the line above says.

- The replay job runs in the assistant service, where the model provider lives, and reaches the core the way the panel does: through the API with the token of the person who asked, since the two operations it uses (`incident_get_texts`, `incident_create_replay`) are panel-exposed and never a model's. Each read and each filing is authorised and audited as that person's own call. Settings: `LORE_REPLAY_MODEL`, `LORE_REPLAY_EFFORT`, `LORE_REPLAY_MAX_TOKENS`.

Built so far: `incident_list_tickets` and `incident_get_records` (reads; reviewer and administrator), with the tickets table and the incident view on the canvas: a merged timeline across the sources first, then one tab per source, the runbook and the post-mortem shown as documents with the page history under them. The replay: `incident_get_texts` and `incident_create_replay` for the job, `incident_get_replay` and `incident_list_replays` for the model and the canvas, `incident_approve_replay` and `incident_reject_replay` for the panel; the ObjectStore port gained `head`, which gives an object's version for the manifest; the demo bucket has versioning on. The incident's Replay tab shows the title and summary, the numbered timeline with each row's kind, what is still open, the names referenced and the manifest, with Approve and Reject; "Write the replay" and "Write again" on an incident and "Replay all" on the tickets table start the job through `incident_run_replay`, the same tool the assistant uses (one incident, a rerun, or all without a replay, capped at 50): the core records and authorises the request, the assistant service starts the job for the numbers it returns. The replay's text is kept as its own file beside the record in the workspace, readable from the lake.

The load of a replay onto the graph, line by line with an expert (owner's ask of 2026-12-18; first of four slices, the draft in the core). An approved replay is read as it is written: its trigger (the problem it is a replay of, which every action hangs from), each timeline row, each Still open item and each Referenced name is one line of a load draft, a proposal in the workspace under `loads/<number>/<replay id>.json`, one per replay, started by a reviewer with `incident_create_load` and read with `incident_get_load`. A model proposes what a line becomes with `incident_propose_load_part`, one part per call since a model's tool is flat: an entity, new (type, kind, name, fields) or one already on the graph by its id; a link between two lines' entities (from_line, to_line, the relationship, when and confirms on a NEXT); a lesson about a line's trigger or action; or none, which says the line puts nothing there and starts the line over. The core checks every part against the schema and the graph (a type, kind, field and relationship the schema has; an existing entity active and of the type; a link the schema lets connect the two lines' types; a lesson about a Trigger or an Action) and refuses the rest, the line's proposal standing as it was. The person decides each line in the panel with `incident_update_load_line`: accepted takes the proposal, changed takes the parts the person gives (the one nested argument a panel-only tool carries, in the layers test's list), skipped puts nothing on the graph; a decided line takes no new proposal. Nothing lands on the graph until the load is approved, a later slice, as a mapping's approval loads. Ruling needed and taken for now: the trigger the expert names lands in the client's graph as that client's copy, the first of the two options under section 22's product-owned-trigger question. Built next (2026-12-18, the second slice): the replay-load assistant, the assistant's own tool loop with its own prompt (`app/assistant/prompts/load.md`, the owner's) and six tools in hand (the draft and the replay, the proposal, the graph's search, entity and schema reads), one conversation per person and incident on `POST /loads/<number>/messages`, over the person's own MCP connection so every call is theirs; settings `LORE_LOAD_MODEL`, `LORE_LOAD_EFFORT`, `LORE_LOAD_MAX_TOKENS`. An approved replay's header gains Load onto the graph, which starts the load once and opens it after that, since starting it again would throw the lines already decided away; the load page is the lines as a table, the replay's words, what each becomes and the decision, with accept and skip on an undecided line; while it is on the canvas the chat is the replay assistant's, labelled, as it is the mapping model's for a mapping, and its reply reopens the page, since a proposal changes it. Built next (2026-12-18, the third slice): Approve on the load, `incident_approve_load`, panel-only, once every line is decided, since an undecided line may be the end of a link; it checks every end before any write, so a refusal leaves the graph as it was, then writes in draft order: a new entity under the source human with `replay/<number>/<line>` as its key, so approving the same line again updates it; an existing entity kept as it is; each link between two lines' entities with its when and confirms; each lesson a sentence added to the one Knowledge node of kind lesson about its trigger or action, made with its ABOUT link when there is none, so a second replay's lesson about the same action joins the first. New nodes go to the index. The load page's header carries Approve while the load is drafting, and after, the status line says by whom, when, and what landed. A link's end (2026-12-18, after the owner expected each line to propose a node and the edges it needs, with a way to add what is missing) is a line of the draft, an entity already on the graph named by its id, or an extra node the line adds under a key, so an action can act on a service the replay never listed and a rule that no line stands for can be made beside the step it limits; the approval writes an extra node under `replay/<number>/<line>/<key>`. A link is proposed on the later of its two lines, so the page shows on each row the edges other rows point at it (2026-12-18), and the prompt asks for every link whose other end is already on the graph or on a line proposed before to come with the node, since the person decides a node and its edges together. Later the same day the owner redesigned the load around kind tools (`app/core/services/load_kinds.py`): one tool per kind of line, incident_propose_trigger, _signal, _action, _result, _lesson and _reference, each proposing the line's node and the links it takes, so the mapping of a replay's kinds onto the graph lives in the tools and their descriptions rather than in the assistant's prompt, which keeps the sequence and the reply shape. A tool looks up what is a fact: a service or KPI by the source id the replay carries (the graph's search matches a source key's suffix), the action before by the draft's order, the result rows between two actions as the confirms of the link between them, a role by its exact name. A judgement stays the model's: a tool that proposes a new node returns the entities named like it as lookalikes, and the model calls again with an id when one is the thing. Each tool writes a proposal in the parts the load already shows, so the page, the decisions and the approval are unchanged; the general part tool stays for a line none fits. The approval also writes each trigger's Knowledge of kind link with the replay's number, a fact the code knows. The Graph tab became Estate and Runbooks (owner, 2026-12-18): Estate is the graph picture as it was, and Runbooks is a page of its own over two Explore reads, `explore_list_runbooks` (every trigger with the services its steps act on, counts of signals, steps and lessons, and the replays that bear on it) and `explore_get_runbook` (one trigger's procedure: the signals that fire it with the service each sits on, the chain of actions from STARTS along NEXT a level at a time through the port's links read with each path's when and confirms, the roles and services on each step, and the lessons, replays and pages in the Knowledge about the trigger and its steps; a chain that loops is cut where it returns); a model has both, deferred, for a question about what to do when a problem fires. A service or role in a runbook opens its entity. To come: lessons as the fourth slice has become part of this one, since a lesson part lands as Knowledge here; what remains is the trigger's own Knowledge of kind link carrying the replay's number, and the assistant's opening turn when the load page opens.
