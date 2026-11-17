# Review pack: the virtual runbook, redesigned

## What we are trying to achieve

Lore learns how an on-call team actually handles a kind of incident from the records its past incidents
left behind, and turns that into a **virtual runbook**: the team's procedure as practised. The virtual
runbook is then **compared** with the team's written runbook (a later step), **reviewed and finalized by a
person**, and becomes the base for small **rules** people approve, some of which become **guardrails**
that code enforces on an agent's actions, and for spotting steps an **agent or automation** could take
over.

## Where this step sits

1. **Ingest:** each incident's records (the monitoring alert, the ITSM ticket, the paging record, the chat
   channel) are pulled into one folder, fingerprinted by how it started, and **summarized** by a model under
   twelve headings, citing (record kind, time) for every statement.
2. **Grouping:** incidents that started alike are grouped by similarity; a person picks and saves a group.
3. **Group brief:** a model collates the incident summaries into one brief, the prework for the runbook
   writer: every distinct behaviour with the incidents that showed it, nothing averaged, citations carried.
4. **Virtual runbook (this step):** one model pass (Claude Sonnet 5.5) writes it from the brief alone.
5. Later: the comparison with the written runbook; the human review; rules and guardrails.

## Decided constraints

- **Models do the synthesis; code only collects, hands over, checks and stores.** No code-computed counts,
  order or assembly in synthesis. (Code writes a header of plain facts and checks that every incident the
  runbook cites belongs to the group.)
- **Prompts are generic:** no product names, nothing from the sample data. The design must work for any
  tools, many kinds of incident, and groups of one to hundreds of incidents.
- **Only what the evidence shows; no answer key.** The written runbook is not read in this step.
- **Good enough to build now, refined later.**

## What happened with the first design

The first design (sections defined by what they contain, every line with Done in / Declined in / Not
mentioned in lists and citations) was built twice. Its second output is in `examples/virtual-runbook-v2.md`,
written from the brief in `examples/group-brief-v2.md` (a group of four demo incidents with four different
causes). It was faithful on facts but was not a runbook: an evidence ledger in runbook order. The
redesign below came from an outside review of it and a discussion with the product owner, section by
section.

## The redesign

Decided 2026-11-17, one section at a time, after the first two runbooks were built from the original design
(`virtual-runbook-proposal.md`). It replaces that design's sections and line rules; the rest stands (one
Sonnet 5.5 pass from the brief alone, code doing plumbing only, stored in the group's folder, its own tab).

## Why

The first design produced an evidence ledger in runbook order, not a runbook. Every section was defined by
what it **contains**, and nothing defined what a step **reads like**, so the model treated each field as a
slot: an unknown role was filled with a name, an action done differently was filled with every incident's
variant, and the evidence rules said to cite everything. Steps became 90-word paragraphs of four
incidents' timings with the instruction as an afterthought; nine people were named as actors; four
incidents with four different causes became four "branches", each one incident with "condition not
stated". It mostly re-sliced the brief.

The redesign separates the runbook (short, imperative, read and acted on) from the reasons behind it
(kept for the review, guardrails and automation), and treats a path seen once as a precedent, not a
branch.

## 1. The global rule

In the main sections: **no real names, dates or clock times.** Where the records name a person, write their
role or organisation. Where none is stated, write an assumed one, marked **(assumed)** ("database engineer
(assumed)"), for the review to confirm. Thresholds, durations and windows are not names or dates, and stay
("inside the settlement window", "after twenty minutes", "at 97%").

## 2. The step form

```
N. [identifier] Instruction, one sentence, imperative, with the role in it. (Seen in 3 of 4: INC-a, INC-b, INC-c)
   How: the tool or command as recorded, or "not recorded"
   Before: the gate that must hold (an approval, a window, a wait), only if there is one
   Expect: what you should see if it worked, only if recorded
   Varied: one line, only where incidents did it differently
```

- One step, one action. Never a list of what each incident did; the difference goes in one "Varied" line.
- Fields with nothing to say are left out, except "How", whose absence is worth seeing.
- The identifier is made from the step's own action, never its position; rules attach to it later.
- "Seen in" is the model's count with the incident numbers (not names or dates), so it can be checked
  against the brief and the summaries, which hold the quotes and times.
- Steps are ordered by what a responder needs to decide next, not by when the incidents did them: checks
  that narrow the cause before actions that change anything, gates before what they gate. Where incidents
  ran steps in different orders, one "Varied" line says so.

## 3. Decisions, branches and precedents

A decision is a step whose instruction is the question a responder must answer, with branches beneath:

```
6. [identify-the-cause] Determine what is holding the connections.
   6.a If <condition>: go to step 7
   6.b If <condition>: go to step 9
```

- A condition is written only where the records state it as the reason that path was taken; otherwise
  "condition not stated", and an open question.
- **A branch needs at least two incidents behind it.** A path one incident took is a **precedent**: the
  decision step then says "the records don't establish how to choose; see the precedents" and names them.
- **Precedents** follow the procedure, one short paragraph each, headed by the cause found, no names or
  times, no step numbers:

  ```
  ### Idle sessions left by a reporting job (Seen in 1 of 4: INC-a)
  What responders saw: connections near the limit, traffic flat, sessions idle for a long time.
  What was done: the idle sessions were ended; no approval needed.
  Not done, and why: restarting the application, because it would reconnect into the same full database.
  Outcome: connections dropped and the error rate returned to normal; resolved after a period of watching.
  ```

  "What responders saw" is the raw material for a future branch condition, which the review can promote.
- **A group of one incident** has no precedents: its one path is the procedure, headed "from one incident".

## 4. Declines, gates and things not to do

- **Declines seen in two or more incidents are "Do not" steps** in the procedure, same form, with "Why:"
  (the reason as stated, paraphrased without names; not turned into a condition unless stated that way)
  and "Varied:" for an incident that went the other way. A decline seen once stays in its precedent ("Not
  done, and why").
- **Gates are stated once, in the step,** as its "Before:" line.
- **"Gates and things not to do"** is a short list for the later rules stage, one line each, pointing at its
  step or precedent, of three kinds:
  - **Only if:** an action taken only under a gate.
  - **Never, stated as a rule:** someone said it must not be done, or that doing it was wrong.
  - **Declined, not a rule:** reasons given, but no one said never.

## 5. Appendix A. Why, and what it could become

One line per step, decline or gate with a stated reason: the why (no names), then a tag, a suggestion for
the later stages, never a decision:
- **guardrail candidate:** a gate or a "never" stated as a rule;
- **automation candidate:** an agent or a script could do it: done the same way each time, with a clear
  expected result;
- **judgement:** needs a person, or the reason is not known.

No reason in the records: "Why: not recorded", which also goes to the open questions. This gives the human
review its agenda: confirm the guardrails, pick what to automate, answer the unrecorded whys.

## 6. The layout

1. **When it applies:** what fires, the early signs, two to four lines; one line on when it does not apply,
   if the records show one.
2. **Roles:** who is paged and who is pulled in, on what; assumed roles marked.
3. **Severity and communication:** how severity is set and changed, who is told and when (by sequence).
4. **Before you start:** tools and access, or "not recorded".
5. **Procedure.**
6. **Precedents.**
7. **If it doesn't resolve:** further escalation, or "no incident reached this point".
8. **Closing:** how to confirm it is fixed, closing the ticket, follow-ups.
9. **Gates and things not to do.**

Appendix A. Why, and what it could become · B. Written procedures referred to (what responders said about a
written runbook; the key input to the comparison) · C. Open questions (conditions not stated, assumed roles
to confirm, whys not recorded, conflicting accounts) · D. Brief gaps.

**Deleted:** the branch map, practices in every incident, the separate communication section, causes and
conditions, impact (folded into 1 and 3), and the per-line Done in / Declined in / Not mentioned in lists
and evidence table (traceability is the incident numbers on "Seen in", resolved in the brief).

**Expected:** about a third of v2's length; for the demo group, a shared triage, "determine the cause: no
stated rule", four precedents, a few gates and the whys; most "How" lines "not recorded", the true state of
the demo data.

## Kept from before

One Sonnet 5.5 pass from the brief alone; code writes the header, checks that every incident cited (now on
"Seen in" lines and precedent headings) belongs to the group, and stores the runbook in the group's folder.


## What we want from the reviewer

Read the redesign, the v2 example and the brief. Pressure-test the redesign against the goal: a short
runbook a responder could act on, honest about what the records do not show, and useful to the comparison,
the human review, the rules and guardrails, and spotting automation.

1. **Will it read like a runbook?** Imagine the output for the example brief. Where will a model still
   drift back to a ledger (names, timings, per-incident lists) despite the rules?
2. **"A branch needs at least two incidents."** Right threshold? With four incidents and four causes the
   procedure becomes "determine the cause: no stated rule" plus four precedents. Is that useful, or does it
   empty the runbook? What happens at a hundred incidents?
3. **Ordering by decision logic** versus "never describe a path no incident followed": is there a tension,
   and how should the prompt resolve it?
4. **"Seen in N of M" counted by the model,** traceable only through incident numbers to the brief: enough?
5. **Assumed roles marked (assumed):** helpful for the review, or an invitation to invent?
6. **Appendix A's tags** (guardrail candidate, automation candidate, judgement): the right categories? Where
   will the model over- or under-tag?
7. **Gaps for the next steps:** what will the comparison with a written runbook, or the human review, need
   that this does not give?
8. **Your top five changes, ranked, with exact wording.**

Be critical; agreement without reasons is not useful.
