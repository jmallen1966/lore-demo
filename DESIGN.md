# Lore: design

This document records the current design, one agreed decision at a time; anything not yet decided is under "Open questions" and is not built. The
history of how a decision was reached is in git, not here.

## Purpose

Lore builds a **rule set** that an agent can use to govern its own actions during an incident. It does
this by replaying past incidents from triage onwards and reading their sources: chat, timelines,
telemetry, runbooks and, later, interviews with the people who worked them.

The rule set is the product. Agents are its consumers, and replaying agents against past incidents is
how we check that the rules work. Comparing one agent with another is secondary.

## Where it ends up: rules, runbooks, briefings, guardrails

This is the target the pipeline builds towards. The virtual runbook (below) is the base; rules and
guardrails are proposed from it once it has been compared with the written runbook and reviewed by people.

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

## Ingest: replaying flows into the lake

Ingest is driven from an **ingest panel**, one stage at a time, each re-runnable. Everything after ingest
works from the lake.

| Zone | Path in the lake | Holds |
| --- | --- | --- |
| The source (faux ServiceNow, for the demo) | `sources/servicenow/incidents/<number>.json` | The tickets as ServiceNow holds them |
| Incidents | `incidents/<number>/` | One folder per incident: `ticket.json` (the ticket exactly as pulled, with its trigger statement and vector), `itsi.json`, `pagerduty.json`, `slack.json`, and `manifest.json` (the ids followed, when each was fetched, any link that could not be followed) |
| Incident summary | `incidents/<number>/summary.json` | The first pass: a structured record of the incident, one JSON object with every fact cited (`record`, and as text in `summary`) |
| Incident groups | `groups/<name>-<id>/` | One folder per saved group, as `incidents/<number>/` is per incident: everything the later steps make for the group lives with it. `group.json` (members, label and sentence, the likeness used, the incidents selected, when, and the group's **vector**); `briefs/brief-<time>.json` (the second pass: the briefs, one file each, the newest being the latest); `virtual-runbooks/virtual-runbook-<time>/` (one folder per virtual runbook build: the brief it used, its three parts and the consolidated runbook). Later steps add theirs here (the comparison with the written runbook, the review) |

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
   - **This is the first stage of the Virtual runbook tab,** not a page of its own: finding the group is how
     summarizing begins. The selected group's table has a checkbox per incident (all ticked by default,
     with select and deselect all) and a column showing whether each is summarized yet.
   - **Moving the slider is exploring; only what is built is saved.** **Build virtual runbook**
     saves the group in its own folder, `groups/<name>-<id>/group.json` (the group's members, label and
     sentence, the likeness used, the incidents selected, when, and its vector); then it summarizes any
     selected incident still lacking a summary and writes the group's brief (step 3) into the same folder,
     then its virtual runbook, in one run (the virtual runbook, "On screen"). Saving the same group again
     updates its folder; any number of groups can be saved, each with its own briefs and builds. **A group's folder is named in English plus its id,** for example
     `groups/database-connection-pool-exhaustion-708d1050/`: the English part is its label, lowercased and
     hyphenated, for people browsing the lake; the id is 8 characters from a hash of the members it is first
     saved with, and it is the group's for life. The name is set when the group is first saved and never
     renamed (a re-made label must not break links to its brief or its runbook); code finds a group by its id.
   - **A saved group's incidents can change; the group stays.** Incidents can be added to a saved group (a
     new one that started like it, or a group found by likeness that overlaps it, added into it) or left out,
     and it keeps its id, folder, label and history: its members grow, the ticked ones are what its runbook
     is built from, and its vector and graph links are made again (`incident_types.add_to`). Lore lists the
     ingested incidents not yet in a saved group whose vector is at least its likeness from the group's
     (`incident_types.suggestions`), marked new and unticked. Before 2026-11-19 a group's id came from its
     members alone, so adding an incident made a different group.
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
   - **The flow writes the group's brief** from the selected incidents' summaries, so it takes
     about a minute whatever the group (up to batching).
   - **Code does plumbing only.** It hands each incident's records to the first pass, labelled by
     kind (monitoring, ticket, paging, chat, never a product name); hands the summaries to the second
     pass; splits a group too large to read at once into fixed-size batches in stored order; and stores
     the results. No code-computed counts, order, timing, clustering or assembly.
   - **First pass, per incident (Claude Sonnet 5.5; `LORE_SUMMARY_MODEL`), made at ingest** (step 1). Sonnet,
     not Opus, decided from a blind test of both on the same four incidents: Opus was slightly better in
     all four (Sonnet made a few errors, one an invention), but neither dropped a core procedure fact, and
     this stage runs once per incident, so its cost multiplies; to re-test at volume
     (`docs/review/summary-model-test.md`). The flow only
     summarizes an incident whose summary is missing or out of date. Structured prose under twelve headings (records;
     how it started; who and what was affected; severity and communication; who responded; timing,
     conditions and context; what happened, in order, as one interleaved spine of checks, actions, waits,
     decisions and monitoring changes; decisions and why; what was needed, with commands quoted exactly and
     any written procedure a responder referred to; cause as stated; how it ended; anything else notable).
     Every statement cites (record kind, time); reasons, roles and causes only as stated; inferences
     labelled; values quoted exactly; "did not" kept apart from "not mentioned".
   - **Second pass, per group (Claude Opus 5.5; `LORE_BRIEF_MODEL`):** Opus because, from the same Sonnet
     incident summaries, a Sonnet brief dropped facts the summaries held (a responder's stated reason, a
     pre-failover check) and an Opus brief carried them into the runbook; the brief is one call per group,
     while the summaries, one per incident, stay on Sonnet. Prose under thirteen headings that mirror the first,
     plus open questions for the interviews and a catch-all. **No averaging:** every distinct behaviour with
     every incident that showed it, then the most common, naming the incidents; nothing no single incident
     did; a behaviour seen once still appears. Citations (incident, record kind, time) and values carried
     across exactly; incident lists never shortened. A group of one is not generalised. A large group is
     collated in batches under the same headings and merged by union.
   - **A responder's reference to a written procedure is noted,** as they said it, with its citation. The
     model never reads the runbook itself in this step.
   - **Extract each source, first (being tested; not wired in):** one model call per source of an incident
     (`source_extract.py`, `prompts/summarize/source.md`, Sonnet, `LORE_SOURCE_MODEL`), each handed one record as
     ingested with its kind and short label (monitoring `mon`, ticket `ticket`, paging `page`, chat `chat`), returning
     a structured extract of what that source says. Kept as `incidents/<number>/extracts/<kind>.json` with code checks:
     every citation uses the source's label, every envelope value cites a listed field path, and the events are
     counted against the manifest's entries. A second pass will stitch the extracts into the incident summary.
   - **The incident summary is a structured record** (`prompts/summarize/incident.md`): one JSON object in a fixed
     shape, every fact cited to its source entry, gaps given as a value with a reason. It is stored parsed
     (`record`, or null with the reason in `error`) and as text (`summary`, which the brief reads).
   - **Stored in the lake:** each incident's `summary.json` in its folder (the summary, the model, the
     prompt version, and a stamp of its records so it is redone only when they change); the brief in its
     group's folder (`groups/<name>-<id>/briefs/brief-<time>.json`, one file per brief, the newest being
     the latest), naming the incidents it covers and the summary stamps it was written from.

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
- **A runbook is used only at the end,** by the comparison with the virtual runbook. Building the virtual
  runbook never reads it.
- **Runbooks are searchable by vector.** Each runbook version gets a trigger statement written to the
  same template as the incidents' (what it is for, the kind of asset, the signals, the symptoms; one
  model call per version) and its vector, so runbooks and incidents compare directly. The search is used:
  - **at the comparison,** to choose the runbooks to compare the virtual runbook against: those the incidents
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

## The test data set

**Scenario.** Database connections running out on a payments service, in a small world of four
services, three databases and five teams. Eighteen incidents (INC0010001 to INC0010018 in the faux
ServiceNow); six are held back for testing (`data/holdout.yaml`) and not used during development.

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
Output is judged on its own terms (does the cited evidence support each line), by the comparison with the
written runbook, and by people in the review.
- The synthetic data was generated from a seed (`seed/incidents.yaml`, naming the rules planted in it).
  The seed stays in git as the record of how the data was made; nothing in the pipeline reads it.
- The incident packages hold only incident data. The loader opens only incident files, and a guard test
  fails if a package holds anything else.
- **The held-back incidents** are a list in `data/holdout.yaml`: which incidents are not used yet,
  nothing about their content.
- A real incident review, when the data has one, is incident data like the chat.
## The pipeline: from sources to live artifacts

The goal is artifacts useful in a live incident, holding both the written and the unwritten rules,
usable by an agent or by a human with a copilot, with guardrails any agent can call. Built simply, one
step at a time.

### The artifacts

1. **The virtual runbook.** One per saved incident group: the team's procedure as practised, as three
   artifacts: its gates, the runbook itself, and its audit (the reasons, open questions and coverage).
2. **The rule set.** Small rules people approve, from the virtual runbook once it has been compared with
   the written runbook and reviewed; guardrails are the rules marked "never".
3. **The briefing.** For a live incident: what applies right now at this step, and why.
4. **The guardrail service.** A check any agent calls before it acts ("may I fail over payments-db
   now?"), answering allow or block with the rule behind the answer.

### The stages

| Stage | Does | Produces | Status |
| --- | --- | --- | --- |
| **Ingest** | Pulls each incident's records, fingerprints how it started, summarizes it | An incident folder with its summary | Built |
| **Group** | Groups incidents that started alike; a person saves a group | A group folder with its vector | Built |
| **Brief** | Collates the group's incident summaries | The brief | Built |
| **Virtual runbook** | Extracts the gates from the brief, writes the procedure as practised from the brief and the gates, then audits it | The gates, the runbook, the audit | Built |
| **Compare** | Reads the team's written runbook for the first time and marks where practice differs | The comparison | Next |
| **Review** | People who did the work confirm, correct or reject; the open questions are the agenda | Confirmed practice | Later |
| **Rules and guardrails** | Proposes rules from confirmed practice, at the bar below | The rule set, guardrails | Later |
| **Briefer** | At live time, reads the situation and selects what applies | The briefing | Later |

The guardrail service is code, not an agent, so it cannot be talked out of a block. Nothing a model
proposes is in force until a person approves it.

**Traceability.** Every line of every artifact cites where it came from, down to the record entry.

**Rules come from what the team did,** not from where an agent went wrong, so the rule set does not
change with the agent tested.

**Agents under test come last.** SRE agents are replayed with a time cut, given the briefing and held by
the guardrails, to check that they now act as the team would. Where one still goes wrong, a rule may be
missing or unclear.

**Code and models.** Code gathers, links, checks and stores; summarizing, the brief, the gates, the
runbook and the audit are model passes alone, with no code-computed counts, order or assembly in them.

### The virtual runbook

The team's procedure **as practised** for one saved incident group, built from one of its briefs in
three parts, each one model pass (Opus) run in this order, and joined into one consolidated runbook.
Each prompt is that part's full specification.

1. **The gates** (`engine/lore/prompts/gates/extract.md`). From the brief: the constraints responders
   hold to, as YAML. A constraint is a **never** or an **approval** (an action allowed only with a recorded
   approver, inside a recorded window or state), and only where the brief records someone saying it. An
   instruction scoped to one diagnostic path, including a prohibition cut out of a redirect ("don't do X,
   do Y instead"), is a **decline** for that path, not a constraint. Every constraint is a `candidate`
   until a person approves it. The YAML also lists conflicts (a constrained action performed against its
   constraint) and gaps.
2. **The procedure** (`engine/lore/prompts/procedure/write.md`). From the brief and the gates: what a
   responder paged into a live incident reads top to bottom and acts on.
   - **Layout:** a version line (group, brief version and incident count, gates version, runbook
     version), then when it applies; constraints (the gates reproduced word for word, marked "not yet
     approved" until they are); roles; severity and communication; before you start; triage; decide; act
     (one subsection per branch); if it doesn't resolve (only when shown); closing; not recorded.
   - **Every path out of the decision is a branch,** its condition tagged `stated` (someone gave it as
     the reason to take that path) or `observed · N of M`. A declined action is a `Do not:` line in its
     branch, never a constraint. A `Gate:` line goes only in the step that performs the gated action.
   - **Steps** carry an identifier (never the same as a gate's), `N of M`, and who did them: the role
     stated in that incident, or "actor not recorded". Provenance lives in tags and the not-recorded
     list, never inside an instruction.
   - **No people's names, dates, clock times of past events or incident identifiers.**
3. **The audit** (`engine/lore/prompts/audit/audit.md`). From the brief, the gates and the procedure: it
   reports and corrects nothing. A. why, for every step, branch, decline and constraint;
   B. written procedures referred to, and whether they were followed; C. open questions by who can answer,
   naming people (the interview agenda, and the only place names appear); D. coverage, and the gaps no
   one could close by being asked; E. every place the runbook or the gates do not match the records or
   each other.

- **Each build is a folder of its own,** named by when it was built and never changed afterwards:
  `groups/<group>/virtual-runbooks/virtual-runbook-<time>/` holding `brief.json` (a copy of the brief
  used), `gates.json`, `procedure.json`, `audit.json` and `virtual-runbook.md`. No version numbers: the
  newest folder is the latest.
- **A part can be written new or taken from an earlier build,** only where it was built from the same
  inputs: the gates from the same brief, the procedure from the same gates, the audit from the same
  procedure. A part taken over keeps its own id and time (`gates-<time>` was written by the build of that
  time), so the folder shows where each part came from without a separate manifest.
- **The consolidated runbook** (`virtual-runbook.md`) is joined by code, each part unchanged: a header
  naming the build, the brief and its incidents, then three labelled sections in this order, **Procedure**,
  **Gates** (the YAML as extracted) and **Audit**, each with the part's id, its model and, if it was taken
  from an earlier build, which one.
- **Code does plumbing only:** it copies the brief in, runs or copies each part, refuses parts that do not
  fit together (never fixes them), checks the procedure for incident identifiers (shown, never fixed), and
  joins the consolidated runbook. Model replies are cached on their input, so gates extracted again from
  an unchanged brief, prompt and model are the same reply.
- **On screen: the Connect tab and its Capture page.** **Connect** (`#/connect`) is the grouping: a live likeness
  slider regrouping every incident into a table of groups (see "The catalogue"). Choosing a group's row opens its
  Capture page. A group not yet a type opens unsaved (`#/capture/new`), and is saved
  as a type (the model names it) only when **Capture** is pressed, so a stray click saves nothing.
  **Capture** (`#/capture/<id>`, under Connect) is one type: its name with a menu (rename, merge, split, place incidents, rebuild
  the index), a bar with its incidents and one button, **Capture**, which runs the whole chain as one run of
  the AI framework, `build-virtual-runbook` (`virtual_runbook.update`): the incident summaries, the brief, the
  gates, the procedure and the audit, joined into a new build. Every build reads all the type's ticked incidents
  (no previous build's parts are carried into it), and writes again only what changed: a summary when its records
  changed, the brief when the summaries behind it changed (`summarize.current_brief`), and a new build only when
  the newest is not from that brief. When nothing has changed the button reads **Up to date**
  (`virtual_runbook.freshness`, no model call), with **Capture again**. A progress line follows the steps. Below, the
  incidents (folded until opened, to change which are included) and the type's runbook, one artefact at a time: a
  build dropdown and buttons for the incident summaries, the brief, the guardrails, the playbook, the audit and the
  full runbook. (Incident groups and Virtual runbook were tabs until 2026-11-19; `#/types`, `#/runbook` and
  `#/playbooks` open Connect.)

### The rules every artefact keeps

The four prompts that write what a responder acts on, the gates, the procedure, the audit and the expert interview,
share one set of rules, `prompts/rules.md`, read at the top of each: no people's names; no times or dates of past
events, while keeping the times a responder acts on (windows, schedules, cut-offs); system names exactly as given;
numbers only where a responder acts on them; reasons in reported speech; say only what the input shows. Each prompt
keeps only its own job's rules (the audit, for one, allows names in its interview agenda). The working prompts (the
trigger statement, the type label, the incident summary, the brief and the merge) keep their own rules, which
differ on purpose: a summary keeps names and cites times. Changing rules.md changes all four prompts, so the next
Capture writes those parts again.

### The artefact life cycle

The guardrails and the playbook of every build carry a label: **Draft**, **In review** or **Approved**
(`engine/lore/engine/lifecycle.py`). The summaries, the brief and the audit are working material, kept but never
labelled.

- Everything Capture writes is Draft, and so is everything built before the life cycle.
- Starting an expert interview moves a build's guardrails and playbook to In review. At its end the expert approves
  them, and they are Approved; if not, they stay In review, and the interview resumes later.
- The newest Approved version of each is the one that is used; a draft never reaches people or AI assistants.
- Builds are never moved or changed. The labels are a log in the type's folder, `lifecycle.jsonl`, one line each
  time a label changes: which build, which artefact, the new label, who, when and why. The current label is the
  last line for it, Draft when there is none. An approval names who approved.
- On screen, each build in the viewer's dropdown shows its playbook's label, and the guardrails and the playbook
  each show their own.

### The expert interview

Step 4, Ask the experts: a conversation between an expert who has handled incidents of one type and an AI
interviewer, Lore's first agent (`engine/lore/engine/interview.py`, prompt `prompts/interview/interview.md`,
`LORE_INTERVIEW_MODEL`, Sonnet by default: a conversation needs quick turns).

- The interviewer has read the type's brief, gate list, runbook and audit; the audit's open questions are its agenda.
  It asks one question at a time, shows an artefact beside the conversation when the expert asks, proposes a change
  when an answer calls for one (the exact wording now, the wording proposed, the reason), and saves it only once the
  expert confirms. Its tools: `show_artefact`, `propose_change`, `save_change`, `finish`. A change whose "wording now"
  is not found in the artefact, once, is refused and the interviewer asked to quote it exactly.
- Starting moves the newest build's guardrails and playbook to In review. Every confirmed change is a new build,
  named by time, holding the changed part and the rest as they were, In review.
- At the end the expert approves: Lore, in code, marks every guardrail entry `approval_state: approved` in a last
  build and labels its guardrails and playbook Approved, by the expert. Or the interview pauses, everything stays In
  review, and the expert resumes later where they stopped.
- Each interview is kept in the type's folder, `interviews/interview-<time>.json`: the expert, the build it started
  from, the conversation, the changes saved and its state. Every turn is one traced run, `interview-turn`, with a
  span per tool use; the system part of each call is cached.
- On screen: the **Ask the experts** tab (`#/experts`): the types with a playbook, then for one type the
  conversation on the left (a proposed change shown as was / now, with Yes, save it and Not like that) and the
  artefact viewer on the right, steered by the interviewer. The Capture page links to it.

### The catalogue

Every kind of incident in the history, found by Lore and reviewed by a person (`engine/lore/engine/catalogue.py`).
A type is a saved group: its folder in the lake (the record of truth), its label, its centre (the average of its
members' "how it started" vectors) and its likeness, the closeness an incident needs to belong.

- **Finding types is code, not AI.** Lore clusters the vectors of the incidents no type holds yet, at a likeness:
  it starts from the incident with the most others within the likeness, takes those within the likeness of the
  group's centre, sets them aside and repeats. Each cluster of two or more is proposed; an incident close to no
  other is left as a possible new type. The model writes a type's label and sentence only when a person accepts it.
- **An incident belongs to every type it is close enough to,** so types can share incidents. Placing incidents
  (**Place incidents**, and at the end of every pull for the incidents pulled) adds each one to every type it is
  within the likeness of; it never takes one out.
- **A person reviews:** accepts a proposed type, renames a type (its folder keeps its first name), merges another
  type into it (the merged one is marked `merged_into` and leaves the catalogue), or splits it by finding the
  types inside it at a tighter likeness and accepting them (each records `split_from`; the incidents it takes leave
  the type split, which is retired once it has none). A type formed again from members an old type had gets a new
  id.
- **The graph mirrors it:** a node per type with its centre, a `MEMBER_OF` link from each member, `SIMILAR_TO`
  links between members, and `MERGED_INTO` and `SPLIT_FROM` links between types.
- **The catalogue's rows:** each type's incidents, how many are new since its newest build, its builds, and how
  many of its incidents other types share; then how many incidents no type holds.
- **A large type's brief reads a representative set** (`catalogue.representative`): when a type holds more than
  `LORE_BRIEF_SAMPLE` incidents (20), the brief reads half the most typical (closest to the centre), a quarter the
  most unusual, and the rest the most recent, and its input says how many the type holds and how these were
  chosen. The brief records the incidents read and (`of`) all the type's incidents. A type no larger is read whole,
  as before.

### The bar for a rule

The rules stage sorts what the virtual runbook and the interviews show into three levels, and always
says which test was passed ("seen in INC-002 and INC-007", "stated by Priya"), so a person can disagree
with the reasoning, not just the result.

| Level | What gets it there | What happens to it |
| --- | --- | --- |
| **Proposed rule** | Seen in at least two incidents; or stated as a rule by someone ("we never…", "always…"); or told to us in an interview | Goes to a person for approval |
| **Observation** | Noteworthy, but seen once with no rule-like statement | Kept with its evidence, not proposed; becomes a rule if seen again or confirmed |
| **Noise** | Routine, or clearly one person's habit | Dropped, but counted |

The virtual runbook applies no bar: it records everything, with counts. The bar is a
starting point, to be judged in action: target rules that end up as noise mean it is too strict;
invented rules mean it is too loose.

## Which model does what

Decided by testing each stage's alternatives on the same input (`docs/review/virtual-runbook-design.md`,
`docs/review/summary-model-test.md`):

| Stage | Model | Runs | Why |
| --- | --- | --- | --- |
| Trigger statement | Claude Haiku 5.5 | 1 per incident | A short fixed template |
| Group label | Claude Haiku 5.5 | 1 per group, cached | A label and a sentence |
| Incident summary | Claude Sonnet 5.5 | 1 per incident | Opus was only slightly better, and this cost grows with every incident |
| Group brief | Claude Opus 5.5 | 1 per group | Opus carried facts a Sonnet brief dropped |
| Gates | Claude Opus 5.5 | 1 per build | Followed the prompt's format more closely than Sonnet on the same brief, for a few cents more |
| Procedure | Claude Opus 5.5 | 1 per build | The faults that reach a responder come from the writer; Opus fixed them |
| Audit | Claude Opus 5.5 | 1 per build | The user's choice when the audit became its own pass |
| Expert interview | Claude Sonnet 5.5 | 1 or more per turn | The user's choice: a conversation needs quick turns, and an interview has many |

Each is a setting (`LORE_TRIGGER_MODEL`, `LORE_TYPES_MODEL`, `LORE_SUMMARY_MODEL`, `LORE_BRIEF_MODEL`,
`LORE_GATES_MODEL`, `LORE_PROCEDURE_MODEL`, `LORE_AUDIT_MODEL`). Every model reply is cached on its input, so a rebuild
from unchanged input costs nothing. Every model is reached through the model route ("The AI framework").

## The AI framework

Lore's AI is built the way a company builds AI: on a framework, reaching the models by a route it chooses, every call
through one gateway. The code is laid out by the Architecture diagram's layers: `collection/`, `storage/`, `engine/`,
`communication/` and `observability/`.

- **The framework: LangGraph.** Each multi-step AI run is a graph, its steps in a fixed order: summarizing a group
  (the incident summaries, the brief, storing it) and building a virtual runbook (the gates, the procedure, the
  audit, joining and storing them). Code sets the order; the AI never chooses its next step. A single AI call (a
  ticket's trigger statement, a group's label) is not a run and goes straight through the gateway. The steps' own
  work, and the prompts, are unchanged by the framework (`engine/lore/engine/framework.py`).
- **The gateway: Lore's own.** The one door every model call goes through: the usage limit, saved replies (each job
  keyed on its version, model, instructions and inputs, the same keys as before the framework, so every earlier
  reply still counts), token counts, a run record beside each saved reply (the route and the trace it was made in),
  and retries (`engine/gateway.py`).
- **The model route: a setting.** `LORE_MODEL_ROUTE` is `anthropic` (the default: the Anthropic API) or `bedrock`
  (Amazon Bedrock, with `LORE_BEDROCK_REGION` and `LORE_BEDROCK_MODELS`, each model's Bedrock ID; none is guessed).
  Each route is a LangChain chat model; each job keeps the model chosen for it, and the route is only how it is
  reached. Effort and the reply format are sent as they always were, with no thinking or sampling settings added. The
  Bedrock route is built and tested without a model call; the demo has no AWS account to run it on
  (`engine/model_route.py`).

## Observability

Every layer of Lore reports traces, metrics and logs through OpenTelemetry, as service `lore-engine`
(`engine/lore/observability/telemetry.py`). Metadata only: names, counts, sizes, times, models, routes and outcomes;
never prompt or reply text, nor record contents, which stay in the lake. The Anthropic client's own span for each call
is held to metadata only too.

| Layer | What it reports |
| --- | --- |
| Communication | A span for every API call, with its status and time |
| Lore engine | One trace per AI run: the run, each step, each AI job (saved reply used or not) and each model call, in OpenTelemetry's generative AI conventions (`gen_ai.*`: model, provider, tokens, finish reason). Metrics: `gen_ai.client.token.usage`, `gen_ai.client.operation.duration`, `lore.ai.calls`, `lore.ai.jobs`, `lore.ai.retries` |
| Storage | `lore.storage.writes` and `lore.storage.written` (bytes) by lake zone; a span for each index rebuild |
| Collection | A span for each pull (counts of new, updated, unchanged and problem tickets) and each link followed; `lore.collection.records`, `lore.collection.links`, `lore.collection.problems`; a warning log for a pull that could not finish some tickets |

Where it goes is a setting. With `LORE_OTEL_ENDPOINT` set, Lore sends OTLP/HTTP to a Collector: here the Splunk
Distribution of the OpenTelemetry Collector (`deploy/otel/`, `docker compose -p lore-otel -f deploy/otel/compose.yaml
up -d`), listening on 127.0.0.1:4319. It stands in for Splunk Observability Cloud by writing what it receives to
`data/state/telemetry/collector/`, drops any message content should it ever arrive, and sends traces to the local
Jaeger (lore-coldstart's, UI on 127.0.0.1:16686) to look at. Connecting to Splunk Observability Cloud is the
Collector's realm, token and exporters, not a change to Lore. Without the endpoint, Lore writes the same signals
itself to `data/state/telemetry/`; `LORE_OTEL=off` records nothing (the tests run so).

**The Traces tab** (`#/traces`, a working tab after Virtual runbook, unnumbered) shows the traces: the recent runs and
pulls (API requests when asked for), each with when, how long, its model calls, saved replies, tokens and errors;
choosing one opens its timeline, each span a bar, and choosing a span shows what it recorded. The server reads them
from the trace viewer's query API (`LORE_TRACES_URL`, Jaeger's `/api/v3` by default;
`engine/lore/communication/routes_traces.py`), so connecting Splunk changes only that source. The status the app
polls and the tab's own reads are left out of the traces, so they don't bury the runs.

## Gaps in the demo data, for when it is enriched

- **Business impact.** Some incidents (INC-004) state none, so the blast radius says "not in the
  record".
- **Telemetry after recovery.** Latency and traffic stop being reported after the fix, so signals at
  recovery are often "not in the record".
- **Identifiers** for people and CIs.
- **Forms 3 and 4** of team knowledge (written but not followed; disputed).
- **Commands and tools.** The records name few tools and quote no commands or queries, so "Before you
  start" and the procedure's commands are mostly "not in the brief". Enriched data should carry what
  responders typed and which consoles they used.
- **Which runbook was used.** Three incidents mention "the runbook" in chat, but none names or links
  it; each folder just holds a copy. Enriched data should carry the reference (a link on the page or the
  ticket, or in chat).

## Open questions

Not yet decided; to be taken one at a time.

- **The comparison with the written runbook:** how it is matched to the group, and what it marks.
- **Generality:** the prompts were tuned on one group of four incidents; build other groups unchanged
  before tuning further.
- **Interviews as a source:** how they are captured and turned into evidence.
- **Compiling the briefing:** how the briefer selects, orders and delivers what applies.
