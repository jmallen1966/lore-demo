# Reviewer A: security

2026-12-15. Lens A, security. Line numbers are from today's working tree (HEAD f6f4f02; it was committed while this review ran, and the files read match it).

Method: I read every entry point (`app/api/app.py`, `app/mcp_server/*`, `app/assistant/service.py`, `web.py`, `replays.py`, `mcp_tools.py`, `loop.py`), the dispatcher, the registry, `wiring.py`, `shared/config.py` and `context.py`, the identity, audit, object-store and FalkorDB adapters, `pending.py`, `replays.py`, the review and work services where they decide, `deploy/box/*`, `.env.example` and the panel's sign-in and api client. I listed all 57 operations with their exposure, kind, tier and roles from the live registry object. I ran four small checks against fakes in the scratchpad (findings 1, 2, 3), plus `make test-app`.

**Disclosure.** One of my checks imported `app.assistant.service` without pinning the environment. `app/shared/config.py:10-22` loads the repo's `.env`, so it used the Claude provider and the MCP server that was running. It made one real model turn as `dev-admin`. The audit log shows that turn ran two `explore_search_entities` reads over MCP (15:55:02Z) and nothing else, so nothing was written. I re-ran the check with the environment pinned to fakes. That `.env` auto-load is a hazard in itself; see "Outside my lens".

## Findings, most important first

### 1. The assistant service has no authentication, and a conversation belongs to whoever names it
**Exploitable. structural (small). certain (ran).**
- `app/assistant/service.py:143-147`: `send` takes any `X-Lore-Token`, an empty one included, and runs the model.
- `service.py:56-58`: one `InMemoryConversationStore` serves every caller.
- `conversation.py:22-26`: that store is keyed by `conversation_id` alone.
- `loop.py:53`: the whole history is loaded and sent to the model, whoever is asking.

I ran this with fakes: `dev-admin` posted to conversation `victim`, then a caller with **no token** posted to the same id. The provider was called a second time, with the admin's turns in its history. A real model would summarise that history, which includes tool results read under administrator rights, back to the tokenless caller. A viewer gets the same through their own token.

What the attacker needs is the conversation id:
- The panel makes it a random UUID (`ui/src/Assistant.tsx:41`).
- The service writes it to the log at INFO on every turn: `loop.py:63` logs `conversation=%s`. Anyone who can read the log holds a key to every conversation.

Separately, anyone who reaches the front door can spend the model key with no token at all. Under the box's Entra mode, the assistant *is* the front door (`compose.yaml` publishes only `assistant:8010`).

Alternative:
- `on_list_tools` already holds the verified context (`server.py:18`). Have it add `who.user_id` to the result's `_meta`.
- `Assistants.for_token` reads that value. It refuses with 401 when it is empty, and keys conversations by `(user_id, conversation_id)`.
- Log a short hash of the conversation id, not the id.

About 20 lines in `server.py`, `mcp_tools.py`, `service.py` and `loop.py`. The context is still built only from the verified token; the assistant just learns whose it was.

### 2. Without signing in, anyone can stop the core from restarting, and the audit log records argument values
**Exploitable. mechanical. certain (ran).**
- `app/core/dispatcher/__init__.py:34-38`: `targets = _target_ids(arguments)` runs before the context is verified, over arguments nothing has validated yet.
- `__init__.py:102-110`: every `*_id` or `*_ids` key's value is written into the record, at any length, under any key name.
- `app/adapters/files/audit.py:58-66`: on open, `_last_hash` reads only the last 64 KiB and `json.loads` the last line.

I ran it: `context_for('')` plus `explore_get_entity` with `{"entity_id": "A"*100000}` produced an `invalid_context` record of 100 KB. Reopening `FileAuditSink` on that file then raised `JSONDecodeError`. `wiring.py:92` builds the sink when the module is imported, so after this one request neither `app.api` nor `app.mcp_server` can start until someone edits the audit file by hand.

Who can send that request:
- Anyone who reaches the API with no token.
- Anyone who reaches the front door, since `app/assistant/web.py:32-38` forwards `/lore-ui/ops/*` to the API as it is.
- FastAPI sets no limit on body size.

The same path breaks rule 5: arbitrary request values, under any key ending `_id`, land in the audit log.

Alternative:
- Record target ids only after validation, taken from `inp.model_dump()`.
- Cap each id (for example 128 characters) and the count (for example 50).
- On `unknown`, `invalid_context`, `denied` and `invalid`, record a count of ids, not the ids.
- Make `_last_hash` tolerant: scan back to the last complete line, and fail loudly with the line number rather than refusing to start.

About 15 lines in 2 files, plus a test with a 100 KB id.

### 3. The tamper-evident audit chain breaks in normal operation
**Rule violation (integrity); breaks every day. mechanical. certain (ran).**
- `wiring.py:85-92`: every process that imports `wiring` opens its own `FileAuditSink` on the same `LORE_AUDIT_PATH`.
- `deploy/box/core-start.sh:5-6` and the `mcp-serve`/`api-serve` make targets run the MCP server and the API as two processes.
- Each process keeps its own `_last` (`audit.py:26,37`).

I ran it: two sinks on one file, appends A, B, A, and `verify` reports the break at line 2. Any record written through the other door breaks the chain, so a real break is indistinguishable from routine use. The lock is per process, so large lines from two writers can also interleave.

Alternative: either one file per process (`audit-mcp.jsonl`, `audit-api.jsonl`, each chained on its own; `verify` walks each), or an `fcntl.flock` around "re-read the last hash, append". The first is simpler and portable. About 10 lines.

### 4. A planted instruction can make the model do some things a person never confirms
**Exploitable via prompt injection; no tool-call attack was run. ruling. likely.**
- Architecture section 14 (`docs/architecture.md:474`) says: "Security does not depend on the model resisting planted instructions; the dispatcher, risk tiers, and human commit steps hold regardless."
- `incident_get_records` hands chat, ticket and paging text to the model, and an outsider can author that text (a Slack message, a ticket comment).

These writes are model-exposed and **direct**:

| Tool | Where | Who | What a planted line can do |
|---|---|---|---|
| `review_delete_confirmation` | `work.py:449` | reviewer | Withdraws a person's attestation; the entity returns to the work list |
| `admin_update_trust` | `trust.py:136` | admin | Changes which source wins every field at every later load |
| `ingest_run_load`, `ingest_run_batch` | `onboarding.py:941,965` | admin | Graph writes including retirements |
| `incident_run_replay` | `replays.py:402` | reviewer | Up to 50 Opus jobs per call at up to 64,000 tokens each. Eight iterations is about 400 per turn, and each call starts its own pool (`assistant/replays.py:99-123`), so concurrency has no bound across calls |

Their descriptions say "only when the user asks". That is a control that depends on the model complying, which section 14 says security does not do.

Alternative, for the owner:
- Move `review_delete_confirmation` and `admin_update_trust` to `confirm`. Both undo or override a person's decision, which is not "low-stakes" in the section 9 table. That is one field each, and the pending machinery already exists.
- Decide `ingest_run_*` explicitly.
- Give `Jobs` a per-user in-flight cap (for example one job, 50 incidents).
- Add a registry test that lists, by name, every model-exposed direct write, so the next one is a deliberate act.

### 5. Every distinct token value gets its own MCP connection and thread, kept forever
**Exploitable (denial of service). mechanical. likely (mechanism confirmed: an empty token added a second entry).**
`service.py:63-70`: `_by_token` gains one `Assistant`, which means one `MCPTools` thread and one MCP session, for every distinct header value. Garbage tokens count. Nothing is ever evicted or closed.
- The panel renews the Entra token on a timer (`ui/src/App.tsx:30`), so each signed-in user adds a fresh entry per renewal.
- An unauthenticated caller can add thousands.
- The MCP SDK's default cap is 10,000 sessions (`DEFAULT_MAX_SESSIONS`, checked in `.venv`). Past it, every user is refused.

Alternative: with finding 1's user lookup, refuse tokens that resolve to no user before creating anything, and key the cache by user id. Bound the cache (LRU, for example 256) and call `close()` on eviction; `ReplayStarter.close` and `MCPTools.close` already exist. About 15 lines.

### 6. "The person who proposes is never the person who approves" is not enforced
**Rule violation; a reviewer acting alone can exploit it. ruling (rule), mechanical (manifest). certain (read).**

The architecture's rule (`docs/architecture.md:255`) says "Enforced in the core". It is not:
- `review.py:310-316`: `approve_match` never compares `p.judged_by` with `ctx.user_id`. A reviewer asks the assistant to `review_propose_match`, then approves it in the panel.
- `replays.py:316-324`: `_decide` never compares `r.created_by` with the decider.

`incident_create_replay` (`replays.py:241-256`) makes this worse. It is a panel write, so any reviewer can call it with their own token through the API. It takes caller-supplied `text`, `model`, `prompt_sha256` and `manifest` and checks none of them against the lake. A reviewer can file a hand-written "replay" with made-up provenance, then approve it themselves.

Alternative:
- Add a named error `own_proposal` in `approve_match`, `reject_match` and `_decide`; 2 lines each. The demo has one person per role, so the owner decides whether to turn it on now.
- In `create_replay`, `head()` each manifest key and compare `sha256`, `version_id` and `size`, refusing a mismatch. About 10 lines; the port already has `head`.

### 7. "Panel only" is decided by which door a call came through, not by a credential
**Rule violation, not exploitable today. ruling. certain (read).**
- `dispatcher/__init__.py:43` refuses a panel operation when `ctx.calling_agent` is set.
- `mcp_server/identity.py:13` sets it to `"assistant"` for every MCP call.
- `api/app.py:41` never sets it.
- `shared/context.py:17` says the field is "recorded from the agent's own credential". No agent credential exists.

The consequences:
- The assistant service holds the user's raw token (`service.py:63-67`, `assistant/replays.py:39-57`). It calls the panel-only `incident_get_texts` and `incident_create_replay` through the API.
- Those calls are audited as the person acting in channel `web` with no agent, so model-written text is filed as the person's own act.
- Any outside agent given the user's token and the API URL can call every panel operation, `review_approve_action` included.

The code that holds the token is fixed and calls two named operations, so there is no exploit today. But the invariant rests on the assistant service's good behaviour.

Alternative, for the owner: give the replay job its own credential, verified by the `IdentityProvider` and alongside the user's token, from which the API sets `calling_agent="replay-job"`. Or correct the comment and section 5.2 to say that `calling_agent` names the door. A request header alone would break rule 2.

### 8. The identity defaults fail open, and `.env.example` documents the wrong variable
**Exploitable when misconfigured. mechanical + docs. certain (read).**
- `config.py:84-85`: `LORE_ENV` defaults to `"development"`.
- `config.py:158`: `LORE_IDENTITY` defaults to `"stub"`.
- `.env.example:93` documents `LORE_ENVIRONMENT=demo`, which nothing reads, and never mentions `LORE_ENV`.

The stub's guard (`adapters/identity/stub.py:17-19`) fires only when `LORE_ENV` is set to something else. An operator who follows `.env.example` and leaves `LORE_IDENTITY` blank or at its example value runs a deploy where the bearer token `dev-admin` is administrator. Only `deploy/box/lore.env.example:7` gets this right.

Alternative:
- Default `LORE_ENV` to `production`.
- Load the stub only when both `LORE_IDENTITY=stub` and `LORE_ENV=development` are set explicitly.
- Document `LORE_ENV` in `.env.example` and delete `LORE_ENVIRONMENT`.

3 code lines and 2 doc lines.

### 9. A pending action can be committed twice, and commit does not re-check roles
**Exploitable only by the action's owner, against their own action. mechanical. likely.**
- `pending.py:235-246` checks, commits, then saves `committed`. There is no lock and no conditional write in between.
- FastAPI runs sync handlers in a thread pool. Two concurrent `review_approve_action` calls (a double click, or a retry) can both pass `check` and both run, for example two `maintain_create_entity`.
- `dispatcher/__init__.py:69-79` (`commit`) does not re-check `op.allowed_roles` against the committer's current roles, or `action.version == op.version`.

Alternative:
- Per action id, inside one process: a `threading.Lock` dict, then re-read and re-check under the lock.
- Across processes: save `state="committing"` before the commit.
- In `commit`, refuse when roles or version no longer match.

About 10 lines.

### 10. Replay job status needs no token and returns error text
**Low. mechanical. certain (read).**
- `service.py:99-104`: `GET /replays/{job_id}` has no token check.
- `assistant/replays.py:111` stores `str(e)[:200]`. That carries core messages, which include incident numbers, and the provider's error text.

Alternative: require the token, keep the job's owner, and store `type(e).__name__` plus the core's error code only.

### 11. A failing Entra key fetch is retried on every request
**Low (denial of service). mechanical. likely.**
`adapters/identity/entra.py:48`: the `or not self._keys` clause bypasses the 60-second throttle. While Microsoft's key endpoint is failing, every request that carries any `kid` makes a blocking 10-second `urlopen` (`entra.py:58`), unauthenticated.

Alternative: throttle the empty-keys case too, then fall through to `None`. 1 line.

### 12. The front door's own credential is passed on to the API
**Low. mechanical. certain (read).**
`web.py:17` forwards `authorization`. Behind Caddy that header is the basic-auth credential, and the API does not need it: `token_from` reads `X-Lore-Token` when the header is not Bearer.

Alternative: forward `content-type` and `x-lore-token` only.

### 13. Object keys are built from names that are never checked
**Hardening. mechanical. likely.**
Ids and names from arguments go straight into keys, and none of the input models constrain their shape:
- `pending.py:136,145` (`active/{source}/{dataset}`, `pending/{action_id}`)
- `onboarding.py:135,216`
- `review.py:286` (`matches/{proposal_id}`)
- `work.py:177`

Most paths check that the thing exists first, and incidents check ids against `TICKET_ID`, which is good. AWS S3 keeps `..` as literal text, but the box runs RustFS, whose handling of `..` and `//` I did not test.

Alternative: one shared constrained type in `app/shared`, for example `Name = Annotated[str, Field(pattern=r"^[A-Za-z0-9_.-]{1,128}$")]`, used on every id and name field that becomes part of a key. About 15 fields.

### 14. Record text can imitate the replay prompt's own marker
**Low. note.**
`assistant/replays.py:28,64-67` puts the lake records after a fixed marker line. A record that contains that line can pose as structure. The call has no tools and its output is a proposal, so the blast radius is the replay's text only. Leave it to the evaluation set's adversarial tasks.

## What is hardened well

- **One path to every service.** There are three entry points, and each reaches services only through `dispatcher.run`: the API's one route (`api/app.py:38-45`), MCP `on_call_tool` (`server.py:27-33`), and commit through `dispatcher.commit` (`pending.py:243`). A grep for `.handler(` outside the dispatcher finds only the preview call inside `pending.create`, which the dispatcher reaches after authorization. Authorization denies by default (`dispatcher/__init__.py:40`). Denied and invalid attempts are audited, and a failed audit write fails the operation.
- **The request context.** It is built in one place (`wiring.py:108-118`) from `identity.verify(token)`. `client_id` comes from config and roles come from the identity provider. Nothing from a body, a tool argument or the model reaches it.
- **Entra verification** (`entra.py:33-45`): RS256 pinned, signature checked against the tenant's keys, `exp`, `iat`, `iss`, `aud` and `sub` required, failures return `None` without a reason, and the token is never logged. The stub refuses `LORE_ENV` other than development (subject to finding 8).
- **The Cypher.** Every interpolated label, relationship type and field name is checked against the schema first (`falkordb/graph.py:72-80,131-137`). Values travel only as parameters, and every query is bound to `client_id` and `domain`. I confirmed all 24 f-strings in the sweep.
- **No code execution.** `yaml.safe_load` only (`mapping/__init__.py:159`). No `eval`, `exec`, `subprocess` or pickle anywhere in `app/`. A mapping is data, and `apply.py` is a fixed interpreter.
- **Pending actions** are bound to the user, an argument hash and the versions of what they touch, expire in 15 minutes, and are committed only through a panel operation. The loop's `action_for` and `view_for` (`loop.py:157-192`) build references only to model-listed reads, so a model cannot make the canvas run a write. The idempotency key comes from the loop (`loop.py:83`).
- **Inert rendering.** The panel has no `dangerouslySetInnerHTML`, no links or images built from data, and keeps the MSAL cache in `sessionStorage`.
- **Logs.** Names, counts and timings, apart from the conversation id (finding 1). Error messages to callers carry type names, not stack text.
- **Secrets.** `.env` and `deploy/box/lore.env` are gitignored. The grep finds no hard-coded secrets, and the API key is read only in `config.anthropic_api_key`.
- **Network.** The MCP server keeps DNS-rebinding protection: the SDK's localhost default, or the single allowed host in the box. The box publishes only the assistant, on 127.0.0.1; the core, FalkorDB and RustFS stay on the compose network, and the image runs as a non-root `lore` user.

## Verdict

The core is sound. There is one dispatcher on every path, a context built only from a verified token, a parameterised and schema-checked Cypher adapter, no executed model output, and a pending-action design that really does keep commits away from the model. The weaknesses sit around that core:
- The assistant service, the front door that is actually published, authenticates nobody and binds nothing to the caller.
- The audit trail can be broken by its own two writers, and from outside by a single request.
- Several model-callable direct writes undo or override people's decisions, which contradicts the architecture's claim that injection safety does not depend on the model.

The real problem behind these is that trust is assigned by which door a call came through ("came via MCP", "came via the API", "is in my token map"), not by an identity checked where it is used. The assistant service holds full-power user tokens and decides on its own what to do with them.

## Top five changes

1. **Bind conversations and assistants to the verified user (findings 1 and 5).** The MCP server returns `user_id` in the tool list's `_meta`. The assistant refuses tokens that resolve to no user, keys conversations and its connection cache by user id, bounds and closes the cache, and stops logging conversation ids. About 35 lines in 4 files, plus 3 tests.
2. **Make the audit log robust (findings 2 and 3).** Target ids only after validation, capped and counted. A `_last_hash` that survives a long line. One chained file per process. About 25 lines in 2 files, plus 2 tests.
3. **Tier the model-reachable direct writes (finding 4).** `review_delete_confirmation` and `admin_update_trust` move to confirm. A per-user cap on replay jobs. A registry test listing every model-exposed direct write. About 20 lines in 4 files, after the owner rules on `ingest_run_*`.
4. **Fail closed on identity (finding 8).** `LORE_ENV` defaults to production, the stub needs both settings explicitly, and `.env.example` names the real variable. About 5 lines in 3 files.
5. **Enforce separation of duties and check replay provenance (finding 6), and make commit atomic (finding 9).** An `own_proposal` error on match and replay decisions, manifests checked against `head()`, a per-action commit lock, and a role re-check. About 30 lines in 4 files.

## What I could not judge without the live stack

- How RustFS treats `..`, `//` and leading `/` in object keys (finding 13).
- Whether the front door at a client (Caddy or other) strips or limits request bodies and headers, which affects how reachable findings 2 and 5 are there.
- The Entra flow end to end, including whether the tenant issues v1 tokens (issuer `sts.windows.net`), which `entra.py:27` would reject.
- Whether a real model follows planted instructions in incident chat to the direct writes in finding 4. That is the adversarial part of the evaluation set, which is not built.
- How the MCP server behaves with thousands of sessions near the SDK cap.

## Outside my lens (one line each)

- `make test-app` fails today: `tests/test_service.py::test_the_system_prompt_file_is_sent_on_every_call` (1 failed, 233 passed, 28 skipped). The tool-group map is now appended to the prompt the test compares against, so the test fails whenever an earlier test leaves tools in place.
- `app/shared/config.py:10-22` loads the repo's `.env` when the module is imported, so any script or test that forgets to pin settings talks to the live model and stores. That is how my check made a live call.
- `incidents.py`, `replays.py` and `work.py` raise `OperationError` messages that include input values (ids, numbers), while `shared/errors.py:1` says "never values". These are the caller's own values, but the rule as written is not true.
