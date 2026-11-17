# The virtual runbook: redesign after the first two builds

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

## Final changes after two more reviews

An independent agent and an outside reviewer read `virtual-runbook-redesign-pack.md`. Where they agreed
or did not conflict, both are in; where they differed, the stricter one won. These override the sections
above where they differ.

1. **Branches on a stated condition, not on a count.** A path is a branch only where the records state the
   condition that led to it, however many incidents took it (one is enough). Otherwise it is a precedent,
   however many took it. Precedents with the same cause are one precedent. Only the decision that finds
   the cause has precedents; elsewhere a one-incident variant goes in "Varied".
2. **The decision step lists what responders saw.** "The records don't establish how to choose. What
   responders saw:" then one line per precedent, "<observation> → precedent '<heading>'". Observations,
   never "If".
3. **"What responders saw"** in a precedent: the observable conditions that set this cause apart from the
   others in the group, as checks a responder could make now; or "what distinguished this case is not
   recorded", raised in Open questions. Precedents also get "Diverged at: [identifier]" and "Gate:".
4. **Roles.** The stated role, team or organisation; otherwise "a responder". "(assumed)" only where the
   records state something implying it (a request for a named specialist on-call); never inferred from
   what someone did, the instructions they gave, or who deferred to them. Every assumed role is listed in
   Open questions, and an assumed role is never an approver.
5. **The global rule covers the appendices too.** No people's names, dates or clock times of past events
   anywhere; incidents by identifier only. Names of systems, services, tools, teams, alerts and metrics stay
   exactly as recorded.
6. **The number test.** A number stays only where a future responder would act on it: a threshold, a wait,
   a window or schedule. A number that records what happened in a past incident goes.
7. **"(N of M)" counts only incidents that did the step;** a decline or the opposite goes in "Varied";
   silence is not a decline; actions the brief lumped together are split. **Incident identifiers move out of
   the procedure** into Appendix A, one list per line; the step keeps the count.
8. **Varied** says what differed in one sentence of at most 25 words: never which incident, never times,
   never a list; otherwise it is a branch or a precedent.
9. **Ordering.** Read-only checks are reordered freely, by what they help decide (every step still
   happened). An action, decline or gate never moves ahead of another action or the decision unless an
   incident did it in that order, and the order is never written as though someone followed it. Severity
   and communication stay in their own section, not as steps.
10. **Appendix A is "Why", with no tags.** One line per step, gate and precedent: its incidents and its
    reason, or "not recorded". Judging what could be automated is a later step (decided by the product
    owner); guardrail candidates are already the "Gates and things not to do" list.
11. **Appendix C** groups open questions by who could answer them. **Appendix D** becomes "Coverage and
    gaps": for detection, triage, mitigation, verification, communication and follow-up, whether the brief
    shows it, partly or not, so the comparison can tell "no one took this step" from "the records don't
    show".
12. **"If it doesn't resolve"** appears only where an incident shows it.

Not taken: a code check that "N" matches the incident list (code counting); citations with times in
Appendix A (against the no-times rule); scale caps (later, when groups grow).

## Two passes: write, then audit (decided after v4)

The single prompt reached about forty rules across fourteen sections, and each rebuild fixed the rules
targeted while others slipped: v4 still dropped a gate's window although a rule said to keep it, and
newly repeated severity as steps. The sections are two different jobs, so the prompt is split into two
chained passes (Claude Sonnet 5.5 both):

1. **Write** (`prompts/runbook/write.md`): reads the brief and writes the runbook a responder reads: when
   it applies, roles, severity and communication, before you start, procedure, precedents, if it doesn't
   resolve, closing. Composition, judged on clarity; only the global, step and precedent rules.
2. **Audit** (`prompts/runbook/audit.md`): reads the brief **and the runbook from pass 1**, and writes the
   gates and things not to do and the appendices (why, written procedures referred to, open questions,
   coverage and gaps), using the runbook's identifiers. For every step, "Do not" step and precedent it goes
   back to the brief for every condition, approval, window, wait and reason. It never rewrites the runbook;
   where the runbook does not match the brief (a count, a condition, a gate missing its window), it says so
   under **"The runbook against the brief"** in the open questions, for the review.

Code appends the audit after the runbook, in that fixed order, without editing either (plumbing). Not
split further: the procedure and the precedents point at each other, and roles and severity must match
the steps; more passes would drift apart and multiply cost. Two calls in sequence instead of one.

## Changes after the two-pass review (v5 → v6)

An outside review of `virtual-runbook-two-pass-pack.md` and the v5 output. All taken; each traced to a rule
we wrote.

**Write prompt**
1. **"Not this runbook if …"** only where the brief states in words that an incident was found not to be this
   kind of problem. An incident whose first signal or cause differed is in the group and covered. (v5
   excluded an incident, then wrote a precedent for it.)
2. **"Do not" steps come after the checks and before the decision,** unless the brief records the decline
   only once the cause was known. (A responder exits at the decision; the declines are the temptations
   during diagnosis.)
3. **A group of one keeps its declines:** "Do not" steps at (declined in 1 of 1); the two-incident threshold
   does not apply.
4. **Expect is left out entirely when nothing is recorded;** "not recorded" is only for How.
5. **A gate belongs to the action it governs:** a wait before revisiting gates the revisit, not the step of
   leaving it and monitoring.
6. **A branch condition is written in the brief's words and nothing more;** never combine a stated condition
   with an observation to sharpen it. (v5 padded a real condition with "and error rate is low".)

**Audit prompt**
7. **Reasons in reported speech, the speaker removed:** "the reason given was that …"; where the person's
   role is not stated, "a responder gave the reason that …". Never quote a sentence that contains a name.
   A wait is written as the wait, never as the times it ran between. (v5's audit copied names and times
   from the brief.)
8. **No duplication:** Appendix A gives a Why only where the step or precedent does not already carry one
   ("[identifier] Why: on the step"); a gate in both a step and a precedent is one line, pointing at the step.
9. **Before reporting a count, apply the writer's counting rule:** declined or opposite not counted; silence
   not counted. Report a count only where that rule cannot produce it.

**No third pass, for now.** A pass that rewrote the runbook would be an author with no auditor. Invention
(padded conditions, made-up expectations) is prevented in the writer; omissions and merges are quick for
the review. If invention recurs, add a revise pass that may **only delete**: never add, rewrite, reorder
or renumber.

**Next: the model comparison.** Same brief and prompts; Sonnet/Sonnet, Opus/Opus, and Sonnet writing with
Opus auditing (the audit pass gets its own model setting), scored against the known-issue checklist.

## Model comparison, and the decision (v6–v9)

The same brief and the same two prompts, four model pairings (outputs in `examples/`):

| | v6 Sonnet / Sonnet | v8 Sonnet / Opus | v7 Opus / Opus | v9 Opus / Sonnet |
|---|---|---|---|---|
| Runbook a responder reads | a one-incident "Do not", gate window dropped, an invented shared wait, a name | same as v6 | clean: no names, window kept, no one-incident "Do not"; better steps and Expect lines | same as v7 |
| Audit: names / clock times | 24 / 5 | 0 / 0 | 0 / 0 | 16 / 2 (mostly open questions; two in gate lines) |
| Gates whole (window, approval, wait) | yes | yes | yes | yes |
| Gate kinds right | yes | no: one-off guidance as "never" | no: one-off guidance as "never" | yes |
| Cost | lowest | medium | highest | medium |

**Decided: Opus writes, Sonnet audits.** The faults that reach a responder come from the writer, and Opus
fixed in one build every writer fault Sonnet repeated across three. Opus auditing made the one
guardrail-sensitive mistake (one-off guidance as a "never" rule) both times; Sonnet classified every gate
correctly. Opus/Opus costs the most and is not better where it matters. (One build per pairing; the gaps
were large and consistent, not marginal.)

**Names, settled:** allowed in the open questions only, because they are the agenda for the interviews
and the interviewer needs to know whom to ask (the product owner's original rule was "no names in the main
sections"). Banned in the runbook, the reasons and especially the gates: a gate line names a role or
organisation, or "a responder", never a person, because gates become rules people approve.

**One-off instructions are not rules** (after v10). Every audit in the comparison except one turned a
responder's one-off "bounce the application pool, not the database" into "Never, stated as a rule: restart
the database", whichever model audited; so it was a prompt gap, not a model difference. The audit prompt now
says an instruction given for one incident ("do X, not Y") is "Declined, not a rule" for Y, with the
instruction as its reason; "never" needs someone to have said the action must not be done in general, or
that doing it was wrong.

**The positive case too** (after v11). The one-off rule alone over-corrected: the one genuine rule in the
data, a lesson recorded as "don't raise it, last time that tipped the database over", was demoted to a
decline. The audit prompt now gives both sides of the boundary: "don't do X, last time it broke Y", or a
lesson recorded as "don't do X", is a rule; "do X, not Y" for one incident is not; the same action declined
elsewhere for another reason is its own line. Tuning the gates by prompt stops here: every gate goes to a
person in the review, and the audit flags doubtful ones.

## The brief on Opus (v13)

Same four Sonnet incident summaries; the brief rewritten by Opus (brief v3), then the runbook by Opus with a
Sonnet audit (v13), against v12 from the Sonnet brief. The Opus brief kept each incident's own numbered
sequence, stated where they diverged, and kept speakers and details the Sonnet brief lost; v13 then carried
facts no earlier runbook had: a dba confirming the standby was in sync before the failover, the alert
thresholds, a medium event before the critical one as an early sign, and the stated reason not to restart
the other database. The rest of the quality bar held (no names, gate kinds right, the gate whole).

**Decided: Opus writes the brief by default** (`LORE_BRIEF_MODEL`); the incident summaries stay on Sonnet.
The gain was information recovered from the same summaries, so the loss was in the Sonnet brief, not the
summaries; the brief is one call per group, the summaries one per incident. One group, one sample: to
confirm on other groups.

**The incident summaries stay on Sonnet** (after a blind test of Sonnet against Opus on the same four
incidents: Opus slightly better in all four, no core fact dropped by either; the cost scales per incident).
Details in `summary-model-test.md`. The models are now: summaries Sonnet, brief Opus, runbook written by
Opus and audited by Sonnet.
