# Lore: design

This document supersedes BRIEF.md. Where they disagree, this one wins. It records the current design,
one agreed decision at a time; anything not yet decided is under "Open questions" and is not built. The
history of how a decision was reached is in git, not here.

## Purpose

Lore builds a **rule set** that an agent can use to govern its own actions during an incident. It does
this by replaying past incidents from triage onwards and reading their sources: chat, timelines,
telemetry, runbooks and, later, interviews with the people who worked them.

The rule set is the product. Agents are its consumers, and replaying agents against past incidents is
how we check that the rules work. Comparing one agent with another is secondary.

## Where it ends up: rules, runbooks, briefings, guardrails

This is the target the pipeline builds towards. The walks and the virtual runbook (below) are the first
stages; rules and guardrails are proposed from the virtual runbook later.

1. **Small rules are what people approve.** Each rule is one thing the team does, small enough to trace
   to its evidence, confirm or reject, own and version on its own.
2. **Runbooks are the procedures rules attach to.** A runbook is the step-by-step procedure for one
   kind of incident. A rule can attach to steps in any number of runbooks, or to none, meaning it
   applies in every incident.
3. **A briefing is what the agent receives:** at each decision point, the step it is on and the rules
   that apply now. "Briefing" names the content, not how it is delivered.
4. **Guardrails are the rules marked "never".** Code checks every action an agent proposes against them
   and blocks a match, whatever the agent decided.

### The fields of a rule

| Field | What it holds | Example |
| --- | --- | --- |
| Rule | What to do or not do, in one or two plain sentences | Don't fail over payments-db without treasury-ops approval. |
| When it applies | The conditions under which the rule holds | During the settlement window, 16:00 to 17:30 Eastern. |
| When it doesn't | The exceptions and boundaries | Outside the window, fail over as the runbook says. |
| Why | The reason, if anyone has given one | A failover mid-settlement can strand in-flight payments. |
| Attaches to | The runbook steps the rule belongs to, or none for a rule that applies in every incident | Connection exhaustion runbook, step 5 (degraded primary). |
| Kind | `guidance` (advice) or `guardrail` (must never be broken; enforced in code) | Guardrail. |
| Check | For a guardrail only: the action, target and conditions code blocks | Block `failover_database` on `payments-db`, 16:00 to 17:30 Eastern. |
| Evidence | Where the rule comes from, each item quoted and linked to its source | Said in chat at INC-004 and INC-009. |
| Owner | The person who confirmed it, and when | |
| Status | Proposed, confirmed, rejected or retired | |
| Version | Changes over time, with who changed what and why | |

## How an incident plays out (first flow)

An incident's record is spread across several tools. Before linking those records into one incident,
or comparing incidents, we describe how an incident moves through them. This is the first flow:
**ITSI, ServiceNow, PagerDuty and Slack**, a common enterprise pattern (monitoring, then a ticket, then
paging, then a chat channel) in which every link is a documented integration. Other tool sets get their
own flow.

| Stage | What happens | Where it is recorded | What it carries |
| --- | --- | --- | --- |
| 1. Detect | Monitoring sees a KPI go bad | **ITSI**: episode | Time, service or CI, KPI |
| 2. Open | The episode opens the ticket and links to it | **ServiceNow**: incident ticket | Ticket number, CI from the CMDB, the episode id |
| 3. Declare | The ticket triggers the page; on-call is paged | **PagerDuty**: incident, linked to the ticket | PagerDuty incident number, the ticket number |
| 4. Work | PagerDuty opens the incident channel; diagnosis, decisions, actions | **Slack** channel, and changes made in other tools | Channel (named by incident number), people, times |
| 5. Resolve | Impact ends, the episode closes, the ticket and the page resolve | ITSI, ServiceNow, PagerDuty | Times, resolution notes |
| 6. Review | Postmortem and follow-up tickets | A document; follow-ups in ServiceNow | Links back to the ticket |

**How the records link.** One chain links everything by id:
**ITSI episode ↔ ServiceNow ticket ↔ PagerDuty incident → Slack channel.**
- The episode opens the ticket and the two carry each other's id.
- The ticket triggers the PagerDuty incident, and the two stay linked, so there is only ever one ticket.
- PagerDuty opens the Slack channel, named by its incident number.
- **The ServiceNow ticket number is the key** that joins them. Linking is code following ids, not
  matching.
- **When a link is missing** (a ticket raised by hand, a page sent outside the flow), code falls back to
  records in the same time window naming the same CI or service, and a person confirms. A model is not
  needed for linking.

How each tool is configured to write these ids (field mappings, plans) is an implementation detail,
out of scope for the demo.

**The demo data against this flow.** Each demo incident is already one folder, so linking is done:

| Demo file | Stands for |
| --- | --- |
| `alert.json` | The ITSI episode (stage 1) |
| `telemetry.json` | ITSI KPI values over the incident |
| `chat.jsonl` | The Slack channel (stages 4 and 5) |
| `timeline.json` | The PagerDuty timeline and ServiceNow work notes |
| `ticket.json` | The ServiceNow incident record and its disposition: number, priority, CI, assignment group, who resolved it, close code, close notes, the problem and change records it links |
| `meta.json` (id, title, times, service) | The ServiceNow ticket's header |
| `catalog.json` | The CMDB |
| `runbook.md` | The runbook the team had |

## Ingest: replaying flows into the lake

Ingest is driven from an **ingest panel**, one stage at a time, each re-runnable. Everything after ingest
works from the lake.

| Zone | Path in the lake | Holds |
| --- | --- | --- |
| The source (faux ServiceNow, for the demo) | `sources/servicenow/incidents/<number>.json` | The tickets as ServiceNow holds them |
| Incidents | `incidents/<number>/` | One folder per incident: `ticket.json` (the ticket exactly as pulled, with its trigger statement and vector), `itsi.json`, `pagerduty.json`, `slack.json`, and `manifest.json` (the ids followed, when each was fetched, any link that could not be followed) |
| Incident summary | `incidents/<number>/summary.json` | The first pass: the incident's summary as structured prose |
| Incident groups | `groups/<name>-<id>/` | One folder per saved group, as `incidents/<number>/` is per incident: everything the later steps make for the group lives with it. `group.json` (members, label and sentence, the likeness used, the incidents selected, when, and the group's **vector**); `brief.json` (the second pass: the brief for the runbook writer), with every earlier brief kept as `brief.v<n>.json`. Later steps add theirs here (the virtual runbook, the judgement) |

1. **Pull, fingerprint, link and summarize, one step (code, and model calls per ticket).**
   - In the panel, choose the source and a **from** date, and press **Find tickets**. Code compares the
     source's tickets opened since that date with the incidents zone and lists each as **new** (not
     there yet), **updated** (its last-updated time in the source, `sys_updated_on`, later than the copy
     there, or the copy has no fingerprint yet) or **unchanged** (nothing to bring).
   - New and updated tickets are ticked by default; a person ticks or unticks them (or selects or
     deselects all) and presses **Pull selected**.
   - Each ticked ticket is copied as it is, keyed by the ticket number (so nothing is duplicated), and
     **fingerprinted** in the same pass:
     - a model (Claude Haiku 5.5) writes its **trigger statement** to a fixed template (what fired and
       what was observed, the kind of asset, which signals moved, the early symptoms; no cause, no fix, no
       people), from the ticket's **opening fields only** (short description, description, CI, category,
       priority), with the names the ticket gives masked by code first. The close-out is never read, so
       similarity groups incidents by how they started, not how they were fixed;
     - the model also names **the kind of problem** in a few words, with no numbers or names ("database
       connections exhausted");
     - the **trigger statement** is for people to read. The **vector** is built from a short
       **signature** made for comparison: the kind of problem, the asset kind and the signals, assembled by
       code in a fixed form with any numbers removed ("database connections exhausted · a database ·
       saturation"). Readings, observations and symptoms stay out of the signature: they are specific to
       each incident and would pull alike incidents apart;
     - code embeds the signature (all-MiniLM-L6-v2 through fastembed, local, no outside service).
   - In the same pass, code **follows the ticket's links** and fetches the incident's other records into its
     folder: the ITSI episode by the ticket's `correlation_id`, the PagerDuty incident by the ticket's
     `pagerduty_incident` id, and the Slack channel from the PagerDuty incident. A link that cannot be
     followed does not stop the pull; it is recorded in the manifest and shown in the batch. Re-pulling an
     updated ticket fetches its linked records again.
   - Last in the same pass, each incident is **summarized** from the four records just gathered (the first
     pass of step 3): an incident's summary depends only on its own records, never on the group it later
     joins, so it is made once, at ingest, and kept in the incident's folder. It is redone only when the
     records, the prompt or the model change. A summary that fails does not stop the pull; the incident is
     shown without one and summarized on the next pull.
   - The fingerprint is redone only when the ticket's opening fields, the prompt, the models or the way the
     signature is made change (Find tickets then shows the ticket as updated);
     a ticket whose fingerprint fails is still pulled, marked without one, and retried on the next pull.
   - The tickets pulled are the **batch**: the panel lists the batch with its statements and what each
     incident's folder holds (kept by the
     server, so a reload does not lose it); everything already ingested is browsed in the Machine Data
     Lake. **Clear** forgets the batch once it has been read (only `ingest/batch.json` and the pull's result
     note; the incidents, their summaries and the graph index stay as they are), and the batch section is
     shown only while there is a batch; the next pull makes a new one. **Remove incidents** lists every ingested incident with checkboxes (select or deselect all) and
     deletes the chosen ones whole (their folder, and their place in the batch; the batch is forgotten once
     none of it is left), after a confirmation. The source is never touched, so a removed incident can be
     pulled again. The Machine Data Lake explorer stays read-only.
2. **Incident types: groups of incidents that started alike, chosen by a person.**
   - **A likeness slider** decides the grouping. FalkorDB returns each incident's nearest neighbours and
     their similarity once; code then forms the groups for any likeness instantly (incidents at least that
     alike are linked, and linked incidents form a group; deterministic). Higher gives more, tighter groups;
     lower gives fewer, broader ones. A group can be a single incident.
   - **A dropdown has one entry per group,** largest first, labelled with a **short summary** of three
     to eight words and the count ("Database connection pool saturation (4)"), easy to scan with many
     groups. Under the dropdown, the selected group's **summarized trigger statement**: one sentence
     describing how all its incidents started. A model writes both in one call from the members' trigger
     statements (the only judgement here). A group of one needs no call: its label is its incident's kind
     of problem and its sentence is its incident's own statement. When the slider moves, the groups
     appear at once, labelled from their most typical member, and each summary replaces that label when it
     arrives. Summaries are cached per set of members, so revisiting a likeness is instant and free.
   - **Selecting an entry shows the group's incidents below,** with their details.
   - **This is the start of the Summarize page,** not a page of its own: finding the group is how
     summarizing begins. The selected group's table has a checkbox per incident (all ticked by default,
     with select and deselect all) and a column showing whether each is summarized yet.
   - **Moving the slider is exploring; only what is summarized is saved.** **Summarize selected**
     saves the group in its own folder, `groups/<name>-<id>/group.json` (the group's members, label and
     sentence, the likeness used, the incidents selected, when, and its vector); then it summarizes any
     selected incident still lacking a summary and writes the group's brief (step 3) into the same folder.
     Saving the same group again updates its folder; any number of groups can be saved, each with its own
     brief. **A group's folder is named in English plus its id,** for example
     `groups/database-connection-pool-exhaustion-708d1050/`: the English part is its label, lowercased and
     hyphenated, for people browsing the lake; the id is 8 characters from a hash of its members, so the
     same members are always the same group and two groups with the same label stay apart. The name is set
     when the group is first saved and never renamed (a re-made label must not break links to its brief or,
     later, its runbook); code finds a group by its id. Picking
     a saved group in the dropdown shows its brief and ticks the incidents it was summarized with.
   - **The group is vectorized: the centroid of its members.** The group's vector is the average of its
     members' trigger-signature vectors (normalized), so it sits in the same space as its incidents and a
     new incident can be compared with the group directly. It is built from how the incidents started,
     never from the brief or the label: those describe something else, and mixing them into this space
     would match a new incident on the wrong thing. Computing it is deterministic code in the grouping
     step, like cosine similarity, not synthesis. Its uses: a group keeps a stable identity once saved,
     and a newly ingested incident can be matched to the saved groups (how a live incident will later find
     its virtual runbook; not built yet).

3. **Summarize: an incident summary per incident, then one brief for the group (two model passes).** The
   brief is the prework for the runbook writer: everything it needs to write the procedure as practised,
   losing nothing. The headings and rules, and the three reviews they came from, are in
   `docs/review/summary-and-brief-proposal.md`.
   - **Summarize selected writes the group's brief** from the selected incidents' summaries, so it takes
     about a minute whatever the group (up to batching).
   - **Code does plumbing only.** It hands each incident's records to the first pass, labelled by
     kind (monitoring, ticket, paging, chat, never a product name); hands the summaries to the second
     pass; splits a group too large to read at once into fixed-size batches in stored order; and stores
     the results. No code-computed counts, order, timing, clustering or assembly.
   - **First pass, per incident (Claude Sonnet 5.5), made at ingest** (step 1); Summarize selected only
     summarizes an incident that has no summary yet. Structured prose under twelve headings (records;
     how it started; who and what was affected; severity and communication; who responded; timing,
     conditions and context; what happened, in order, as one interleaved spine of checks, actions, waits,
     decisions and monitoring changes; decisions and why; what was needed, with commands quoted exactly and
     any written procedure a responder referred to; cause as stated; how it ended; anything else notable).
     Every statement cites (record kind, time); reasons, roles and causes only as stated; inferences
     labelled; values quoted exactly; "did not" kept apart from "not mentioned".
   - **Second pass, per group (Claude Sonnet 5.5):** prose under thirteen headings that mirror the first,
     plus open questions for the interviews and a catch-all. **No averaging:** every distinct behaviour with
     every incident that showed it, then the most common, naming the incidents; nothing no single incident
     did; a behaviour seen once still appears. Citations (incident, record kind, time) and values carried
     across exactly; incident lists never shortened. A group of one is not generalised. A large group is
     collated in batches under the same headings and merged by union.
   - **A responder's reference to a written procedure is noted,** as they said it, with its citation. The
     model never reads the runbook itself in this step.
   - **Stored in the lake:** each incident's `summary.json` in its folder (the summary, the model, the
     prompt version, and a stamp of its records so it is redone only when they change); the brief in its
     group's folder (`groups/<name>-<id>/brief.json`, earlier ones as `brief.v<n>.json`), naming the
     incidents it covers and the summary stamps it was written from.

**The graph index (FalkorDB).** Searching incidents by how they started runs on FalkorDB (lore-coldstart's
graph and vector store, port 6380). **The lake stays the record of truth; the graph is an index built
from it** and can always be rebuilt.
- **Its own graph,** `lore_demo`, so it never touches other graphs on the same FalkorDB and can be wiped
  and rebuilt alone.
- **One `Incident` node per ingested incident, keyed by ticket number** (created or updated, never
  duplicated), holding only what is needed to find and explain incidents: the number, **its location in
  the lake** (`incidents/<number>/`, stored explicitly rather than assumed), when it opened, its short
  description, its trigger statement and its **vector**.
- **One `IncidentType` node per saved group, keyed by its group id,** holding its label, member count,
  its location in the lake (`groups/<name>-<id>/`) and its **vector** (the centroid), with a `MEMBER_OF`
  link from each member and `SIMILAR_TO` links (with their similarity) between members that explain
  the grouping. Saving a group creates or updates its node; other saved groups are left as they are.
- **Two vector indexes,** one on the incidents' vectors and one on the groups' vectors, the same space:
  384 dimensions (all-MiniLM-L6-v2), cosine. FalkorDB
  returns a cosine distance; code turns it into similarity (1 minus the distance). The graph and the
  index are created on first use.
- **Written during Pull** as the last part of the same pass, overwritten when an updated ticket is
  re-pulled, and **deleted by Remove incidents**. If FalkorDB is unreachable the pull still succeeds (the
  lake never depends on the index): the incident is marked not indexed in its manifest and the batch,
  and indexed on the next pull. **Rebuild index** rewrites every incident node, then every saved group's
  node and links, from the lake.
- **From a search result to the incident's records:** the node gives the incident's lake location; its
  `manifest.json` lists where each record is (ticket, episode, page, channel). FalkorDB never holds the
  records themselves.

**Next, not yet designed:** pulling the other sources (the ITSI episode by the ticket's correlation id,
the PagerDuty incident, the Slack channel) into each incident's folder.

**The faux sources.** For the demo, each tool is a folder in the lake under `sources/`, holding simple but
realistic records: what an export from that tool contains, kept small. The four records of one incident
are linked by their ids and agree on people and times. Each source sits behind a small faux API that
answers what the real one would; swapping in a real tool later changes only its faux API.

| Source | Path in the lake | What a record holds |
| --- | --- | --- |
| **ServiceNow** incident | `sources/servicenow/incidents/<number>.json` | The full ticket. **Fields:** number, CI, category, priority, impact and urgency, group, assignee, state, times, and what the ITSI integration writes on a ticket it opens: the episode's title and details in `description`, the episode id in `correlation_id`; and what the PagerDuty integration writes: the PagerDuty incident's id and number in `pagerduty_incident`. **Resolution:** close code, close notes, resolved by and when; the linked problem and change. **Work notes:** the internal journal: the ITSI integration's note on opening, notes synced from PagerDuty (triggered, acknowledged, responder added, resolved), and a handful of engineer notes on the key moments (an approval, a rollback, a decision to monitor). **Additional comments:** one or two stakeholder status updates, on priority 1 and 2 tickets. **Activity history:** created by ITSI, assigned, state and priority changes, problem linked, resolved, closed |
| **ITSI** episode | `sources/itsi/episodes/<id>.json` | **The episode:** id, title, severity, status, service, aggregation policy, first and last event, the linked ServiceNow ticket. **Its notable events:** the individual alerts grouped into it, each with time, severity, KPI, value and threshold (an early signal, such as storage latency rising, is a notable event). **Activity:** created, ticket opened, closed |
| **PagerDuty** incident | `sources/pagerduty/incidents/<id>.json` | **The incident:** number, title, service, urgency, priority, escalation policy, status, the ServiceNow ticket as external reference, the Slack channel. **Log entries:** trigger, notify on-call, acknowledge, escalate or add responders, notes, status updates, resolve, each with its time and who |
| **Slack** channel | `sources/slack/channels/<id>.json` | In Slack's export shape: channel name (`#inc-<number>-…`), created by PagerDuty, topic, members, and the messages (user ids, timestamps, text), including the PagerDuty bot's posts when the incident opens and resolves |

- **Left out on purpose:** KPI history beyond the notable events, the CMDB, SLAs and attachments.
- **The faux ServiceNow API:** list the tickets opened between two dates; get one ticket. The others get
  theirs when ingest reaches them (get an episode, an incident, a channel by id).
- **The held-back incidents need no rule in the sources:** they are dated September to October and the
  working set June to August, and real tools know nothing of a holdout.

**How the demo's faux sources are made** (one-off, like the tickets, from each incident's own records,
never the answer key):
- **Code** sets every id, time and structure, and builds the activity histories and the ITSI notable
  events (from the KPI values crossing their thresholds).
- **A model** writes only the free text that must come from the incident's records: the engineer work
  notes, the stakeholder comments, and the PagerDuty notes and status updates.
- **The demo's mixed `timeline.json` is split by kind:** paging and status events go to PagerDuty,
  engineers' notes to ServiceNow work notes, observations of the systems to ITSI notable events. The
  Slack channel is the demo's chat in Slack's shape. The old incident folders are left as they are.

**Runbooks are kept separate from incidents.** A runbook belongs to the team, not to an incident, and has
versions. Runbooks are stored apart in the lake, each version kept.
- **The runbooks an incident used fall out of its record:** a runbook linked from the PagerDuty
  incident or service, a knowledge article attached to the ServiceNow ticket, or a link or mention in
  the Slack channel. Ingest records them on the package as references (which runbook, which version,
  and the entry that shows it), never assumed.
- **A runbook is used only at the end,** by the judge, to compare against the virtual runbook. Building
  the virtual runbook never reads it.
- **Runbooks are searchable by vector.** Each runbook version gets a trigger statement written to the
  same template as the incidents' (what it is for, the kind of asset, the signals, the symptoms; one
  model call per version) and its vector, so runbooks and incidents compare directly. The search is used:
  - **at judging,** to choose the runbooks to compare the virtual runbook against: those the incidents
    referenced, and any other that fits its trigger (a better-fitting runbook the team never used is a
    finding in itself);
  - **maybe later, for live briefings,** to find the runbook for a new incident.
  
  It is **not used at ingest:** an incident's package records only the runbooks its record shows, never
  a suggested one.

**The package holds only what is known from the incident's own records:** the ITSI episode, the Slack
channel, the timeline (PagerDuty and ServiceNow work notes) and the ServiceNow ticket with its
disposition. Ingest makes no extra calls (no KPI history, no CMDB lookup). Signals come from what the
records state; checking the team's statements against the CMDB is a later, separate step.

**The demo's ServiceNow tickets** (`ticket.json`) were added once by `scripts/gen_tickets.py`: each
written from that incident's own episode, timeline and chat only (never the answer key, the generator's
summary, the runbook or the seed), with numbers, ids and times set by code and the close notes drafted
by a model as the resolving engineer would write them.

**The demo against ingest.** The demo's incident folders (`incidents/<id>/`) already hold each
incident's other records, standing in for the pulls not yet designed. Connectors to the real tools come
later.

## The test data set

**Scenario.** Database connections running out on a payments service, in a small world of four
services, three databases and five teams. Twelve working incidents (INC-001 to INC-012); a further set
is held back for testing and never walked during development.

**Simple first, enrich later.** The data set is the smallest one that tests the whole path end to end.
Each target rule appears in at least two incidents and has at least one incident where it does not
apply.

**Forms of team knowledge,** from easiest to hardest to extract:

1. **Stated outright**, for example in chat: "Don't restart ledger-db-2; it's the primary."
2. **Only shown by what the team did**, with no reason given. The rule's "why" stays empty.
3. **Written down but no longer followed**: the runbook says one thing, the team does another.
4. **Disputed**: two people disagree. Lore flags it for a person to settle.
5. **Known only to a person**: in no record; it comes out only in an interview.

The current data covers forms 1, 2 and 5; forms 3 and 4 come with enrichment.

**No answer key.** Anything that can read an answer will be influenced by it, so there is none in the
lake or the pipeline: no expected decisions, no causes, no summaries written by the data generator.
Output is judged on its own terms (does the cited evidence support each line), by the runbook judge, and
by people in the interview.
- The synthetic data was generated from a seed (`seed/incidents.yaml`, naming the rules planted in it).
  The seed stays in git as the record of how the data was made; nothing in the pipeline reads it.
- The incident packages hold only incident data. The loader opens only incident files, and a guard test
  fails if a package holds anything else.
- **The held-back incidents** are a list in `data/holdout.yaml`: which incidents are not used yet,
  nothing about their content.
- A real incident review, when the data has one, is incident data like the chat.
- **The first build was removed with the answer key:** its screens (Incidents, Replay, Cards, Evaluate,
  Limits, Scorecard, Extractor v1) and the code behind them (agent replay against decision points, rule
  cards, scoring), all of which ran on it.

## The pipeline: from sources to live artifacts

The goal is artifacts useful in a live incident, holding both the written and the unwritten rules,
usable by an agent or by a human with a copilot, with guardrails any agent can call. Built simply and in
increments.

### The artifacts

1. **The runbook walks.** For each past incident, the runbook the team used, walked step by step: where
   the team followed it, skipped it, did something different, or did something it does not cover, with
   the reasons, the fix and the outcome. The base everything else is built from.
2. **The virtual runbook.** One per runbook: the team's procedure as practised across all its walks,
   with branches where practice diverges, steps the runbook does not have, and guardrail candidates.
3. **The briefing.** For a live incident: what applies right now at this step, and why.
4. **The guardrail service.** A check any agent calls before it acts ("may I fail over payments-db
   now?"), answering allow or block with the rule behind the answer.

### The stages

| Stage | Does | Produces |
| --- | --- | --- |
| **Walk** | Walks the runbook the team used, one incident at a time, step by step. | One walk per incident, with evidence |
| **Virtual runbook** | Consolidates every walk on a runbook: patterns, branches and their boundaries, new steps, guardrail candidates, runbook issues, corrections. | One virtual runbook per runbook |
| **Interview and review** | People who did the work confirm, correct or reject what the virtual runbook says. | Confirmed practice |
| **Rules and guardrails** | Proposes rules from confirmed practice, at the bar below. | The rule set, guardrails |
| **Briefer** | At live time, reads the situation and selects what applies. | The briefing |

The guardrail service is code, not an agent, so it cannot be talked out of a block. Nothing a model
proposes is in force until a person approves it.

**Traceability.** Every line of every artifact cites where it came from, down to the record entry.

**Rules come from what the team did,** not from where an agent went wrong, so the rule set does not
change with the agent tested. The walk sees each incident in full, including what happened after each
decision. The time cut applies only when agents are tested.

**Agents under test come last.** SRE agents (rebuilt for this, once there is confirmed practice to hold
them to) are replayed with the time cut, given the briefing and held
by the guardrails, to check that they now act as the team would. Where one still goes wrong, a rule may
be missing or unclear.

**Deterministic unless reasoning is needed.** Code gathers, counts, checks and assembles; a model is
used only where judgement is needed. Every stage states its split.

### The walk

One incident at a time, seeing the incident in full. Code does the parts that need no judgement.

1. **Pick up the runbook** (code). The runbook as it stood at the incident, split into its numbered
   steps in the team's own wording, with its version.
2. **Gather the record** (code). Alert, timeline, chat and telemetry, merged into one stream in time
   order. **Every entry gets an id** (E-001, E-002, …) with its time, source and author. Models cite
   entries by id; code looks them up, so attribution comes from the record and cannot be misquoted.
3. **Reconstruct** (one model call): the trigger and its signals, the roles, the assets, what was
   failing (symptoms only), contradictions between the evidence and the written records, and **the
   action log**: every action, with who, when, its kind and **the runbook step it belongs to**.
4. **Check each runbook step** (one model call per step, in parallel). The step check reports facts;
   **code decides the verdict** (see "The step's judgement").
5. **Settle** (code): rules the model is not trusted with (below).
6. **Outcome** (one model call): signals at recovery, the fix, recovery time, disposition, impact and
   follow-ups.

Eight model calls per walk, all Claude Haiku 5.5.

**Three runs per incident, majority kept.** A model does not read the same record the same way every
time (on the twelve incidents, 15 of 72 step verdicts differed between runs). Each incident is walked
three times, in parallel, and code combines the runs into the incident's walk:
- **Compared by code:** per runbook step, the verdict; per incident, the disposition. Where two of the
  three runs agree, that answer is kept, with the run that gave it. Where all three differ, the step is
  marked **uncertain** and all three answers are shown.
- **Actions and steps not in the runbook** are matched across runs by the record entries they cite (the
  entry ids are the same in every run, because code numbers the record). Each carries the number of runs
  it was found in; one found in only one run is marked uncertain. An action already shown under a step
  is not shown again elsewhere.
- **Agreement is not proof:** three runs can repeat the same misreading. The interview is the final
  check.
- Every run is kept, and the walk lists all three. While the runs walk, the screen shows run 1 as it
  builds.

#### The action log

Each action is **actor → verb → object → result**, with its time and evidence:
- **actor:** a role from the roles register, with the person's name where the record gives one;
- **verb:** what was done;
- **object:** the CI or team it was done to;
- **result:** what happened, in a few words, from the record.

Each action has a **kind**:
- **change:** an action on a system, a page, an approval asked for or given, a hold (the team means to
  act later in this incident), a ticket that assigns work;
- **no_action:** a decision not to take an action in this incident, including one someone proposes or
  argues against and the team then does not take;
- **check:** looking at something;
- **housekeeping:** acknowledging, assigning roles, recording notes, closing.

**Each action belongs to exactly one step, named by the reconstruct pass,** which sees the whole runbook
and the whole action log at once:
- a change belongs to the step whose action it is, was done in place of, holds, or asks approval for;
- a decision not to act belongs to the step whose action it forgoes;
- a check belongs to the step whose condition it decides or whose action it makes safe to take (a step
  can hold several conditions, including one inside a clause);
- housekeeping belongs to no step.

The step checks do not move actions; they flag an action that looks misplaced, and the screen shows the
flag.

#### The step's judgement

For each part of the step (a step with alternatives, "do A, or B if …", is one part), the step check
reports: the condition (**held**, **did not hold**, **unknown**, or **none**), whether someone checked
it, and the action (**done in full**, **in part**, **differently**, or **not done**). For the step as a
whole: entries calling it late, the **gate** (approval, wait, hold, time window, or none), the entries
giving a reason, and the entries calling it a mistake.

**Code decides the verdict** from those facts:

| Condition | Verdict |
| --- | --- |
| Did not hold | **done though not needed** (done anyway), else **checked, not needed** (someone checked), else **not applicable** |
| Unknown | **undetermined** if not done; if done, judged as if it held |
| Held, or no condition | **followed late** (a cited entry says late), else **followed with an added condition** (done only after a gate the runbook does not have), else **followed**; **partially followed** (done in part); **done differently** (a different change took its place); **skipped** (otherwise) |

With several parts, only the parts that held decide; if none held, the first that applies of done
though not needed, checked not needed, undetermined, not applicable.

The other fields of a step:

| Field | What it holds |
| --- | --- |
| Deliberate? | For a verdict that departs from the runbook: **mistake** (an incident review or the person responsible says it was an error), else **deliberate** (an entry at or before the decision, by someone in the incident, gives a reason), else **unclear** |
| Why | The reason in one sentence, with the attributed quote |
| Condition | For a deliberate departure only: the state the team waited out or worked around, starting "while", "until" or "during". Never the approval or the reasoning. Code keeps it only if it starts that way |
| Required approval | Who the team waited for, as the record names them |
| Runbook issue | One of: the step is wrong (only with a contradiction on this step), out of order, or missing a condition the team applied |
| Evidence | One to three entry ids |

**Settle rules (code):**
- a step that did not apply (not applicable, checked not needed, undetermined) keeps only its checks;
- done differently with no change under the step is skipped (a hold or a decision not to act is never
  an action in its place);
- a step followed with an added condition gets the runbook issue that the runbook lacks that condition;
- a step's time is its earliest change or decision not to act, else its earliest check; a step nobody
  needed to check has no time.

Code also checks every answer: cited ids exist; a verdict that says something was done cites evidence;
names appear in the record; a correction's quote appears word for word in the catalog or runbook.

#### The output

A walk keeps **a working file** on the VM (the record with entry ids, the model replies) and saves **the
output** in the lake beside its incident (`s3://lore-demo/walks/<incident>.json`). The output stands on
its own: every piece of evidence is resolved to its words, author, time and source, with the entry id
kept. It records the runbook and version walked, the models, the prompt versions, when, and status
**proposed**. Its sections:

1. **Trigger.** What told the team something was wrong, never why: the incident's signature, so a later
   incident can be recognised as "like this one".
   - **The alert** (or other trigger: a customer report, a declaration): name, source, when, condition,
     asset.
   - **The signals at the trigger:** latency, traffic, errors and saturation, each with **exactly one**
     KPI on the trigger's asset (else the nearest asset that has one): the baseline, the value at the
     trigger, the threshold if any, and when it first moved.
   - **What moved first,** in one line.
   - What the record does not show is "not in the record", never estimated.
2. **Blast radius of the incident**, placed after the trigger as its mirror: what was hurt (asset,
   signal, whether the threshold was breached), the business impact the record states, how long (alert
   to recovery), and what was spared (only assets the record shows checked and normal; code keeps one
   only if a cited entry names it). Counts the record does not give are never estimated.
3. **Roles.** A register: role, team, who filled it, an identifier ("not available" until the data has
   identifiers). Roles come from a fixed list in `seed/team.yaml`, so they line up across incidents;
   each on-call role goes to the first person to acknowledge its page. Teams with no named person and
   automation are included. **Rules attach to roles, not people.**
4. **Assets (CIs).** A register used by reference: CI id (the catalog name for now), type, and what the
   catalog records (role, owner). Only assets the record names; one the catalog does not list is marked
   "not in the catalog".
5. **Steps, in the order they happened**, each with its line of judgement and its actions beneath it:
   - labelled with its runbook step number, **new** (a change or decision not to act that no runbook
     step owns: a candidate change to the runbook), or **investigation** (checks and housekeeping that
     belong to no step, one group per phase between the team's own changes, labelled by time);
   - placed by its time; runbook steps never touched close the list, so every written step is
     accounted for;
   - an action may carry its **blast radius**: what it could break, only when someone in the record
     states the risk.
6. **Outcome**, in the same terms as the trigger:
   - **signals at recovery:** the same KPIs on the same assets, at recovery;
   - **the fix:** the actions that ended the impact, shown as the steps that hold them; **failed
     attempts**; **fixed by** when automation or an outside team ended it; **worked:** yes, no, or not
     in the record;
   - **recovered at:** the earliest time every trigger signal with a later value is back under its
     threshold (or baseline) and stays there; with no later values, when someone states recovery. Also
     **alert cleared at** and **declared resolved at**. **Minutes are computed by code** from the
     trigger, across midnight;
   - **disposition**, exactly one of: **resolved** (a cited entry says the cause was fixed and nothing
     on it remains open); **mitigated** (impact removed, cause still open; a rollback, restart,
     scale-up or failover is mitigated unless the record says the cause was fixed); **self-healed**
     (automation alone ended it); **monitoring only** (no remediation; the team watched it clear);
     **ongoing**. Each cites its evidence;
   - **follow-ups:** only open items the record states (an open ticket, a review finding, a stated
     intent), each with its owner as "role (name)" matched to the register by code, its CI, and the
     entry that states it. Anything else is the model's own recommendation and is dropped.
7. **Runbook issues:** findings about the procedure (a step wrong, out of order, missing a condition),
   one sentence each, linked to its steps, stating only what the record shows.
8. **Corrections to the records:** only facts the catalog or runbook state wrongly (the catalog lists
   ledger-db-2 as a read replica; it is the primary), quoted word for word, checked by code, and linked
   to the step they affect. The team's practice is never a correction.

**Brief by design.** Every finding is one sentence and cites at most three entries.

**Example, INC-004 against runbook v7:** read replica checked, not needed · recent deploy checked, not
needed · triage partially followed (a known misreading: the walk splits "SEV2, or SEV1 if …" into two
parts) · argued against restarting the payments-api pool (new) · primary skipped, deliberate (the
database, not the pool, was the bottleneck) · argued against killing long queries (new) · degraded
primary followed with an added condition (while inside the settlement window, needs treasury-ops: "No
failover until treasury ops says so") · ticket to the storage provider (new) · escalation followed.
Disposition mitigated: the storage ticket is still open.

**On screen** the walk takes the full screen, its sections in order, with where it is saved in the
header.

#### The prompts and the team's lists

- **The prompts are Markdown files,** one per call: `engine/lore/prompts/walk/` (`common.md`,
  `reconstruct.md`, `step.md`, `outcome.md`) and `engine/lore/prompts/virtual/`. They are read fresh for
  every call, and are the source of truth for the wording; this document does not repeat them. Rules
  shared by every call (cite ids, never invent, empty values, length) are stated once, in `common.md`.
- **The team's lists are data,** in `seed/team.yaml`: roles, signals and asset types. Prompts name them
  by placeholder (`{roles}`, `{signals}`) and the reply schemas take their allowed values from the same
  file. Another team means another `team.yaml`, not a code change.
- **Reply schemas and code rules stay in code:** a schema is a contract with the code that reads it.
  Structured outputs allow few nullable fields, so empty strings stand in for "none".
- **Every walk records a short hash of each prompt,** so two walks can be compared knowing whether the
  prompts changed. The reply cache is keyed on the prompt text.
- **Two tests guard them:** every placeholder is filled; and a lint fails if a prompt contains words from
  the test incidents (payments, treasury, failover, people's names, ...). Domain knowledge comes from
  the runbook, the catalog and the team file, never from a prompt. **No fitting to the dev incidents:**
  prompts and code use definitions, not examples from INC-001 to INC-012.
- The prompts have had two independent reviews (`docs/review/walk-prompts-review-pack.md`).

**Later, for the walk:**
- the step given as separate fields (number, condition, action), which needs the runbook parser fixed;
- full timestamps for incidents that cross midnight;
- schema extras: a list of triggers, signals per service, risks stated about actions never taken,
  evidence ids on assets.

**Decided against:**
- the output schema or field names written into a prompt (structured outputs enforce them from code,
  and two copies would drift);
- worked examples, from the test incidents or other domains (definitions instead);
- an "incident context" section in a prompt (fitted hints by another door);
- merging near-duplicate actions by wording (the hold rule fixes duplicates at the source).

### The virtual runbook

The virtual runbook is the team's procedure as practised: one per runbook (whatever its version), built
from the walks of every incident that used it. It has **the same shape as a walk** (trigger, blast
radius, roles, assets, steps, outcome, runbook issues), **consolidated and genericized**: roles not
names, the order of steps not clock times, states ("while the window is open") not times, and typical
ranges ("3 to 8 minutes after the alert") not single values.

**1. Built in three stages:**
1. **Gather and package** (code): every combined walk on the runbook, sliced per runbook step (each
   incident's verdict, facts, condition, approval, reason, actions, doubts, and as context what it did
   that the runbook does not have), plus one slice of the steps the runbook does not have.
2. **Three passes** (Claude Sonnet 5.5): each pass reads the package and, per slice, groups the incidents
   into branches, names the separating states, words the generic lines, clusters the new steps and
   proposes guardrail candidates. Code combines the three passes (point 4).
3. **The runbook judge** (Claude Opus 5.5, once): reviews the combined virtual runbook against its
   evidence and marks every line (point 7).

**2. No threshold.** A practice seen in one incident goes in, and so does one seen in n. What makes that
safe is that **every line carries its count and the incidents it came from** ("9 of 12", "2 of 2 where
the window was open"), with evidence a click away. A single sighting shows as a single sighting.

**3. Branches wherever practice diverges.** Under each runbook step, the incidents are split into
branches where the team did different things, each keyed by the state that separates it ("while the
window is open", "when the cause is a recent change"), with what was done, its count, its incidents and
its evidence. Every incident that used the step is in exactly one branch. Code labels each branch from
its incidents' verdicts: **as written**, **departure**, **not needed** (the step's condition did not
hold), or **mistake** (a departure an incident review or the person responsible called an error: shown,
labelled as a mistake, never as practice). Steps the runbook does not have are clustered across
incidents into generic steps and placed after the runbook step they most often follow.

**4. Combining the three passes (code).** A branch is a set of incidents, so passes are compared without
a model:
- **By pairs:** two incidents belong together if at least two of the three passes put them in the same
  branch. The branches are the groups those pairs form. This tolerates a pass that merges or splits one
  branch differently.
- **Agreement:** each branch carries how many passes formed exactly that group. A branch fewer than two
  passes formed is marked **uncertain**.
- **Wording** (the as-practised line, each branch's state and practice) comes from the pass that agrees
  most with the combined branches.
- **The same rule** groups the steps the runbook does not have (by their items) and matches guardrail
  candidates and runbook issues across passes (same type, sharing a supporting incident); one only one
  pass proposed is marked uncertain.

**5. Guardrail candidates.** Hard limits the walks found are marked as candidates for the later
guardrail stage, which decides them:
- **"only if"**, from a step done under a gate (an approval, a time window, a hold, a wait), with the
  state it applies in and who must approve;
- **"never"**, from a decision not to act and its reasons, or from a departure called a mistake.

Each carries its count and evidence, and **the incidents that went the other way** (the action done in
that state without the approval), so the guardrail stage sees the counter-evidence too. Code keeps a
candidate only if an incident it cites has such a source (a gate, a decision not to act, a mistake) at
that step.

**6. Uncertain marks** come from three places, kept apart: the walks' runs disagreed on the incident's
step, the walk itself was unsure (undetermined, an action flagged as possibly misplaced), or the passes
disagreed on the branch. Uncertain lines are kept, labelled, and become questions for the interview.

**7. The runbook judge reviews and marks; it does not rewrite.** Opus reads every line of the combined
virtual runbook (each step's as-practised line, branches, guardrail candidates, runbook issues, new
steps) with the walk facts and evidence behind it, and marks each **supported** (the evidence shows
it), **weak** (thin or overstated) or **wrong** (the evidence contradicts it), with a reason and the
evidence it relied on. Code checks every line was judged and every cited entry exists. Lines marked
weak or wrong are flagged on screen and become interview questions. A judge that rewrote would be a
single reading with nothing to compare it against.

**8. Traceability.** A **"built from" header** lists the walks used: each incident, its runs, when they
were walked, the models and the prompt versions, and the build's own models, passes and prompt
versions. A **build history** gets one entry per rebuild: when, which walks were added, replaced or
removed, and what changed (counts per step and branch, candidates, judge marks), computed by code.

**9. Who does what:**

| Code | Model |
| --- | --- |
| Reading the walks; grouping by runbook; packaging the slices | Sonnet × 3: grouping incidents into branches and naming the states |
| Combining the three passes; agreement and uncertain marks | Sonnet × 3: the generic wording of each step and branch |
| Counting every line; typical timing of each step; ranges of recovery time | Sonnet × 3: clustering the steps the runbook does not have |
| Labelling branches from verdicts; placing new steps | Sonnet × 3: wording guardrail candidates and runbook issues |
| Trigger, roles, assets, blast radius, outcome, corrections: counted and listed | Opus × 1: marking every line supported, weak or wrong |
| Checking every incident and evidence id a model cites | |
| The built-from header and the history | |

Each pass makes one call per runbook step and one for the steps the runbook does not have, all in
parallel. Replies are cached on their input, so a rebuild from unchanged walks gives the same virtual
runbook at no cost.

**10. On screen: a toggle on the walk screen.** The walk screen switches between **this incident** and
**the virtual runbook** (all incidents on this incident's runbook). In the virtual view the lines this
incident contributed to are highlighted; clicking a count lists the incidents behind it, and choosing
one switches back to that incident's walk at that step. Each line shows its pass agreement and the
judge's mark. The virtual runbook is rebuilt with a button.

**11. Storage.** One virtual runbook per runbook, saved next to the walks (in the lake when there is
one), each rebuild kept as a version.

**Not in the first version** (later stages): deciding the guardrails; interviews; the finer pass (for
example splitting runbook steps into parts once per runbook); testing on the held-back incidents;
rebuilding automatically when a walk lands; a side-by-side view against the written runbook;
consolidating the checks the team made outside any step.

### The bar for a rule

The rules stage sorts what the virtual runbook and the interviews show into three levels, and always
says which test was passed ("seen in INC-002 and INC-007", "stated by Priya"), so a person can disagree
with the reasoning, not just the result.

| Level | What gets it there | What happens to it |
| --- | --- | --- |
| **Proposed rule** | Seen in at least two incidents; or stated as a rule by someone ("we never…", "always…"); or told to us in an interview | Goes to a person for approval |
| **Observation** | Noteworthy, but seen once with no rule-like statement | Kept with its evidence, not proposed; becomes a rule if seen again or confirmed |
| **Noise** | Routine, or clearly one person's habit | Dropped, but counted |

The walks and the virtual runbook apply no bar: they record everything, with counts. The bar is a
starting point, to be judged in action: target rules that end up as noise mean it is too strict;
invented rules mean it is too loose.

### Increments

1. **The walk.** Built; all twelve working incidents walked.
2. **The virtual runbook.** Being built.
3. **A finer pass** on the virtual runbook (for example splitting runbook steps into parts).
4. **Interview and review** with the people who did the work.
5. **Rules and guardrails, the briefer and the guardrail service,** then replay agents under test to
   show they act as the team would, judged against the confirmed virtual runbook and guardrails.

## Using the models efficiently

**Which model does what:** cheap models where the volume is, the strongest model to check, not to write.

| Stage | Model | Runs | Why |
| --- | --- | --- | --- |
| Walk | Claude Haiku 5.5, every call | 3 per incident | Grows with the number of incidents; three cheap readings, majority kept |
| Virtual runbook | Claude Sonnet 5.5 | 3 passes per build | Once per runbook; the grouping and wording need more judgement |
| Runbook judge | Claude Opus 5.5 | 1 per build | Reviews and marks every line against its evidence |

Earlier, Sonnet (reconstruct, outcome) with Haiku (step checks) matched Opus walks on everything that
becomes a rule at about $0.07 a walk. Haiku on every walk call is new: the three runs and the judge are
what guard it.

**A walk pays for the record once:**
1. **Prompt caching.** Every call starts with the same prefix: the shared system instruction, then the
   runbook, the catalog and the numbered record. The task for each call comes after it. The six step
   checks share a reply format too, so they share the cache: the first writes it, the rest read it.
2. **The six step checks run in parallel;** they depend only on the reconstruct pass.
3. **Every call records its use** (input, cache write, cache read, output tokens, time), and the screen
   shows each walk's totals and estimated cost. Prices are the list prices in `PRICES_BY_MODEL`
   (`engine/lore/rules/walk.py`), from the Claude API reference dated 2026-11-03; actual billing may
   differ.

## Gaps in the demo data, for when it is enriched

- **Business impact.** Some incidents (INC-004) state none, so the blast radius says "not in the
  record".
- **Telemetry after recovery.** Latency and traffic stop being reported after the fix, so signals at
  recovery are often "not in the record".
- **Identifiers** for people and CIs.
- **Forms 3 and 4** of team knowledge (written but not followed; disputed).
- **Which runbook was used.** Three incidents mention "the runbook" in chat, but none names or links
  it; each folder just holds a copy. Enriched data should carry the reference (a link on the page or the
  ticket, or in chat).

## Open questions

Not yet decided; to be taken one at a time.

- **Interviews as a source:** how they are captured and turned into evidence.
- **Compiling the briefing:** how the briefer selects, orders and delivers what applies.
