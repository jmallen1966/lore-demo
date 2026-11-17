# Review pack: the virtual runbook's sections

## What we are trying to achieve

Lore learns how an on-call team actually handles a kind of incident, from the records its past incidents
left behind, and turns that into a **virtual runbook**: the team's procedure as practised, with its
branches, decisions and their reasons. The virtual runbook is then:

- **judged** against the team's written runbook (a later step, by a stronger model), to find where practice
  and the written procedure differ;
- **confirmed in interviews** with the people who did the work;
- the base for **small rules** people approve. Each rule attaches to runbook steps (or to none, applying in
  every incident); rules marked "never" become **guardrails** that code enforces on an agent's proposed
  actions.

This review is about **what the virtual runbook contains: its sections**, not yet how it is generated
(how many runs, how they are combined). That is the next question.

## Where this step sits

1. **Ingest (built).** Each incident's four records are pulled into one folder: the monitoring alert or
   episode; the ITSM ticket (fields, work notes, stakeholder comments, activity history, close code and
   notes, linked problem and change records); the paging record (trigger, notifications, acknowledgement,
   responders, notes, status updates, resolution); and the chat channel. Each incident is fingerprinted by
   how it started (a vector) and **summarized** by a model under twelve headings.
2. **Grouping (built).** Incidents that started alike are grouped by similarity; a person picks a group and
   ticks which incidents to use. The group is saved in its own folder.
3. **Group brief (built).** A model collates the incident summaries into one **brief**: the prework for the
   runbook writer. Its headings and rules are in `docs/review/summary-and-brief-proposal.md` (read it). An
   example brief, made from a four-incident group of the demo data, is in
   `/tmp/claude-1000/-home-azureuser-lore-demo/7b46389e-bf98-4989-bee7-d8b25ea6da38/scratchpad/example-brief.md`.
4. **Virtual runbook (this step, being designed).** A model writes the virtual runbook from the brief.
5. Later: the judge against the written runbook; interviews; rules and guardrails.

## Decided constraints

- **Models do the synthesis.** Code only collects, hands over and stores. No code-computed counts, order,
  timing, clustering or assembly in the synthesis steps: it was judged to give false precision and to muddy
  the process. (Code may write a header of plain facts from storage: which incidents, which brief, which
  model.)
- **Prompts are generic.** They name kinds of record, never a product, and never anything from the sample
  data. The design must work for any tools, many kinds of incident, and groups of one to hundreds.
- **Only what the evidence shows.** No answer key or expected outcome is ever shown to a model. The written
  runbook is **not** read in this step; it is read only by the later judge.
- **The example brief is one example.** The sections must not be fitted to it.

## The proposed sections

0. **Built from** (header, written by code): the group, the incidents, the brief version it was written
   from, the model and prompt.
1. **When to use this runbook:** what fires and on what kind of asset; the signals and early signs that
   come before it; how responders recognised it. The scope, from how the incidents started.
2. **Impact and severity:** what is affected and for whom; how severity was set; when it was raised or
   lowered, and why.
3. **Roles and escalation:** who is paged, who joins, who is pulled in and on what condition. Roles, not
   names; names only as evidence.
4. **First checks:** the triage checks in order; for each, the tool, command or query word for word, what
   it shows, what it rules in or out.
5. **Procedure:** numbered steps, the core. Each step: the action; who (role, or automation); the tool or
   command quoted exactly; any precondition or gate (an approval, a time window, a wait); what to expect.
   **Decision points** split into labelled branches (5a, 5b…), each with the condition that leads to it, as
   the incidents recorded it, and the reason as stated.
6. **Holds, approvals and things not to do:** candidates for the later guardrail stage. "Only if" (an action
   done only under a gate) and "never" (a decision not to act, or a departure called a mistake), each with
   the incidents behind it and any incident that went the other way.
7. **Communication:** who is updated, when, with what; when severity changes are announced.
8. **Recovery and closing:** how to confirm the fix (which signals return to normal), when to close, close
   codes and notes.
9. **After the incident:** follow-ups, problem and change records, lessons stated.
10. **Written procedures referred to:** what responders said about a written runbook or procedure, quoted.
    Goes straight to the judge.
11. **Open questions for the interviews:** gaps, conflicting accounts, branches with no recorded reason,
    practice seen only once.

**Rules for every line:**
- **Evidence on every step and branch:** the incidents behind it and their citations (incident, record
  kind, time): "seen in INC-a, INC-b". The model names the incidents; code counts nothing.
- **Seen once is kept,** marked as seen once; never dropped, never presented as standard.
- **No invented practice:** nothing the brief does not support; never a path no incident followed. A step
  that seems missing becomes an open question, not a new step.
- **Generic wording:** roles, not people. Conditions as the incidents stated them (a time window keeps its
  times).

**Three choices made, open to challenge:**
- **Markdown with numbered steps, not structured JSON.** Prose carries conditions and reasons better; the
  numbering (5, 5a, 5b) gives rules something to attach to.
- **Written from the brief alone, not the incident summaries.** The brief is the prework made for this; if
  the writer needs the summaries, the brief is missing something and should be fixed there.
- **This replaces an older design** (in `DESIGN.md`, "The virtual runbook") built from per-incident "walks"
  against the written runbook, with code-computed counts and code that combined three passes. That conflicts
  with the model-only rule. You may read it for ideas, but do not argue for code doing synthesis.

## What we want from the reviewer

Pressure-test the sections against the goal: a virtual runbook that is faithful to practice, can be judged
against a written runbook, confirmed in interviews, and broken into small rules and guardrails.

1. **Gaps:** what will the judge, the interviewers or the rule-maker need that these sections do not give?
   What in the brief would fall between them?
2. **Overlap and order:** sections that would produce the same content twice (for example first checks vs
   procedure, holds vs procedure gates, open questions vs uncertain lines), or an order that forces
   repetition.
3. **Runbook shape:** compare with how good operational runbooks are structured in practice (SRE and
   incident-response runbook conventions). What do they have that this lacks, and what here would a
   responder find odd?
4. **Faithfulness:** where is a model writing this most likely to invent, generalise or smooth over
   divergence, and what wording would curb it?
5. **Fit for the later steps:** is the step and branch numbering enough for rules to attach to, and for a
   judge to compare line by line with a written runbook whose structure will differ?
6. **The three choices:** agree or disagree with each, with reasons.
7. **Scale:** a group of one incident; a group of a hundred with many branches.
8. **Your top five changes, ranked,** with exact wording.

Be critical. Agreement without reasons is not useful.
