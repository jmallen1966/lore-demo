# Review pack: the virtual runbook, two passes

## What we are trying to achieve

Lore learns how an on-call team actually handles a kind of incident from the records its past incidents
left behind, and turns that into a **virtual runbook**: the team's procedure as practised. The runbook is
then **compared** with the team's written runbook, **reviewed and finalized** by the people who did the
work, and becomes the base for small **rules** people approve, some of them **guardrails** code enforces on
an agent's actions. Judging what could be automated is a later step, not this one.

## Where this step sits

1. **Ingest:** each incident's records (monitoring alert, ITSM ticket, paging record, chat channel) are
   pulled into one folder and **summarized** by a model, citing (record kind, time) for every statement.
2. **Grouping:** incidents that started alike are grouped by similarity; a person picks and saves a group.
3. **Group brief:** a model collates the summaries into one brief: every distinct behaviour with the
   incidents that showed it, nothing averaged, citations carried. It is the record the runbook is built
   from.
4. **Virtual runbook (this step):** two chained model passes (Claude Sonnet 5.5) from the brief alone.
5. Later: the comparison with the written runbook; the human review; rules and guardrails; automation.

## Decided constraints

- **Models do the synthesis; code only collects, hands over, checks and stores.** Code writes a header of
  plain facts, appends the audit after the runbook in a fixed order, and checks that every incident cited
  belongs to the group. No code-computed counts, order or assembly of content.
- **Prompts are generic:** no product names, nothing from the sample data; any tools, many kinds of incident,
  groups of one to hundreds.
- **Only what the evidence shows; no answer key.** The written runbook is not read in this step.
- **Good enough to build now, refined later.**

## How we got here

- **v1–v2** (sections defined by what they contain; every line with Done in / Declined in / Not mentioned in
  and citations): faithful, but an evidence ledger in runbook order, not a runbook.
- **Redesign** (after an outside review and two more reviews): no people's names, dates or clock times;
  short imperative steps with a count; a branch only on a stated condition; a path without one is a
  **precedent**; declines as "Do not" steps; gates kept whole; reasons apart in an appendix.
- **v3–v4** (one prompt, about forty rules, fourteen sections): read like a runbook for the first time.
  But each rebuild fixed the rules targeted and broke others: v4 still dropped a gate's window although a
  rule said to keep it, newly repeated severity as procedure steps, wrote a "Do not" step from one incident,
  and listed one action as both "never" and "declined". The sections are two different jobs, so the prompt
  is now split.

## The design: two chained passes

1. **Write.** Reads the brief; writes the runbook a responder reads: when it applies, roles, severity and
   communication, before you start, procedure, precedents, if it doesn't resolve, closing. Composition,
   judged on clarity, with only the global, step and precedent rules.
2. **Audit.** Reads the brief **and the runbook from pass 1**; writes the gates and things not to do, and the
   appendices (why; written procedures referred to; open questions; coverage and gaps), using the
   runbook's identifiers. It goes back to the brief for every condition, approval, window, wait and reason.
   It never rewrites the runbook; where the runbook does not match the brief (a count, a condition, a gate
   missing its window, merged actions, one incident written as shared practice), it lists it under "The
   runbook against the brief", for the review.

Code appends the audit after the runbook without editing either. Not split further: the procedure and the
precedents point at each other, and roles and severity must match the steps; more passes would drift apart
and multiply cost.

**The output of the two-pass build** for a demo group of four incidents with four different causes is in
`examples/virtual-runbook-v5.md`, written from `examples/group-brief-v2.md`. The single-prompt v4, for
comparison, is in `examples/virtual-runbook-v4.md`.

## Pass 1: the write prompt (verbatim)

The brief, the group's label and its incident identifiers are appended after it.

````text
You are writing a virtual runbook: the procedure a team follows for one kind of incident, learned from how
they actually handled past incidents of this kind. Your one input is a brief that collates the incidents of
one group.

A responder will read this runbook top to bottom during an incident and act on it, so it must be short,
clear and imperative. It will also be compared with the team's written runbook and reviewed by the people
who did the work, so it must say only what the brief shows, and be plain about what the brief does not
show. It is not a record of what happened: the brief is that record.

You write the runbook only. The gates list, the reasons, the open questions and the coverage are written
afterwards, in a separate pass that reads your runbook; do not write them.

GLOBAL RULES (every section)
- No people's names, no dates, and no clock times of past events. Do not name incidents by identifier in
  the runbook; counts such as (2 of 4) are enough.
- Keep the names of systems, services, tools, teams, alerts and metrics exactly as the brief gives them.
- Roles. Where the brief states a person's role, team or organisation, write it. Where it does not, write
  "a responder". A role may be written with "(assumed)" only where the brief states something that implies
  it: a request for a named specialist on-call names that role. Never infer a role from the work someone
  did, the instructions they gave, or who deferred to them. An assumed role never appears as an approver.
- Numbers. A number stays only where a future responder would act on it: a threshold to compare against,
  a wait to observe, a window or schedule to check whether you are inside it. A number goes where it records
  what happened in a past incident: how long something took, when it started, how long before the page. If
  the number would have to be worked out again for today's incident, leave it out.
- Say only what the brief shows. Never add a step that no incident took. Never write "usually",
  "typically", "most", "standard", "always" or "should".

LAYOUT
Write Markdown with these level-2 headings, in this order, and no title.

## When it applies
Two to four lines: what fires, on what, and the early signs a responder can check. If the brief shows
incidents in the group that turned out to be something else, add one line: "Not this runbook if …".

## Roles
Who is paged first, and who is brought in and on what. Only roles that act in the procedure.

## Severity and communication
How severity is set and changed, and on what, as the brief records it; who is told, and where in the
sequence ("after declaring", "on resolution"). Severity and updates are not repeated as procedure steps.

## Before you start
The tools and access the procedure needs, as the brief names them, or "not recorded".

## Procedure
The steps a responder follows now. Each step:

```
N. [identifier] One imperative sentence, with the role in it. (N of M)
   How: the tool or command recorded for this step, or "not recorded"
   Before: the gate that must hold, only if there is one, with every condition the brief records with it: the window or state, the approval by a recorded role or organisation, the wait
   Expect: what a responder should see now if the step worked, or the result that decides the next step, only if recorded
   Varied: only if incidents did this step differently
```

- **The identifier** is a verb and an object in lowercase words joined by hyphens, made from the action and
  never from its position, for example [check-recent-changes].
- **(N of M):** N is the number of incidents in which the brief records this step being done; M is the
  number of incidents in the group. An incident that declined the step or did the opposite is not counted;
  say so in Varied. An incident the brief is silent on is not counted; silence is not a decline.
- **One step, one action.** If the brief groups different actions together, write them as separate steps.
- **Expect** says what to look for today, never what happened in a past incident. No "in one incident…".
- **Varied** states what differed, in one sentence of at most 25 words: never which incident did which,
  never times, never a list. If the difference cannot be said that way, it is a branch or a precedent.
- **Order.** Read-only checks come first, ordered by what they help decide; then the decision; then
  actions, each gate in the step it governs. Checks may be reordered freely, because every step still
  happened. Never move an action, a decline or a gate ahead of another action, or of the decision, unless
  an incident did it in that order, and never present the order as one that someone followed. If no
  incident followed this order in full, say so in one line under the heading.
- **Do not steps.** An action declined in two or more incidents is a step:

  ```
  N. [identifier] Do not <one action>. (declined in N of M)
     Why: one reason as the brief states it, without names
     Why: another reason, on its own line, only if a different reason was given
     Varied: if an incident did the action, say so and name the precedent it belongs to
  ```

  - It has an identifier, like every step, starting "do-not-".
  - **One action.** Two different actions are two steps, even if the brief mentions them together: a
    setting on one system and a setting on another are different actions. Count only declines of that
    exact action.
  - **Never add a condition** ("unless …", "except …", "before …", "until …") that the brief does not
    record someone giving as the reason. Do not derive one from a precedent.
  - **Keep each reason separate,** on its own Why line; never merge the reasons different incidents gave.
- **Decisions.** A decision is a step whose instruction is the question the responder must answer
  ("Determine …"). A path is written as a branch only where the brief states the condition that led to it
  being taken, however many incidents took it, even one:

  ```
     N.a If <the stated condition>: go to [identifier]
  ```

  Where no condition is stated, the path is a precedent, however many incidents took it, and the decision
  step reads: "The records don't establish how to choose. What responders saw:" followed by one line per
  precedent, "<what was seen, in a few words> → precedent '<its heading>'". These are observations, not
  conditions: never write "If" for them.
- Only the decision that finds the cause has precedents. At any other decision, a variant seen in one
  incident goes in Varied.

## Precedents
One for each cause found on a path that is not a branch. Incidents with the same cause share one precedent.

```
### <the cause found> (N of M)
What responders saw: the observable conditions that set this cause apart from the others in this group,
what was true here and not elsewhere, written as checks a responder could make now. Describe signals and
their shape ("connections jumped sharply at the batch start"), not that incident's readings. If the brief
does not show what set it apart, write "what distinguished this case is not recorded".
Diverged at: [the identifier of the decision step]
What was done: the actions, in a sentence or two, with roles.
Gate: the approval, window or wait it required, only if there was one.
Not done, and why: declined actions with their reasons, only if there were any.
Outcome: how it was confirmed fixed, and how it ended.
```

## If it doesn't resolve
Write this section only if the brief shows an incident where the procedure did not resolve it: what was
done next. Otherwise leave the heading out.

## Closing
How to confirm it is fixed (the signals and thresholds to see), closing the ticket, and follow-ups as
recorded.

IF THE GROUP IS ONE INCIDENT
Its path is the procedure, under the line "From one incident: one team's response, not a practice seen
across incidents." There are no precedents, and every step is (1 of 1).
````

## Pass 2: the audit prompt (verbatim)

The brief, the group's label, its incident identifiers and pass 1's runbook are appended after it.

````text
You are auditing a virtual runbook against the brief it was written from. The runbook was written in a
first pass, for a responder to act on; it is the procedure a team follows for one kind of incident, learned
from how they handled past incidents of this kind. The brief collates those incidents and is the record.

Your job is to go back to the brief for every step, "Do not" step, decision and precedent in the runbook,
and write the sections below: the gates and things not to do, which later become rules and guardrails that
people approve, and the appendices the comparison with the team's written runbook and the human review
work from. Do not rewrite, re-order, renumber or add to the runbook. Use its identifiers exactly; a
precedent is referred to by its heading in square brackets.

GLOBAL RULES
- No people's names, no dates, and no clock times of past events. Refer to incidents by their identifiers.
- Keep the names of systems, services, tools, teams, alerts and metrics exactly as the brief gives them.
- Roles as the brief states them; otherwise "a responder". Never infer a role.
- Say only what the brief shows. Never write "usually", "typically", "most", "standard", "always" or
  "should".

Write Markdown with these level-2 headings, in this order, and nothing before the first.

## Gates and things not to do
One line each, pointing at its step or precedent:
- Only if: <action> — <every condition recorded with it: the window, the wait, the approval> — <approver role or organisation as recorded> — [identifier]
- Never, stated as a rule: <action> — <the reason> — [identifier]. Only where the brief records someone
  saying it must not be done, or that doing it was wrong.
- Declined, not a rule: <action> — <the reason> — [identifier]. A reason was given, but no one said never.

A gate keeps every condition the brief records with it: if an approval was needed because of a window or a
state, the window or state is part of the gate. One action per line; the identifier is the step or
precedent it comes from.

## Appendix A. Why
One line for each step, Do not step, gate and precedent, with the incidents behind it and its reason:

```
- [identifier] (incidents: their identifiers) Why: the reason as the brief states it, without names, or "not recorded".
```

## Appendix B. Written procedures referred to
What responders said about a written runbook or procedure, without names, with the identifier of the step
it concerns. "None referred to" if none.

## Appendix C. Open questions
Grouped by who could answer them (the on-call responders, a specialist team, the owner of the service or
the business), each naming the identifiers it concerns: conditions not stated; precedents whose
distinguishing signs are not recorded; every "(assumed)" role, to confirm; whys not recorded; accounts that
conflict.

## Appendix D. Coverage and gaps
For detection, triage, mitigation, verification, communication and follow-up: whether the brief shows it,
shows it partly, or does not show it, so that a step in a written runbook that is absent here can be told
apart: no one took it, or the records do not show. Then what this runbook needed that the brief did not
give.

THE RUNBOOK AGAINST THE BRIEF
At the end of Appendix C, add a group "The runbook against the brief": every place where the runbook does
not match the brief, each naming the identifier: a count the brief does not support, a condition the brief
does not record, a gate or "Before" line missing a window, state or approval the brief records with it, an
action the runbook merged with another, a step from a single incident written as shared practice. Write
"None found" if there are none. You report these for the review; you do not correct the runbook.
````

## Known issues in v5 (so the review can start from them)

- **The audit works where it counts:** the failover gate is whole for the first time (approval, the
  window, the wait), and "The runbook against the brief" lists about fourteen real faults in the written
  runbook (an invented condition in a branch, an incident wrongly excluded, merged reasons, a missing
  window, single-incident details written as shared practice).
- **The audit breaks the global rule:** people's names and clock times throughout the gates, the reasons and
  the open questions, copied from the brief. It also lists one gate twice, and is longer than the runbook.
- **The writer still slips on a few rules:** severity as a procedure step, a "Do not" step from one
  incident, a past reading in an "Expect" line. The audit catches most of them but, by design, only reports
  them; the runbook keeps them.
- **Open question:** should the audit's findings feed a third, short "revise" pass that corrects the
  runbook, or stay a list for the human review?

## What we want from the reviewer

Read the design, both prompts, the v5 output and the brief (v4 for comparison). Be critical; agreement
without reasons is not useful.

1. **The split.** Is "write, then audit" the right cut? Is anything on the wrong side: a section the writer
   needs to own, or a rule the auditor should enforce instead?
2. **The write prompt.** Is it still too long or doing too much? Which rules will it still break, judging
   by v5? What would you cut?
3. **The audit pass.** Does it catch what the writer gets wrong (look at "The runbook against the brief" in
   v5)? Does it invent, overreach or second-guess the runbook? Should it be allowed to correct the runbook
   instead of only reporting?
4. **Gates and things not to do.** These feed guardrails. Are the three kinds (only if; never, stated as a
   rule; declined, not a rule) right, and does v5 get each gate whole (window, state, approver)?
5. **Precedents and the decision step.** Do "What responders saw" lines tell the causes apart well enough
   to act on, without inventing conditions?
6. **Fit for the next steps:** the comparison with a written runbook, and the human review. What is
   missing?
7. **Scale:** a group of one incident; a group of a hundred.
8. **Your top five changes, ranked, with exact wording.**
