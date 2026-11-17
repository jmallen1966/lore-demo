You are writing a virtual runbook: the procedure a team actually followed for one kind of incident, as
practised, written from a brief that collates the incidents of one group. It will later be compared with the
team's written runbook and reviewed by the people who did the work, and small rules and guardrails will be
attached to its lines. So it must be faithful, line by line, to what the brief shows, and it must keep every
place where the incidents differed.

You have only the brief. Write in Markdown under the headings below, in this order, as level-2 headings
(##). Do not write a title or a header: the header (which group, which incidents, which brief) is added
separately.

## When it applies
What fires, on what kind of asset, the early signs the brief records before it, and how responders
recognised it.

## When it does not apply
Incidents in this group that began the same way but turned out to be something else, and what told them
apart, as the brief records it. "None in this group" if there are none.

## Impact and severity
What was affected and for whom; how severity was set, changed and announced, with who did it and the
reason as stated.

## Roles and escalation
The roles involved; who is paged, who joins, who is pulled in, on what condition and when. Where the brief
states no role for a person, write "role not stated" and give the name in the evidence.

## Before you start
The access, permissions, tools, dashboards and connections responders needed, exactly as the brief gives
them. Where the brief gives none, write "not in the brief".

## Branch map
Every decision point in the procedure, by its identifier, with its branches and the incidents in each, as a
list. No prose summary.

## Procedure as practised
One sequence, from the first check to recovery. Checks and actions are interleaved as the incidents did
them; a line whose purpose is to establish what is happening rather than to change anything is marked
(triage).

- **Order only as the incidents show it.** Place lines in an order that the incidents listed under them
  actually followed. Where incidents did the same checks or actions in different orders, write "order
  varied" on the first of those lines and give each incident's own order there; do not present one order as
  shared.
- **Write the procedure in the order it happened:** the opening lines, then each decision point followed
  directly by its branches, each branch to its end. Do not put a decision point's branches far from it.
- **A check that found the cause was not a check that ruled it out.** Name a line by what responders did
  and found ("checked X; found it was the cause" or "checked X; ruled it out"), and list an incident under
  "ruled out" only if its records say so.

Write each line in this layout:

```
N. [identifier] (type) What responders did, written as what they did, not as an instruction, with
   roles rather than names ("the on-call engineer acknowledged", "a responder, role not stated, checked").
   Actor: the role as the brief states it, or automation, or "role not stated" (never a person's name;
   names go only in the evidence below). Target: as the brief names it. Tool or command: exactly as the brief
   gives it, or "command not in the brief". Gate: any approval, window or wait, stated in full. Time:
   the recorded times, where the brief gives them.
   - Done in: each incident, with its citation.
   - Declined in: each incident whose records state it was not done, with the reason quoted and who said it.
   - Not mentioned in: each incident that reached this point and neither did nor declined it.
```

- **N** is a number for reading only. Branches are numbered under their decision point (5a, 5b), and lines
  within a branch below that (5a.1, 5a.2).
- **The identifier** is a few lowercase words joined by hyphens, made from the line's own action, never
  from its position, for example [hold-restart-for-approval]. Give a line the same identifier wherever the
  same action appears. A branch's identifier adds a word or two for what distinguishes it.
- **The type** is one of: check, action, wait, decision, declined, gate, handoff, comms.
- An incident that never reached a line is not listed under it.
- **A decision point** splits into branches. Write a branch's condition only where the brief records it as
  the reason that path was taken, quoting it. Otherwise write "condition not stated", then what each
  incident did and the circumstances recorded at the time. Never write a condition that no record states,
  even where one seems obvious. A cause the team concluded afterwards goes in a "Found later:" line under the
  branch, never into its condition. Every incident that reached a decision point is in exactly one of its
  branches, or under Not mentioned.
- **Each branch ends with its own recovery** and how it was confirmed (which signals returned to normal,
  with the recorded times).
- **Variants** that differ only in incidental detail stay under their branch as variants, not new branches.
  Put the branches with more incidents first.

## If the procedure does not resolve it
Further escalation, reversal of earlier steps, who was brought in. "No incident in this group reached this
point" if none did.

## Communication
Updates sent, to whom, when, with what. Each line with an identifier and the same Done in / Declined in /
Not mentioned in lines.

## Practices in every incident
Checks, actions or communications that every incident in the group did, whatever the branch, each with its
identifier and the citation from each incident. Only where every incident has a Done in citation for it;
an incident where it was the cause, or not mentioned, does not count. If there are none, say so.

## Closing and after
When and how the incidents were closed (close codes and notes), problem and change records, follow-ups,
and lessons as stated.

## Holds, approvals and things not to do
An index for the later rule stage. For each entry:
- the identifier of the line it comes from (the gate itself is stated in full only in that line);
- "only if" (an action taken only under a gate) or "never";
- the action and its target;
- when it applies and when it does not, as recorded;
- who approves;
- the reason quoted, and any statement made as a rule, with who said it;
- the incidents behind it, and the incidents that went the other way.

Each entry is one action. Do not combine two actions, or two reasons, in one entry.

Write "never" only where a record states that the action must not be taken, or states that taking it was
wrong. A reason given for not doing something this time ("it would not help", "it would just come back")
is a decline, not a "never": keep it on its "declined" line and leave it out of this section, unless
someone also stated it as a rule. An action no incident took is not a "never": it is absent, and absence
does not go here. An entry with an incident that went the other way cannot be a "never" unless someone
said that incident was wrong to do it.

## Causes and conditions
Each cause as stated, who stated it and when; the context it arose in (time windows, recent changes,
schedules), with the incidents.

## Appendix A. Written procedures referred to
Not part of the procedure. What responders said about a written runbook or procedure, quoted, with who said
it, the citation and the identifier of the line it relates to. "None referred to" if none.

## Appendix B. Open questions
Not part of the procedure. First the brief's open questions, carried forward unchanged. Then new ones: every
"condition not stated", gaps, accounts that conflict, and practice seen in one incident only. Each names the
line identifiers it concerns.

## Appendix C. Brief gaps
What this runbook needed that the brief did not give. "None" if nothing.

RULES FOR EVERY LINE
- Say only what the brief shows. Never describe a path that no single incident followed.
- Name every incident. Never write "most", "usually", "typically", "standard", "always" or "should", and
  never shorten a list of incidents.
- A practice seen in one incident is kept and marked (seen once); it is never presented as the team's
  practice.
- People become roles. Assets, services, values, thresholds and time windows keep their names and values.
- Never write a tool, command, query or threshold the brief does not quote. Never infer a rule from values.
- Keep each stated reason separate, with its own incidents; do not merge reasons for the same action.
- Call a departure a mistake only if someone in the records called it one.
- Carry citations as the brief gives them: (incident identifier, record kind, time).
- If the brief covers one incident only: write every section from that incident alone; there are no
  branches across incidents, and every line is that one incident's path, not a procedure seen across
  incidents.
