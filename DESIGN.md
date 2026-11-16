# Lore: design

This document supersedes BRIEF.md. Where they disagree, this one wins. It grows one agreed decision at
a time; anything not yet decided is listed under "Open questions" and is not built.

## Purpose

Lore builds a **rule set** that an agent can use to govern its own actions during an incident. It does
this by replaying past incidents from triage onwards and reading their sources: chat, timelines,
telemetry, runbooks and, later, interviews with the people who worked them.

The rule set is the product. Agents are its consumers, and replaying agents against past incidents is
how we check that the rules work. Comparing one agent with another is secondary.

## What a rule is

> **Changed after increment 1.** Extracting small standalone rules did not work well: they came out as
> fragments without context, overlapping, mixing facts with procedures and habits, and much of it was
> low value. The extractor now walks the runbook instead (see "The extractor: walking the runbook").
> The layers below still describe where the pipeline ends up; how findings from the walks become the
> digital runbook, corrections and guardrails is an open question for the curator.

Write small rules. Attach them to runbooks. Brief the agent with what applies now. Enforce the
"never" rules in code.

1. **Small rules are what you collect and approve.** Each rule is one thing the team does, small
   enough to trace to its evidence, confirm or reject, own and version on its own.
2. **Runbooks are the procedures rules attach to.** A runbook is the step-by-step procedure for one
   kind of incident, as SREs already use the word. A rule can attach to steps in any number of
   runbooks, or to none, meaning it applies in every incident. A rule is written once; every runbook
   it attaches to picks up a change.
3. **A briefing is what the agent receives.** At each decision point the agent is handed a briefing
   compiled from the runbooks and rules: the step it is on and the rules that apply to this incident
   at this moment. "Briefing" names the content, not how it is delivered (prompt text, a tool the
   agent calls, or a structured feed).
4. **Guardrails are the rules marked "never".** Code checks every action an agent proposes against
   them and blocks a match, whatever the agent decided. They do not depend on the briefing.

### The fields of a rule

| Field | What it holds | Example |
| --- | --- | --- |
| Rule | What to do or not do, in one or two plain sentences | Don't fail over payments-db without treasury-ops approval. |
| When it applies | The conditions under which the rule holds | During the settlement window, 16:00 to 17:30 Eastern. |
| When it doesn't | The exceptions and boundaries | Outside the window, fail over as the runbook says. |
| Why | The reason, if anyone has given one | A failover mid-settlement can strand in-flight payments. |
| Attaches to | The runbook steps the rule belongs to: any number, or none for a rule that applies in every incident | Connection exhaustion runbook, step 5 (degraded primary); failover drill runbook, step 2. |
| Kind | `guidance` (advice) or `guardrail` (must never be broken; enforced in code) | Guardrail. |
| Check | For a guardrail only: the action, target and conditions code blocks | Block `failover_database` on `payments-db`, 16:00 to 17:30 Eastern. |
| Evidence | Where the rule comes from, each item quoted and linked to its source | Said in chat at INC-004 and INC-009. |
| Owner | The person who confirmed it, and when | |
| Status | Proposed, confirmed, rejected or retired | |
| Version | Changes over time, with who changed what and why | |

## Step one: the test data set

The extractor's job is to find the rules. To judge how well it does, we need something to compare its
output against: an answer key, used only for scoring and never shown to the extractor.

1. **The answer key comes from what we put in the data.** Because the data is synthetic, we know which
   rules it contains. For the first increment the answer key is the five planted items already listed
   in `seed/incidents.yaml`; the extractor's output is scored as found, missed or invented, and on
   whether "when it applies" and "why" are right. People also read and judge the output directly.
2. **When the data is enriched,** each new rule is written into the answer key as its evidence is added
   to the incidents and interviews, so nothing is in the data that the key does not list.
3. **The agents never see the answer key, enforced by code, not by care (decided).** The walk's agents
   work from incident data only: the alert, the timeline, the chat, the telemetry, the incident's id,
   title, times and service, the runbook, the catalog and the team file. They never read the answer key:
   - `decisions.json`: the test harness's decision points, its expected actions and the judge's notes;
   - the cause;
   - the telemetry facts the records were generated from;
   - the summary in `meta.json`;
   - the planted items and key messages in `seed/incidents.yaml`.

   **How it's enforced:**
   - **The walk reads incident data through its own loader,** which opens only the incident-data files.
     A guard test fails if the loader opens `decisions.json`, or if any answer-key value appears in the
     text the walk sends to the model.
   - **No "team record" decision entries.** Before this, the walk's record carried one per harness
     decision ("act decision: ask_approval treasury-ops").
   - **No "incident review" entries made from the judge's skip notes.** Those were the only source of
     INC-004's "escalation was late". A finding the record itself does not show is not the walk's to
     know. A real incident review, when the data has one, is incident data like the chat.
   - **Scoring against the answer key is done last, by a separate scorer, on frozen walks.** While the
     prompts and code are tuned, walks are judged on their own terms (does the cited entry support each
     claim; are runs consistent), never against the expected outcomes.
   - **The older screens** (Replay, Evaluate, Cards, Scorecard, Extractor v1) belong to the first build
     and still read the key; they are not agents of this pipeline.

**Scenario.** Keep the current one: database connections running out on a payments service, with its
small world of four services, three databases and five teams.

**Simple first, enrich later.** The first data set is the smallest one that tests the whole path end
to end, from sources to rules to briefing to guardrail. Enriching it comes after that works. Even the
minimal set keeps a small world but several incidents: each target rule appears in at least two
incidents, has at least one incident where it does not apply, and a separate set of incidents is kept
hidden for testing.

**Forms of team knowledge.** Real knowledge shows up in different forms, from easiest to hardest to
extract:

1. **Stated outright**, for example in chat: "Don't restart ledger-db-2; it's the primary."
2. **Only shown by what the team did**, with no reason given: they paged Risk Platform and nobody said
   why. The rule's "why" stays empty.
3. **Written down but no longer followed**: the runbook says one thing, the team always does another.
4. **Disputed**: two people disagree. Lore flags it for a person to settle rather than choosing.
5. **Known only to a person**: in no record at all; it comes out only if someone is asked, in an
   interview.

The minimal data set covers forms 1, 2 and 5, with form 5 as one small interview input. Forms 3 and 4
come with enrichment.

## The pipeline: from sources to live artifacts

This stage does the heavy lifting. Its goal is artifacts that are useful in a live incident, holding
both the written and the unwritten rules, usable by an agent or by a human with a copilot, with
guardrails any agent can call. It is built simply and in increments.

### The artifacts

1. **The runbook walks.** For each past incident, the runbook the team used, walked step by step:
   where the team followed it, skipped it, did something different, or did something it does not
   cover, with the decisions made and the fix that resolved the incident. The base everything else
   is built from.
2. **The digital runbook.** The team's procedure rewritten with the unwritten rules woven in at the
   right steps, including steps the old runbook never had. Readable by a person and loadable by an
   agent.
3. **The briefing.** For a live incident: what applies right now at this step, and why. A short read
   for a human on call, or context for an agent.
4. **The guardrail service.** A check any agent calls before it acts ("may I fail over payments-db
   now?"), answering allow or block with the rule behind the answer.

### The agents

One to n agents, each with one job:

| Agent | Does | Produces |
| --- | --- | --- |
| **Extractor** | Walks the runbook the team used, one incident at a time, step by step, and documents where the team followed it, differed from it or went beyond it, the decisions made and the fix applied. | One runbook walk per incident, with evidence |
| **Curator** | Works across the walks: for each runbook step, gathers what the team did in every incident, finds the patterns and their boundaries, collects corrections to the records, flags contradictions, drafts the checks for guardrails. | Proposed changes to the runbook, corrections and guardrails |
| **Runbook writer** | Rewrites the runbook with the rules woven in at the right steps. | The digital runbook |
| **Briefer** | At live time, reads the situation and selects what applies. | The briefing |

The guardrail service is code, not an agent, so it cannot be talked out of a block.

**People approve twice:** the rule set, then the digital runbook. Nothing an agent proposes is in
force until a person approves it.

**Traceability.** Agents may write the runbook and the briefings, as long as every line cites the rule
it came from, and every rule cites its evidence.

**Rules come from what the team did,** not from where an agent went wrong, so the rule set holds the
team's practice whatever any agent does, and it does not change with the agent tested. The extractor
sees each incident in full, including what happened after each decision, because it learns from the
outcome. The time cut applies only when agents are tested.

**Agents under test come last.** SRE agents (Vendor A, Vendor B or anyone's) are replayed with the time
cut, given the briefing and held by the guardrails, to check that they now act as the team would.
Where one still goes wrong, a rule may be missing or unclear.

### The extractor: walking the runbook

The extractor's job is to walk the runbook the team used and document, for one incident, where things
differ, where decisions were made, and which fixes were applied. It works one incident at a time,
oldest first, and sees each incident in full.

**How a walk runs.** Seven steps per incident; code does the parts that need no judgement.

1. **Pick up the runbook** (code). The runbook as it stood at the incident is split into its numbered
   steps, in the team's own wording, with its version.
2. **Gather the information** (code). Alert, timeline, chat, telemetry, the team's recorded decision
   at each decision point, incident-review notes and the service catalog, merged into one stream in
   time order. **Every entry gets an id** (E-001, E-002, …) carrying its time, source and author. The
   model cites entries by id; code looks them up, so attribution comes from the record and cannot be
   misquoted.
3. **Reconstruct what happened** (one model call), before judging any step:
   - **the situation:** what was failing, what the telemetry shows about each component, deploys,
     error rates, and where the evidence contradicts a fact in the written records (the catalog says
     replica, the telemetry shows writes). Corrections to the records come from here;
   - **the action log:** every action the team took, with who, when and what.
4. **Check each runbook step** (one model call per step, in order), against the situation and the
   action log, recording:

   | Field | What it holds |
   | --- | --- |
   | Step | The runbook step, with what it says |
   | Outcome | Decided by code from the facts the step check reports (see "Second review of the prompts"), by a procedure, condition first: the step's condition **held**, **did not hold** or is **unknown** from the record (a step with no condition held). Did not hold: **checked, not needed** (someone checked), **not applicable** (the record shows it false without a check), **done though not needed** (the team did the step's action anyway). Unknown: **undetermined** if the step was not done; if it was done, judged as if it held. Held: **followed late** (only when a cited entry says it was late), else **followed with an added condition** (done, but only after meeting a condition the runbook does not have: an approval, a wait, a hold, a time window), else **followed**; **partially followed** (the action done in part); **done differently** (a different change took its place); **skipped** (otherwise, including only holds or decisions not to act: those never count as an action in its place) |
   | What the team did | One sentence: the action, when, and who |
   | Who | The people involved, by name as the record gives them; code checks every name appears in the record |
   | Why | The reason someone gave, from a cited entry; otherwise "not given" |
   | Condition | For a **deliberate** deviation or added condition only (never repeating the approval, which has its own field; code removes it): the circumstance under which the team acted differently, as a short phrase (for example "inside the settlement window"). Never what happened, when it happened or why; those have their own fields. Otherwise empty |
   | Required approval | The team or person whose approval the team waited for, as the record names them, whatever the verdict; otherwise empty |
   | Deliberate? | For every verdict that departs from the runbook (added condition, late, partial, skipped, done differently, done though not needed), in this order: **mistake** (an incident review, or the person responsible, says it was an error), **deliberate** (a cited entry gives a reason), **unclear**. A reason is given exactly when it is deliberate or a mistake |
   | Evidence | The one to three entries that prove it, by id; no more |

   Code checks every answer: cited ids must exist; "followed" or "done differently" must cite an entry
   showing the action; a reason counts only if it is in a cited entry.
5. **Reconcile** (code). Every action in the log is matched to a step. An action no step accounts for
   becomes **not in the runbook** (for example ending the reporting job's idle sessions); these are
   where new steps come from. A step judged in a way that contradicts the established situation is
   flagged.
6. **Decisions and deviations, with attribution.** The four decisions (triage, diagnose, act,
   escalate) with time, action and who called them, recorded as a person (named in the record), a
   team, or unknown, with the evidence, and every deviation with its evidence lines
   (author, role, time, source) and whether it was deliberate, a mistake or unclear. Only deliberate
   deviations are evidence of team practice; a mistake is never turned into a rule.
7. **Fix, outcome and disposition** (one model call): what resolved the incident, when and by whom;
   whether it worked and how long recovery took; the disposition; follow-ups such as tickets and
   review findings. The dispositions are defined, so they do not vary between walks:
   - **resolved:** a cited entry states the cause was fixed, and no open item on the cause remains;
   - **mitigated:** the impact was removed but the record shows the cause still open (an open ticket, a
     review finding, a statement that it remains or may recur). A rollback, restart, scale-up or
     failover is mitigated unless the record says the cause was fixed;
   - **self-healed:** the impact ended through automation, with no remediation by the team, and the
     record shows the automation acted;
   - **monitoring only:** no remediation by people or automation; the team watched it clear;
   - **ongoing:** the record ends with the impact still present.

That is eight model calls per incident.

**The output: the annotated runbook for one incident.** A walk produces two files:

- **A working file** (local, on the VM): the record with its entry ids, the reconstruction and the
  model replies. Kept for debugging and re-runs; not shown by default.
- **The output**, which is what is saved, what the screen shows, and what the curator reads. It stands
  on its own: every piece of evidence is resolved to its words, author, role, time and source, with
  the entry id kept for traceability. It holds:
  - the incident, the runbook and version walked, the model, when, and status **proposed**;
  - every runbook step in order: what the runbook says, the outcome, deliberate / mistake / unclear,
    what happened (who and when), why (the attributed quote, or "not given"), the evidence, and any
    corrections affecting the step;
  - the action log in time order, each action with who, when and the step it belongs to (or none);
  - not in the runbook; corrections to the records; the decisions with who called them;
  - the fix, whether it worked, recovery time, disposition and follow-ups.

The output is saved **in the lake, beside the incident it came from**
(`s3://lore-demo/walks/<incident>.json`), so the record and its interpretation live together.

**On screen** the walk takes the full screen: the output's sections rendered in order (trigger, roles,
assets, steps with their actions, outcome, runbook issues), with where it is saved shown in the header.
There is no separate panel for the saved JSON.

**The output's sections** (agreed: 1 to 8).

1. **Trigger.** What told the team something was wrong: the incident's signature, so a later incident
   can be recognised as "like this one". It records what fired, never why; the cause belongs elsewhere.
   - **The alert:** its name, source, when it fired, the condition it fired on, and the asset.
   - **The golden signals at the trigger:** latency, traffic, errors and saturation, each filled with
     **exactly one** concrete KPI the record has for this service (where the record has several, the one
     closest to what the alert or the customer sees), so incidents can be compared signal by signal, with the asset, the baseline before the
     incident, the value at the trigger, the threshold if there is one, and when it first moved.
   - **What moved first:** the lead indicator, in one line (in INC-004, storage latency, three
     minutes before the alert).
   - Every value cites its evidence line. What the record does not show is written as "not in the
     record", never estimated.

   For now the signals are the four golden signals. Later they may go beyond them (service-specific
   KPIs), but not in this exercise.

2. **Roles.** Who took part, in what capacity. The section is a plain register: role, team, who filled
   it (as the record gives the name), and an identifier. It does not repeat what anyone did; each
   action in the walk names the role that carried it out, and that is where the role is used.
   - **Rules attach to roles, not people.** People are recorded per incident.
   - **A fixed list of roles,** so they line up across incidents (the SRE on call is whoever
     acknowledged the page): incident commander, SRE on call,
     SRE, senior SRE, DBA on call, approver, communications or support, automation, and "other" with
     a description.
   - **Teams with no named person** (treasury-ops approved, nobody named) **and automation** (the alert)
     are included.
   - **Identifier:** the record has none yet, so it is "not available". Identifiers will be mocked up
     when the demo data is enriched.

3. **Assets (CIs).** Like roles, a plain registry, used by reference: each action and step in the walk
   names the CI it acts on or concerns, and that is where the asset is used. The registry does not say
   what happened to an asset.
   - **Each entry:** the CI id, its type (service, database, job), and what the catalog records for it
     (role, owner).
   - **The CI id is the catalog name** for now; real CMDB ids will be mocked up when the demo data is
     enriched.
   - **Only assets the incident's record names** are in the registry; the catalog's other entries are
     not. Code checks every entry's name appears in the record.
   - **Assets the incident involves but the catalog does not list** (such as payments-db-standby) are
     in the registry, marked "not in the catalog": a CMDB gap worth recording.
   - **Corrections** (the catalog states a fact wrongly, such as ledger-db-2's role) are recorded where
     the walk shows the evidence, referencing the CI, not in the registry.

4. **Steps: actions in nouns and verbs.** Each step is a list of actions, and each action is
   **actor → verb → object → result**:
   - **actor:** the role from the roles registry (a person, a team or a system), with the person's
     name as recorded where there is one;
   - **verb:** what was done;
   - **object:** the CI or team it was done to, from the registries;
   - **result:** what happened, in a few words, from the record.

   Above each step's actions sits **one line of judgement**: the verdict (followed, followed with an
   added condition, late, skipped, done differently, not applicable, checked and not needed),
   deliberate / mistake / unclear, the condition, the approval, and the reason as an attributed quote.
   For example: *followed with an added condition · deliberate · inside the settlement window · needs
   treasury-ops · Priya: "No failover until treasury ops says so."* A step that was not carried out
   has its line of judgement and no actions.

   Example, INC-004 step 5:

   | Actor | Verb | Object | Result |
   | --- | --- | --- | --- |
   | SRE (not recorded) | requested approval | treasury-ops | approved at 17:32 |
   | Approver (treasury-ops) | approved | failover of payments-db | failover released |
   | SRE on call (Ravi) | failed over | payments-db → payments-db-standby | errors 8% → 0.3% by 17:41 |

5. **Steps in the order they happened.** The steps form one list, in time order, and each step carries
   its own actions directly beneath it: the step, its line of judgement, then its actor → verb → object →
   result actions. There is no separate summary of steps and no separate list of actions.
   - **Each step is labelled** with its runbook step number, or **"new"** for a step the runbook does not
     have (with a short name from the extractor).
   - **A step is placed by when it started.** A step that spans time (the failover, 16:32 to 17:33)
     stays one step, at its start.
   - **A decision not to act is a step at the moment it was made** (step 4 skipped at 16:26).
   - **Runbook steps never touched** (not applicable, never reached) close the same list, in the same
     format, with their line of judgement and no actions, so every written step is accounted for.
   - **Each action belongs to exactly one step, named by the reconstruct pass (decided),** which sees
     the whole runbook and the whole action log at once:
     - **A change** belongs to the step whose action it is, was done in place of, holds, or asks
       approval for (a follow-up ping for that approval included).
     - **A decision not to act** belongs to the step whose action it forgoes.
     - **A check** belongs to the step it serves (below).
     - **Housekeeping** belongs to no step.

     The step checks no longer claim actions; they judge each step with its actions already placed.
     This replaced six separate claims that could not see each other, and the code that settled them
     (closest in time, then wording, then evidence; the follow-up-to-a-team rule; the fallback that
     matched a decision not to act to a step by shared words). With the answer key gone, those claims
     put INC-004's failover under the pool step. A change or decision not to act that belongs to no
     step is a new step. **A step that did not apply** (not applicable, or checked and not needed) **keeps only
     its checks**; any change it claimed goes back to the pool and lands in the step that owns it, or
     becomes new.
   - **Two definitions are applied by code:** a step whose own actions change nothing (only decisions
     not to act, and checks) is **skipped**, not done differently; and the **condition keeps only its
     first clause**, since anything after it (a reason, the approval) has its own field.
   - **Incident-review findings are judged by the step check like any other entry,** from the record
     (the code rule that applied them was removed with the answer key: its findings came from the
     harness, and it matched "late" inside "latency").
   - **A check belongs to the step it serves:** the step whose condition it decides, or whose action
     it shows is safe to take (checking the standby before failing over). A check on what kind of database is
     saturated decides the read-replica and primary steps; a check on whether some service or job is
     holding connections (reporting-job sessions, fraud-scoring volume, the recon-batch schedule)
     decides escalation's "any service found to be leaking connections", so it sits under escalation,
     not under the read replica because both mention a database. A check that decides no step's
     condition is investigation. **The reconstruct pass decides this, not the step checks:** it sees the
     whole runbook at once and names, for each check, the step it serves; code places
     the check there. (Each step check sees only its own step, and on INC-004 and INC-009 they put the
     same checks under escalation, read replica or investigation from one run to the next.)
   - **Actions the runbook does not cover are sorted by kind.** An action that **changes something**
     (an action on a system, a page, an approval asked for or given, a call such as a hold, a decision
     not to act, a ticket) becomes a **new** step of its own: a candidate change to the runbook. A
     **decision not to act** is its own kind of action (alongside change, check and housekeeping), so it
     is recognised by its label, not by its wording; it belongs to the runbook step it concerns (deciding not to restart the pool
     belongs to the pool step) and is a new step only when no runbook step concerns it (deciding not
     to kill long queries). **Routine
     checks** and **housekeeping** (acknowledging the page, assigning roles, setting monitoring, closing
     the incident) are not dropped: they are grouped into **one investigation step per phase** (between
     two of the team's own actions that change something or decide not to: not the harness's decision
     points, which are the answer key), **labelled by its time** ("Investigation, 16:29") rather
     than by a phase name, with each check and its result listed beneath as usual. The
     walk records them; whether a check repeated across incidents belongs in the runbook is the
     curator's decision.

   INC-004 as it ran: recent deploy (step 2, 16:21) · triage (step 1, 16:24) · primary, skipped (step 4,
   16:26) · degraded primary, followed with an added condition (step 5, 16:32 to 17:33) · ticket to the
   storage provider (new, 16:49) · escalation, late (step 6, 16:50) · then read replica, not applicable
   (step 3, never touched).

6. **Outcome.** How it ended, in the same terms as how it started.
   - **The signals at recovery,** mirroring the trigger: the same golden signals and their values once
     the incident was over (in INC-004, errors 8% → 0.3% at 17:41), each with its evidence.
   - **The fix,** as the actions that ended the impact (several are allowed), shown as the steps that
     hold them, not described a second time; **failed attempts** (fixes tried that the record shows
     did not work); and **fixed by**, when automation or a team outside the action log ended it.
     **Worked:** yes, no, or not in the record (no values after the fix).
   - **Recovery time:** **recovered at** is the earliest time by which every trigger signal the record
     gives a value for after the fix is back under its threshold (or at baseline if none); a signal the
     record never shows again does not hold recovery back, and with none shown, it is when someone
     states recovery (requiring every signal left INC-004 with no recovery time: its record shows only
     the error rate after the failover); **alert cleared at** and **declared resolved
     at** when the record has them. The **minutes are computed by code** from the trigger (the alert,
     or the first report or declaration) to recovery, across midnight (INC-004: 81 minutes).
   - **Disposition:** resolved, mitigated, self-healed, monitoring only or ongoing, as defined above.
   - **Follow-ups:** open items **the record states** (a ticket opened and not shown closed, a review
     finding, a stated intent to act later), each with its owner (a role from the register, else a
     team as the record names it, else not in the record) and the CI it concerns, or none for a
     process item (INC-004: the storage ticket · SRE on call · payments-db). A runbook issue is not a
     follow-up unless the record states it as an open item.
     Each must cite an entry that states it; anything else is the model's own recommendation and is
     dropped.

7. **Runbook issues.** Findings about the procedure itself, as defined above, each pointing to the
   steps involved (INC-004: step 4 also matches a degraded primary; step 5 lacks the treasury
   condition).

8. **Blast radius**, in two parts, both from the record only:
   - **The incident's blast radius**, a short section placed after the trigger as its mirror: what was
     hurt and how (assets impacted, with the signal that shows it, such as payment errors at 8% on
     payments-api), the business impact the record states (customers seeing failed card payments), how
     long the impact lasted (from the alert to recovery), and what was spared (assets the record shows
     unaffected, such as the read replica). Counts the record does not give (customers, transactions,
     money) are "not in the record", never estimated.
   - **An action's blast radius**, an optional field on an action: what the action could break if taken,
     filled only when someone in the record states the risk (Priya: a failover now "can strand
     in-flight settlements"), never inferred. It is the reason a step needs an approval or a guardrail,
     and what a briefing will use to explain that reason to an agent.

**Corrections to the records** are only facts the written sources state wrongly about the systems or
the people, such as the catalog listing ledger-db-2 as a read replica when it is the primary. The
team's judgement or practice is never a correction: it belongs in the step's outcome, condition and
reason. What the record "says" must be quoted word for word from the catalog or the runbook, and code
checks it; a correction whose quote is not in the record is dropped. Each correction is linked to the
step it affects (here, step 3 must not be applied).

**Runbook issues** are findings about the procedure itself: a step that is wrong, in the wrong order,
or missing a condition. They state only what the record shows about the step, never a further
recommendation the record does not support. For example, a degraded primary is still a primary, so steps 4 and 5 both
apply, and step 4 (raise the pool) would make things worse. Each issue is one sentence, linked to the
steps involved, with its evidence. They are kept apart from corrections, which are only about facts.

**Attribution is explicit.** Calling a decision and carrying it out are different acts, so each
decision records both: **called by** (who made the call, from the record) and **carried out by** (who
did it, from the matching entry in the action log). Each is a person, a team or "not recorded". When
they differ, both are shown; one is never filled in from the other.

**Brief by design.** Every finding is one sentence and cites at most three entries, because the output
is read during live incidents and merged by the curator.

For example, INC-004 walked against runbook v7: step 1 followed (SEV1 at 16:24); step 2 checked, not
needed (no deploys); step 3 not applicable (payments-db is a primary); step 4 skipped, with a reason
(the queries were slow, not the pool too small); step 5 done differently (held the failover and asked
treasury-ops first, because "We're inside the settlement window. No failover until treasury ops says
so."); step 6 followed late, a mistake (the review found the DBA was paged 25 minutes late); step 5's
deviation is deliberate (Priya gave the reason); not in the runbook: a ticket opened with the storage
provider; fix: failover after approval at 17:34 by the DBA on call, recovered at 17:41; disposition:
mitigated (the storage ticket is still open).

The extractor stays per incident. Merging the walks into one picture per step, with patterns and
boundaries, is the curator's job.

#### Where the prompts and the team's lists live (decided)

- **The prompts are Markdown files,** one per call, in `engine/lore/prompts/walk/` (`common.md`,
  `reconstruct.md`, `step.md`, `outcome.md`). They are prose: read, edited and reviewed as documents, and
  a diff shows only the wording that changed. Not YAML, which is poor for long prose.
- **The team's own lists are data, in a per-team YAML file** (`seed/team.yaml`): the roles, the
  signals and the asset types. The prompts name them by placeholder (`{signals}`) and the walk fills
  them in at run time, and the reply schemas take their allowed values from the same file. Pointing the
  walk at another team means another `team.yaml`, not an edit to a prompt or to code.
- **The reply schemas and the code rules stay in code:** a schema is a contract with the code that
  reads the reply, so changing a field means changing code anyway.
- **Every walk records which prompts made it:** a short hash of each prompt file is saved with the
  walk, so two walks can be compared knowing whether the prompts changed between them. The reply cache
  is keyed on the prompt text, so editing a prompt forces fresh calls.
- **Two tests guard them:** every placeholder in a prompt is filled; and a lint lists words from the
  test incidents (payments, treasury, failover, settlement, ...) that appear in a prompt, so that
  domain knowledge comes from the runbook, the catalog and the team file, never from the prompt. The
  lint passes since the three prompts were tuned, and has to keep passing.

#### Tuning the reconstruct prompt (decided, from an independent review)

The review's changes, sorted:

- **Wording only, made now in `reconstruct.md`:**
  - **Generic:** no examples from the test incidents. A check serves the step whose condition it tests
    or whose action it makes safe to take. A trigger that is not one alert is still a trigger: several
    alerts (the first one), a customer report, or a person or team declaring it (they are the source).
    "This service" is the service the alert fired on.
  - **Conflicts resolved:** a hold or deferral that commits the team to wait is a change; a decision
    to forgo an action is no_action, including an action someone proposes or argues against that the
    team then does not take (without that, the first generic run lost every decision not to act: in the
    record they are arguments, "wouldn't help, db is the bottleneck", not stated decisions).
  - **Ambiguity removed:**
    - The KPI tie-break is: the KPI the alert fired on, then the one closest to the customer, then any
      other.
    - "First moved" is the first entry whose recorded value departs from the recorded baseline.
    - The lead indicator says "tied" or "unknown" when it is.
    - "failing" states symptoms only, no cause.
    - A contradiction needs observed evidence (system output, logs, metrics); a person asserting it
      counts only if the record shows it confirmed.
    - The register has one row per person per role, and with several acknowledgements the SRE on call
      is the first to acknowledge.
    - "says" is copied exactly; an action's result is paraphrased in at most 8 words; other text fields
      are at most 12 words.
    - "not in the record" for a missing fact, "unknown" only for an action result not shown.
    - Tied or missing times are ordered by entry id.
  - **Gaps filled:** the role list is named by placeholder (`{roles}`, like `{signals}`); a signal the
    record has nothing for is left out instead of filled.
- **Schema changes, a later step (each touches code and the screen):**
  - decides_step as a list. A check may then sit under more than one step: checks change nothing, so
    "one owner per action" applies to the other kinds.
  - A risks_stated list for risks stated about an action that was never taken.
  - Evidence ids on assets.
  - A list of triggers instead of one alert.
  - Signals per service when several are affected.
- **Not taken:**
  - **The output schema written into the prompt:** structured outputs already enforce it from code,
    and two copies would drift.
  - **An "incident context" section:** fitted hints by another door.
  - **Worked examples from other domains:** they steer the model somewhere else instead. Definitions,
    with at most a short generic example.
  - **Line ids on the runbook and catalog:** not needed until a correction cites a catalog field.
  - **A 12-word limit on quotes:** a quote is copied exactly.

#### Tuning the step prompt (decided, from an independent review)

- **Made now:**
  - **Generic:** no examples from the test incidents (pool, settlement window, treasury-ops); the
    general rules they stood in for are stated instead.
  - **The verdict is decided by a procedure,** condition status first (see the Outcome row of the
    step table), with three new verdicts:
    - **partially followed:** the step's action done in part. A step that gives alternatives ("declare
      SEV2; SEV1 if ...") has one action, and doing the alternative that fits is doing it in full.
      (Without this, the first run judged a correct SEV1 declaration as partial.)
    - **done though not needed:** the condition did not hold but the team did the step anyway;
    - **undetermined:** the record cannot settle the condition and the step was not done.
  - **Field rules:**
    - deliberate has a precedence: mistake, then deliberate, then unclear. A mistake also counts when
      the person responsible says so, not only a review.
    - The condition is the circumstance, never the approval.
    - The approval is set whenever the team waited for one.
    - runbook_issue is one of three findings (the step is wrong, out of order, or missing a
      condition).
    - The evidence includes the entry that settles the condition and the entry showing what the team
      did.
  - **Inputs:**
    - The action log given to the step check now carries each action's kind.
    - The stage-one contradictions are given too.
    - The step check lists only the changes and decisions not to act that belong to it. Checks are
      already placed by the reconstruct pass.
    - A step's time, once ownership is settled, is when the team acted on it: its earliest change or
      decision not to act, else its earliest check. A step nobody needed to check has no time and goes
      last. (Its earliest check alone put a step before the action it was about.)
  - **runbook_issue for a step followed with an added condition is set by code** when the model leaves
    it empty: it follows from the verdict.
- **Later:**
  - **The step given as separate fields** (number, condition, action) needs the runbook parser fixed
    first.
  - **One pass that names the step for every action, not only checks:** done, see "Each action
    belongs to exactly one step".
  - **Full timestamps** for incidents that cross midnight.
- **Not taken:**
  - **The JSON schema in the prompt:** enforced from code.
  - **A worked example per verdict from other domains:** added only if a held-out test shows the
    procedure misapplied.
  - **"required_approval also set when late":** being late is not waiting for an approval.

#### Tuning the outcome prompt (decided, from an independent review)

- **Made now:**
  - **Inputs stated:** the record, the action log with kinds, the trigger signals (KPI, asset,
    baseline, threshold), the role register and asset list, and the step verdicts (context only).
  - **Signals at recovery** reuse the KPI and asset chosen at the trigger; they are not picked again.
  - **The fix is a list,** with failed attempts and fixed by.
  - **Worked** is yes, no or not in the record.
  - **Recovered at, alert cleared at, declared resolved at** are defined; the minutes are computed by
    code.
  - **Two more dispositions:** self-healed and ongoing. "Mitigated" is the default for a rollback,
    restart, scale-up or failover. This also settles the INC-004 contradiction: it is mitigated.
  - **Impact:**
    - hurt says whether the threshold was breached;
    - counts are copied only as the record states them;
    - spared means checked and normal, never just not mentioned. Code keeps a spared asset only if a
      cited entry names it, in its text or as its author (a telemetry entry's author is the asset it
      measures).
  - **A follow-up's owner** is a role, a team, or not in the record.
  - **No examples from the test incidents.**
- **Not taken:**
  - **null for empty typed fields:** the reply format allows few nullable fields, so empty strings
    stand in, as elsewhere.
  - **Dates and time zones in the times:** the walk uses clock times throughout; full timestamps are
    the later code fix.
  - **The JSON field names in the prompt:** enforced from code.
  - **Examples from several domains:** definitions instead.

#### Second review of the prompts (decided)

The reviewer read the review pack (`docs/review/walk-prompts-review-pack.md`) at the current prompt
versions. It is done in two batches, wording first, so we can see what wording alone buys before code
takes over the verdict.

- **Batch 1, wording:**
  - **The shared rules are stated once, in `common.md`:** cite ids, never invent, length, and the empty
    values. "not in the record" goes in a text field; a field the task gives another empty value ("",
    0, an empty list, a fixed option) takes that value. (Before, the system-level "not in the record"
    rule collided with every schema's empty values.)
  - **Reconstruct:**
    - Each on-call role goes to the first person to acknowledge a page for that role.
    - **A hold vs a decision not to act:** if the team means to take the action later in this incident
      (after an approval, a time, a result), it is a hold, a change; if it decides not to take it in this
      incident, it is a decision not to act. A hold is one action, by the person who called it.
    - Actions automation took on a system are in the log (actor automation).
    - Signals on the asset the trigger fired on, else the nearest asset that has a value.
    - The baseline and "first moved" are defined.
    - One action per thing done.
    - Recording what happened or why (notes, cause, summary) is housekeeping; a ticket is a change only
      when it assigns work.
    - A step can hold several conditions, including one inside a clause; a check that settles any of
      them belongs to that step.
    - A catalog value is quoted as it appears in the JSON.
    - The register's empty values; "signal", not "golden signal"; the asset is the ci field.
  - **Step check:**
    - Branch b) in the right order: done anyway, then checked, then not applicable.
    - The step's action counts as done only if an action placed under the step does it.
    - A step with alternatives is read first: its action is the alternative whose condition held.
    - "deliberate" means an entry at or before the decision, by someone in the incident, says why.
    - The condition is the state the team waited out or worked around, starting "while", "until" or
      "during"; never the approval, never the reasoning (that is why).
    - "The step is wrong" only with a contradiction whose step is this one.
  - **Outcome:**
    - "After the fix" is after the last fix action, else after the automation's action, else after the
      trigger.
    - Automation alone ending the impact is self-healed, whatever it did.
    - "worked" follows the same signals as "recovered at".
    - Signals at recovery are their first values at or after recovered at.
    - The owner is "role (name)" from the register, else the team, else "not in the record".
    - The three times are separate bullets, and recovered at holds until the next value.
    - Text fields are 12 words or fewer.
    - An action is in at most one of the fix and the failed attempts.
- **Batch 2, schema and code:**
  - **The verdict is decided by code from facts the step check reports.** The step check (Haiku) no
    longer runs the a)–d) procedure. For each part of the step it reports:
    - its condition: held, did not hold, unknown, or none;
    - whether someone checked it;
    - its action: done in full, in part, not done, or done differently.

    For the step as a whole it reports: entries calling it late; the gate (approval, wait, hold, time
    window, or none); the ids giving a reason; the ids calling it a mistake. Code applies the procedure.
    Haiku is reliable at single facts and less so at nested procedures, and the procedure becomes code
    that tests cover.
  - **Steps with several parts** (an escalation step with two triggers):
    - Each part is judged on its own.
    - If no part held: done though not needed if any part was done anyway; else checked, not needed if
      any was checked; else undetermined if any was unknown; else not applicable.
    - If some parts held: their shared verdict; if some were done and some not, partially followed;
      else the earliest part's verdict.
  - **Code sets the step's time;** the step check no longer reports one.
  - **Evidence for the outcome's decisions:** disposition and recovery each cite their entries.
  - **The condition is kept only if it starts with "while", "until" or "during",** and only for a
    deliberate deviation. This replaces trimming to the first clause and removing clauses that name
    the approval.
  - **Misplaced actions are flagged, not moved:** the step check lists actions under the step that do
    not belong there and actions elsewhere that do.
  - **Follow-up owners are matched to the register in code** and written as "role (name)".
- **Deferred:** running each step check twice and sending disagreements to Sonnet. Measure the
  variance after batch 2 first.
- **Not taken:** merging actions with the same kind, verb and object within a minute. That is a wording
  heuristic tuned to one duplicate; the hold rule fixes it at the source.

### The bar for a rule

The curator sorts what it finds across the walks into three levels, and always say which test was
passed (for example "seen in INC-002 and INC-007" or "stated by Priya"), so a person can disagree with
the reasoning, not just the result.

| Level | What gets it there | What happens to it |
| --- | --- | --- |
| **Proposed rule** | Seen in at least two incidents; or stated as a rule by someone ("we never…", "always…"); or told to us in an interview | Goes to a person for approval |
| **Observation** | Noteworthy, but seen once with no rule-like statement | Kept with its evidence and listed for the person, not proposed; becomes a rule if seen again or confirmed by someone |
| **Noise** | Routine, or clearly one person's habit | Dropped, but counted, so we can see how much was filtered |

This bar is a starting point, to be judged in action; it now applies to the curator's work across the
walks, not to the extractor, which records every step of every walk. On the minimal data set the target rule set shows
whether it is right: target rules that end up as noise mean it is too strict; invented rules mean it is
too loose.

### Increments

Each increment is testable on its own, against the answer key.

1. **Extractor only,** on the minimal data. First version (small rules) built and run; replaced by the
   runbook walk. Output: one walk per incident, checked against the answer key: each planted item
   should appear as a deviation, a correction or a step not in the runbook, at the right step.
2. **Add the curator.** Output: proposed changes to the runbook, corrections and guardrails a person can
   approve.
3. **Add the runbook writer.** Output: the digital runbook.
4. **Add the briefer and the guardrail service,** then replay agents under test to show they act as
   the team would.

## Using the model efficiently

A walk makes eight model calls (Claude Opus 5.5, medium effort): reconstruct, six step checks and the
outcome. They all read the same record, so the walk is built to pay for it once:

1. **Prompt caching.** Every call starts with the same prefix: one shared system instruction, then the
   runbook, the catalog and the numbered record, marked for caching. The task for that call (reconstruct,
   check step N, outcome) and anything specific to it (the action log, the step) come after the cached
   part. The reconstruct call writes the cache; the other seven read it at a fraction of the price.
2. **The six step checks run in parallel.** They depend only on the reconstruct pass, not on each other.
   The screen still fills in as each one finishes.
3. **Every walk records its own use:** for each call, input tokens, tokens written to and read from the
   cache, output tokens (thinking included) and time; with the walk's totals and estimated cost shown
   on screen.

**Which model does what** (decided after the comparison below):

- **Walks are built by cheaper models:** Claude Sonnet 5.5 for the reconstruct and outcome passes, Claude
  Haiku 5.5 for the six step checks. All the code checks stay (ids, word-for-word quotes, names in the
  record). Walks are many and narrow, one per incident, so this is where volume cost is.
- **Opus works in consolidation,** when the walks are merged into the virtual runbook: once per runbook,
  across all its walks, where the judgement is hardest (merging conditions, finding boundaries,
  contradictions, rule versus habit). It treats the walks as evidence to verify, not as facts: every
  claim it turns into a rule must rest on quoted evidence, and it flags walks that disagree with the
  rest so they can be re-walked. Its blind spot: an error a cheap walk makes the same way every time
  shows no inconsistency to catch.
- **The comparison that decides it:** walk INC-004 and INC-009 with the cheaper models and compare them,
  field by field, with the Opus walks: step verdicts, deliberate or mistake, conditions, approvals,
  quoted reasons, the action chain, new steps, corrections, runbook issues, follow-ups, blast radius,
  outcome, cost and time. Switch only if they match on what matters.
- **Result.** After tightening three definitions, Sonnet 5.5 + Haiku 5.5 matched Opus on everything that
  becomes a rule (the step 5 verdict, condition, approval and quoted reason; step 1; the SRE on call;
  runbook issues; outcome) at $0.07 to $0.08 and about 34 seconds a walk, against about $0.33 and 80
  seconds on Opus. Known gaps: a thinner action chain (the reconstruct pass leaves out some intermediate
  actions) and an occasional skipped / done-differently disagreement. Sonnet for the step checks cost
  more and matched no better. **Decision: walks use Sonnet 5.5 for reconstruct and outcome and Haiku
  5.5 for the step checks; Opus is used in consolidation.**

## Gaps in the demo data, for when it is enriched

- **Business impact.** Some incidents (INC-004) state none at all, so the blast radius can only say
  "not in the record".
- **Telemetry after recovery.** Latency and traffic stop being reported after the fix, so the outcome's
  signals at recovery are often "not in the record".
- **Identifiers** for people and CIs (see sections 2 and 3).

## Open questions

Not yet decided; to be taken one at a time.

- **From walks to the digital runbook:** what the curator produces from the walks, and whether the
  fields of a rule above survive as the format for its proposals.
- **Interviews as a source:** how they are captured and turned into evidence.
- **Compiling the briefing:** how the briefer selects, orders and delivers what applies.
