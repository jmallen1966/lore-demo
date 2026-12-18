# Lore: design

> This document is the prototype's (`engine/`, `web/`). The app in `app/` has no design document;
> CLAUDE.md is the way in and the code is the truth.

This document records the current design, one agreed decision at a time. What is built says so; what is agreed and
not yet built says so; anything not yet decided is under "Open" and is not built. The history of how a decision was
reached is in git, not here. Written again on 2026-12-08, after the code review in `docs/review/code-review-20261208T140219Z/`;
the design before it (virtual runbooks built from groups of similar incidents) is in git before that date.

## Goal

A common, living runbook per problem, run again and again, with the experts' tribal knowledge captured in it.

- **Common:** one runbook per problem; each incident of that problem updates it.
- **Living:** every incident adds to it (branches, actions, counts); the expert's work is never overwritten.
- **Run again and again:** it reads as steps, not as one incident's history.
- **Tribal knowledge:** caveats, set-aside reasons, rules and owners from the records, and what the expert adds.

The runbook is read off the **estate**: a graph of the company's services, signals, teams, people, rules and
agreements, built from the tools that already hold them. Incidents bring the knowledge (actions, caveats, rules,
outcomes) onto it. Experts change the graph, never a document.

## Where it ends up: rules, runbooks, briefings, guardrails

The target the whole thing builds towards; the vocabulary the screens use.

1. **Small rules are what people approve.** Each rule is one thing the team does, small enough to trace to its
   evidence, confirm or reject, own and version on its own. On the estate a rule is a `Rule` node: a **limit** (an
   action needs this approval, in this window or state) or a **notify** (who is told, in what order).
2. **Runbooks are the procedures rules attach to.** A runbook is the step-by-step procedure for one problem, a thin
   thread on the estate (below, "Runbooks built on the estate", step 6).
3. **A briefing is what an agent receives:** at each decision point, the step it is on and the rules that apply now.
4. **Guardrails are the rules marked "never".** Code checks every action an agent proposes against them and blocks a
   match, whatever the agent decided. Nothing a model proposes is in force until a person approves it.

Agents under test come last: replayed with a time cut, given the briefing and held by the guardrails, to check that
they act as the team would. Rules come from what the team did, not from where an agent went wrong.

## How an incident plays out (first flow)

An incident's record is spread across several tools. This is the first flow: **ITSI, ServiceNow, PagerDuty and
Slack**, a common enterprise pattern (monitoring, then a ticket, then paging, then a chat channel) in which every
link is a documented integration. Other tool sets get their own flow; the four are only examples.

| Stage | What happens | Where it is recorded | What it carries |
| --- | --- | --- | --- |
| 1. Detect | Monitoring sees a KPI go bad | **ITSI**: episode | Time, service or CI, KPI |
| 2. Open | The episode opens the ticket and links to it | **ServiceNow**: incident ticket | Ticket number, CI from the CMDB, the episode id |
| 3. Declare | The ticket triggers the page; on-call is paged | **PagerDuty**: incident, linked to the ticket | PagerDuty incident number, the ticket number |
| 4. Work | PagerDuty opens the incident channel; diagnosis, decisions, actions | **Slack** channel, and changes made in other tools | Channel (named by incident number), people, times |
| 5. Resolve | Impact ends, the episode closes, the ticket and the page resolve | ITSI, ServiceNow, PagerDuty | Times, resolution notes |
| 6. Review | Postmortem and follow-up tickets | A document; follow-ups in ServiceNow | Links back to the ticket |

**How the records link.** One chain links everything by id: **ITSI episode ↔ ServiceNow ticket ↔ PagerDuty incident →
Slack channel.** The ServiceNow ticket number is the key that joins them. Linking is code following ids, not matching.
When a link is missing (a ticket raised by hand, a page sent outside the flow), code falls back to records in the same
time window naming the same CI or service, and a person confirms. A model is not needed for linking.

**The records carry ids as a real enterprise's would,** so things match the estate exactly: alerts carry ITSI's KPI
and service ids (the estate's Signals carry the same) and the entity's CMDB sys_id; the ticket's `cmdb_ci` is a
reference with sys_id and name; Slack users carry their enterprise email (single sign-on); paging log entries point at
the user, escalation policy and schedule, and the pull fetches each user for the email. In the real world ids won't
always match: then the AI matches, or the name goes on the alias list. The data is a good representation, not perfect:
no client's data is.

## The lake

Everything after a pull works from the lake (a local folder, or S3: `LORE_STORE`). Records are kept exactly as the
source gave them; what Lore makes is kept beside them, named by the time it was made (`<kind>-<UTC>`), the newest
being the latest, nothing overwritten. The graph is built from the lake and can always be rebuilt from it.

| Zone | Holds |
| --- | --- |
| `sources/<tool>/…` | The faux tools' records, as an export from each would hold them: ServiceNow incidents and CMDB, ITSI episodes and services, PagerDuty incidents and on-call, Slack channels, Workday workers; a source added on the Onboarding tab under `sources/onboarded/<source>/pull-<UTC>/` |
| `incidents/<number>/inputs/` | The ticket and every record linked to it, one file per source, exactly as pulled, and `pull.json`: each link followed, found or not, when |
| `incidents/<number>/replay/` | `replay.md`, the replay (below); `learn/`, the AI's work on it (`groups-<UTC>.json`, `place-<UTC>.json`, `draft-<UTC>.json`); `replay-<UTC>.md`, a confirmed version |
| `estate/build-<UTC>/` | One estate build: the loads used, the AI's groups, the settled contradictions, the trust table used, and `estate.json` as written to the graph |
| `estate/decisions/`, `estate/trust/` | A person's decisions on the estate (same, not this, aliases, verify, an adapter approved), one file each; the trust table's versions |
| `learn/decisions/` | A person's decisions in the Learn walk, one file each: ids confirmed, a grouping, a thing placed, a step agreed or changed |
| `onboarding/` | The sources added on the Onboarding tab and each onboarding, every step and draft in it |
| `ingest/batch.json` | The last pull, which the Replay tab shows until cleared |

**Decisions are global, not the incident's.** A decision is about the estate and what people know; the incident is
only its evidence. Each holds what was decided, by whom, when, and the incident and step. Every AI reads them, so it
asks less as the graph settles and learns from every expert.

## The estate

Ported from enterprise intelligence (`~/enterprise-intelligence`), thoughtfully and incrementally; its data was not
reused. **Built.**

### The schema

One node type per kind of thing, with a `kind` to tell them apart, so a layman reads the card and matching doesn't
have to settle a type (`engine/lore/prompts/estate/schema.yaml`):

| Node | kind | What it is |
| --- | --- | --- |
| Service | business, technical, platform, infrastructure, api | something that runs and can break |
| Contact | team, person, rota | who: owns, acts, is paged or told; a rota is one person at any moment |
| Role | | a named job (the change manager, Incident Commander), filled by a Contact; exists only when a rule or rota names it |
| Rule | limit, notify | a limit on an action (needs approval), or who is told, in what order |
| Agreement | sla, slo, ola, rto, rpo, regulation | a promise a service must keep, linked to the Signal that measures it |
| LineOfBusiness | | the part of the company business services sit in, with a head |
| Signal | kpi, change, state | a KPI with thresholds and a monitor id; a deploy; a yes/no or status (job failed, in sync) |
| Action | | something that can be done, with its caveats (when it won't help or makes it worse), what runs it, and its autonomy |

Links: HAS (a thing's signals), DEPENDS_ON, owners (accountable, support, manager, in plain words), MEMBER_OF,
NOTIFIES (a notify rule's steps), IF (Signal → Action, with the condition), ACTS_ON, LIMITS and APPROVED_BY (a limit
on an Action and who signs off), OWNED_BY (the team that carries an Action out), MEASURED_BY (Agreement → Signal).
Links take only what they mean, like fields: the schema names each link type's properties, and a load reports any
other as a fault in the adapter.

**Graph and text.** The graph holds what a query walks or looks up: the estate, what is on which component, what each
Action acts on, who approves, who owns. The "why" is text kept as properties on the nodes (caveats on the Action,
condition and reason on the Rule, the order of checks on the Signal); experts edit them as short paragraphs. A model
reads them along the walk and decides; the graph does not pick the action.

### The sources

| Feed | What it gives | Trusted for |
| --- | --- | --- |
| ServiceNow CMDB (with the CSDM tables) | Lines of business, business and technical services, platforms, infrastructure, dependencies, owners, agreements | What exists, its kind, tier and lifecycle; relationships; who owns it |
| Splunk ITSI | KPIs and thresholds (the Signals); no dependencies from ITSI | Signals |
| Workday | Teams and people | People; teams and who is in them |
| PagerDuty | Which service covers which component, escalation policies, schedules, teams | Who is paged and when |
| Backstage | Components with their repos, APIs, systems and domains, groups and users, resources | Repos, APIs, dependencies as engineering declares them |
| Terraform | The cloud resources in state with their ids, regions, tags and dependencies | Infrastructure ids, provider, region, version |

Each kind of fact has a trusted source and a fallback; the trusted source's value is shown and the others are kept
beside it (`by_source`). Code applies the table; no AI and no person per field. Most conflicts go away: owned by
(CMDB) and paged via (PagerDuty) are both true, each in its own lane. The table is editable on the Estate tab. Who is
on call now is worked out when asked, never stored.

For the demo the six feeds are rendered from one archetype company (`data/records/estate/payments.yaml`, Kestrel
Payments) in each API's own shape (`engine/lore/collection/estate.py`), with what each feed gets wrong on purpose.
The incidents' four tools are faux sources behind small APIs that answer what the real ones would
(`engine/lore/collection/source.py`, `servicenow.py`, `itsi.py`, `pagerduty.py`, `slack.py`), built from the demo
incidents' recorded inputs. Swapping in a real tool changes only its API.

### Adapters

The AI writes an adapter for each source: the mapping from the source's shape to the schema, as YAML
(`engine/lore/engine/adapter_builder.py`; prompt `prompts/estate/adapter.md`). Code runs it on every pull
(`collection/adapters.py`) and checks the load: records in = mapped + skipped on purpose + failed; every source field
mapped, ignored on purpose or new; required properties present; references resolve; against the last load, what went
missing or moved sharply. Kept as a load report beside the load. A failed check never changes the adapter or the
graph; it is what calls the AI in to propose a new version, which a person approves on the Estate tab, seeing what
it would change. Learnings in an adapter are only about the source's shape; what is learnt about particular records
is matching and confirming, never the adapter.

**Onboarding a source** (the Onboarding tab, `engine/lore/engine/onboarding.py`): a person and the agent agree how to
read one source, a step at a time, each opening once the one before is agreed: research (the agent searches the web for
how the source is framed, each point cited; the person corrects it), sample (a pull, or the files the person adds),
mapping (the adapter drafted from the sample, the research and the person's answers; then the questions only the
person can settle), test load, approve. Code keeps the steps and runs the drafts; the research, the adapter and the
questions are the model's.

### Building the estate (`engine/lore/engine/estate_build.py`)

1. **Inputs:** each source's newest load whose report is clean. A load that isn't clean never reaches the graph.
2. **Identity, by code:** a record's id within its source is already one thing.
3. **Matching, by the AI** (`prompts/estate/match.md`), per family of types the sources describe in common
   (components, teams, people): which records are one thing, each group with a reason and sure or unsure. The last
   build's groups stand (an unsure one waits for a person; one a person said is wrong is split); only records new
   since then go to the model, which may also join them to a standing group.
4. **Contradictions, by the AI** (`prompts/estate/settle.md`): only those across the sources' lanes that change who
   acts and that the trust table can't settle. A measure for each agreement (`measure.md`) and a kind for each signal
   (`signal_kind.md`) are proposed the same way, asked on the card when unsure.
5. **Assembly, by code:** one node per group; the trusted source's values and links shown, the others kept beside;
   a person's decisions applied. Then written to FalkorDB by difference (`storage/estate_graph.py`): new added, changed
   updated, gone from every source marked gone, never deleted, so what experts hang on a thing survives every update.

**The AI judges; people settle the unsure; code joins identical ids, checks the AI's output and writes.** Code checks
every record lands in exactly one group, joins only to standing groups, and never a join a person forbade; the problems
go back to the model once (`gateway.ask(check=)`); what is still wrong is flagged unsure for a person, never fixed.

**A person's decisions**, each a file in `estate/decisions/`, with who and when: **Same thing** and **Different**
on a match; **Not this** on an alias from a source (the record is split off and the AI told never to join it again,
with undo); an **alias** added by hand (what the team calls it); **Verify**, one toggle per card ("I've looked at
this thing and it's right"), kept with the card's fields and links at that moment, so if a source later changes any of
them the mark lapses and the card says what changed; **Use** on a proposed adapter version. Aliases are plain data,
each source's name for the thing and any a person adds; different names for the same thing are resolved by the AI,
always, never by code name matching. A named sign-in (single sign-on later) records who decided.

**On screen:** the Estate tab (the cards, every field a kind expects shown, "tbd" when no source gives it; Needs you;
the trust table; the gaps in the sources; adapter versions to approve) and the Estate graph page (the service kinds,
a thing's neighbours when focused, search by name or alias, a dot per node for verified, verified-but-changed, or
never).

## Runbooks built on the estate, from the incidents

Steps 1 and 2 are **built**; 3 to 7 are **agreed, not built**.

1. **Pull** (built; the Replay tab, `collection/ingest.py`, `engine/incident_graph.py`). Choose the source and a from
   date; code lists each ticket opened since as new, updated or unchanged against the incidents zone; a person picks.
   Each picked ticket is copied as it is, keyed by its number, and its links followed: the ITSI episode, the PagerDuty
   incident, the Slack channel, one file per source in `incidents/<number>/inputs/`, with `pull.json`. A link that
   can't be followed doesn't stop the pull. The last thing a pull does is write the replay; there is no separate gate,
   trigger, statement or vector: matching is by the Signal the alert fired on. **Remove incidents** deletes a folder
   whole; the source is never touched, so an incident can be pulled again.

   **The replay** (`prompts/replay/write.md`, the `replay` job, one call per incident), for people and for the walk,
   in four sections: a title and summary (what broke, who felt it, how it was fixed, how long it took); **Timeline**,
   `| Step | Time | Kind | What happened |`, everything that happened in order, kinds used strictly (Alert, Check,
   Action, Caveat, Rule, Call, Result), numbered as deep as a thread goes (7, 7.1, 7.2.1) so the top level stays in
   time order and each thread reads to its end, the step being the thing tried and the rule or caveat that held it
   under it; **Still open**, what the records leave unfixed; **Referenced**, `| Type | Name | Id | Steps |`, every
   name the timeline's things go by (Service, Measure, Person, Team, Role, Action, Outside), exactly as a record writes
   it, one row per name even when two seem the same thing: the AI doesn't group here, matching is a decision in the
   walk. Code checks every name and id in Referenced is in the inputs.

2. **The AI reads the replay, with an expert** (built; the Learn tab, `engine/learn.py`, `references.py`,
   `learn_common.py`). The AI can't resolve everything on its own until enough decisions are made and the graph is
   steady, so this is a person and the AI together, not a review afterwards. A queue of replays waiting for an expert,
   each with how many of its steps are decided.

   **Things first, then steps.** The unit is the thing, not the name:
   1. *Ids to graph*, by code: each name's ids are looked up on the graph. The expert sees what was found and what
      wasn't (an id the graph doesn't have; one that hits several things, to pick) and confirms the step.
   2. *Names to things*, by the AI (`prompts/learn/groups.md`): names on the same graph thing are one thing, exactly;
      the AI consolidates the rest ("Ravi" joins Ravi Menon; "pool bump" and "bump the pool size" go together), sure or
      not each. Code checks the prompt's own rules (every row once, rows on one graph thing together, never two graph
      things in one group), sends the problems back once, and stores the groups as the model gave them, the ids groups
      standing, anything still wrong flagged for the expert. The expert confirms each thing, or moves a name to another
      thing or splits it off.
   3. *Things to the graph*, by the AI (`prompts/learn/things.md`): each thing its ids didn't settle gets a graph
      thing, new, or not on the estate, with a chat about it (`thing_chat.md`). Agreeing adds the thing's names as the
      person's aliases on the node, so the next incident's names are known.
   4. *The steps* (`prompts/learn/place.md`, `chat.md`): code seeds each alert from its KPI id; the AI walks every
      timeline step with a suggestion: where it goes on the estate, what it teaches, or a fix to the step itself. The
      expert agrees, changes it (its options, the wording, or through the chat: "we also look at the change calendar"),
      or moves on (it stays open and counted).

   The AI works each step as it opens; no button. Only what is left to confirm is shown, the first one open with the
   chat about it; what is done folds into one line. Every confirmation is a decision in `learn/decisions/` at once,
   with who and when. When every step is decided, the corrected replay is kept as a new version with the corrections
   beside it, so making the replay again from the records never loses them. Not built yet: Result and Call rows
   grouped under their step, so there are fewer to agree.

3. **The AI updates the graph** with what it knows: a Signal's checks, an Action's caveats, new nodes and links (an
   Action, a Rule, a Role, a missing dependency). Every change is marked suggested, with the incident as its evidence;
   it never overwrites what a person has verified (a change to a verified node turns its dot red); the changes are
   written to the lake first (`incidents/<number>/learnt-<UTC>.json`), then applied, so one incident's changes can be
   undone or made again.
4. **A person confirms.** Needs you lists each incident that changed the graph and what it changed; the Verify toggle
   confirms it, with the incident as the evidence. Until then it stays suggested, and a runbook shows it unconfirmed.
5. **Outcomes.** For each Action tried, the AI says what was done, by whom, when, whether it worked (worked, didn't,
   made it worse) and why: one file per try, `outcomes/<action id>/outcome-<UTC>.json`, not on the graph. Code only
   tallies them onto the Action (tried 5, worked 4, last tried): the evidence for the autonomy ladder.
6. **The runbook** is a thin `Runbook` node per problem in the estate graph, holding only the order and the
   conditions: `Runbook -[STARTS_AT]-> Signal`; `Runbook -[STEP {order, if}]-> Signal` (a check) or `Action`.
   Everything else is read off the estate nodes (caveats, Rules and approvers, owners, counts, who to call, what it
   depends on, who is hurt above); the same Action can be a step in several runbooks and is still one node. One Signal
   can start several runbooks when the causes differ. Which runbook an incident updates: code takes the runbooks that
   start at the Signal; the AI judges the same problem, a different cause, or none there; unsure goes to a person.
   Read for people: code follows the STEP links in order, the AI writes it as readable steps, unconfirmed parts
   marked. Experts change the graph, never the document.
7. **Next time.** An alert fires: code finds the Signal from its monitor id, then the runbooks that start at it; with
   several, the AI picks the one that fits and shows the others as other possible causes. Afterwards the incident is
   pulled like any other and updates the runbook it followed or adds one.

**Automation and trust.** An Action is automatable when it has how it is run, when (the IF condition), what must
hold first (Rules), when not to (caveats, read by the model), how to know it worked (the Signal's normal level and hold
time) and who is hurt if it goes wrong. Trust is earned per Action on a ladder: suggest, approve, tell, auto; it
climbs on evidence and a person's say, and a failure moves it down. An Action on a tier-1 service, or with an
approver, stays at approve whatever its record.

## The rules every stage keeps

- **Code ingests, checks, stores, merges and tallies; a judgement is the model's or a person's.** Code owns the
  plumbing: gathering, linking by id, validation, storage, a plain merge of model outputs as they are, a tally of the
  model's labels. The judgements are model-only: the replay, which records are one thing, where a step goes, an
  Action's outcome, which runbook an incident updates. No code-computed counts, order, clustering or assembly in a
  synthesis step. **A check flags, it never fixes:** the gateway sends a reply's problems back to the model once; what
  is still wrong is stored unsure with the problem, for a person.
- **Nothing is fitted to the demo's incidents.** Lore must run unchanged on any team's records: no prompt examples,
  stoplists or heuristics shaped by the known incidents (`tests/test_prompts.py` blocks the demo's words in prompts).
- **The prompts are the owner's.** Each prompt is that step's specification, as Markdown under `engine/lore/prompts/`,
  read and filled by `gateway.prompt` (a field named but not given, or given but not named, is an error).
- **Named by time, not version.** Outputs are `<kind>-<UTC>`, each kind in its own folder; parts made together share
  a folder; what a build used is copied in, not listed in a manifest; nothing is overwritten.
- **Traceability.** Every line of every artifact cites where it came from, down to the record entry.

## The test data set

**Scenario.** Database connections running out on a payments service, in a small world of four services, three
databases and five teams. Eighteen incidents (`data/records/incidents/`); six are held back for testing
(`data/holdout.yaml`) and not used during development. The estate is the Kestrel Payments archetype
(`data/records/estate/payments.yaml`), aligned to the incidents' ids.

**Forms of team knowledge,** from easiest to hardest to extract: stated outright; only shown by what the team did;
written down but no longer followed; disputed; known only to a person. The current data covers the first, second and
last; the others come with enrichment.

**No answer key.** Anything that can read an answer will be influenced by it, so there is none in the lake or the
pipeline. The seed the data was made from (`seed/`) stays in git as the record of how, and nothing reads it. The
held-back incidents are a list of numbers, nothing about their content.

**Good representation, not perfect data.** The sources are shaped like a real enterprise's, mess included (a person's
team differs between two tools); it is not polished.

## Which model does what

Every model call is a job in one table, `config.JOBS`, each with its model, reply cap, effort and a line on what it
does; the README's job table is generated from it. Synthesis (the replay, the estate match, an adapter, the Learn
walk and the things) runs on Claude Opus 5.5; the onboarding conversation (research, the adapter draft, the
questions) on Claude Sonnet 5.5. Any job's model, cap or effort is overridden by `LORE_<JOB>_MODEL`,
`LORE_<JOB>_MAX_TOKENS`, `LORE_<JOB>_EFFORT`. Every ask is a real call; nothing is cached beside the lake.

## The AI framework

The code is laid out by the Architecture diagram's layers, each importing only downwards: `collection/` (ingest, the
faux sources, the estate feeds, the adapters) and `storage/` (the lake, the incident folders, the SQLite counter, the
estate graph on one FalkorDB connection); `engine/` (the AI); `communication/` (the FastAPI app and its routes, with
the jobs that run on); `observability/`.

- **The gateway** (`engine/gateway.py`): the one door every model call goes through. `ask(job, task, ...)` takes the
  job's model, cap and effort from `config.JOBS`; returns text or the JSON a schema asks for (structured output); a
  refusal or a reply cut off at the cap is an error, never a half answer; `mark` splits the task where the shared part
  ends, for the prompt cache; `check` is how code checks a judgement without making it. `converse` is one turn of a
  conversation with tools (the onboarding research). Every call is counted against `LORE_MAX_MODEL_CALLS`.
- **The model route: a setting.** `LORE_MODEL_ROUTE` is `anthropic` or `bedrock` (with `LORE_BEDROCK_REGION` and
  `LORE_BEDROCK_MODELS`, each model's Bedrock ID; none is guessed). Each route is a LangChain chat model; each job keeps
  its model, the route is only how it is reached.
- **Configuration has one home.** `config.py` is the only module that reads the environment; its tables of settings
  and jobs generate the README's tables and `.env.example`, and a test keeps them current. `lore config` prints every
  setting with the value in effect, never a key.

## Observability

Every layer reports traces, metrics and logs through OpenTelemetry, as service `lore-engine`
(`engine/lore/observability/telemetry.py`). Metadata only: names, counts, sizes, times, models, routes and outcomes;
never prompt or reply text, nor record contents.

| Layer | What it reports |
| --- | --- |
| Communication | A span for every API call, with its status and time |
| Engine | One span per AI job and per model call, in OpenTelemetry's generative AI conventions (`gen_ai.*`: model, provider, tokens, finish reason). Metrics: `gen_ai.client.token.usage`, `gen_ai.client.operation.duration`, `lore.ai.calls`, `lore.ai.jobs`, `lore.ai.reasked`, `lore.ai.retries` |
| Storage | `lore.storage.writes` and `lore.storage.written` (bytes) by lake zone |
| Collection | A span for each pull (new, updated, unchanged and problem tickets) and each link followed; `lore.collection.records`, `lore.collection.links`, `lore.collection.problems` |

Where it goes is a setting. With `LORE_OTEL_ENDPOINT` set, Lore sends OTLP/HTTP to a Collector: here the Splunk
Distribution of the OpenTelemetry Collector (`deploy/otel/`), which stands in for Splunk Observability Cloud and sends
traces to the local Jaeger to look at. Without the endpoint, Lore writes the same signals itself under
`data/state/telemetry/`; `LORE_OTEL=off` records nothing (the tests run so). The **Traces** tab reads the trace
viewer's query API (`LORE_TRACES_URL`), so connecting Splunk changes only that source.

## Open

Not yet decided; to be taken one at a time.

- **Where Actions that belong to no service live** (bringing in an incident commander, status updates, calling a
  vendor): proposed, on the business service that was hurt.
- **The feeds keep bringing newer data into the graph alongside what incidents add** (parked, its own
  conversation): the estate writer replaces all of a changed node's properties, so what was added to it would be lost;
  matching reads only the sources, so a service the AI adds can come again from a feed as a second node.
- **The confirm inbox** (step 4 of the port): Needs you, Verify, Not this and the trust table cover it for now.

**To watch.** Per-incident values leaking into a runbook (a lag value in a condition): it must stay generic. The same
problem in two runbooks, or the same Action written two ways as two nodes: a person must be able to join them.
Knowledge that never reaches the records: the AI asks the expert targeted questions on what is suggested, missing or
conflicting, so validation becomes capture.
