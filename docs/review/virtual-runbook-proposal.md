# The virtual runbook: revised proposal

Built from `virtual-runbook-review-pack.md` and two reviews (an independent agent and an outside reviewer).
Decided 2026-11-17: go with these recommendations, good enough to build, to refine later.

## What changed, in short

1. **One spine.** Checks and actions interleave in practice, so "first checks" and "procedure" are one
   sequence. Triage lines are marked (triage). Holds, quotes and open questions point at lines; they do
   not restate them.
2. **Done in / Declined in / Not mentioned in, on every line.** "Seen in" alone made a practice of two
   incidents look standard and hid the incidents that explicitly declined it.
3. **Stable identifiers, not positions.** Each line has an identifier made from its own action
   (`[hold-failover-for-approval]`); numbers are for reading only. Rules and guardrails will attach to
   identifiers. Detecting an identifier that disappears on a rebuild is for the rules stage.
4. **No invented conditions, rules or commands.**
   - a branch condition is written as a condition only where a record states it as the reason;
     otherwise "condition not stated", with what each incident did and the circumstances at the time;
   - a cause concluded later goes under "Found later", never into the condition;
   - "never" only where a record says the action must not be taken, or that taking it was wrong;
   - tools, commands, values and windows exactly as the brief gives them, or "command not in the brief".
5. **Written as practice, not instruction:** "Responders checked…", not "Check…".
6. **New sections:** before you start; when it does not apply; if the procedure does not resolve it;
   practices in every incident; causes and conditions; brief gaps.
7. **The judge's and the interviewers' material in an appendix.**

Not taken: the outside review's "blocker" that the brief cannot carry commands. It can: the summary and
the brief both have a "what was needed" heading and a word-for-word rule. The example brief has none
because the demo records contain none (a gap in the demo data).

## The sections

0. **Built from** (written by code): the group, the incidents, the brief version, the model and the prompt.
   For a group of one: "Written from one incident. This is one incident's path, not a procedure seen
   across incidents."
1. **When it applies:** what fires, on what, the early signs before it, how responders recognised it.
2. **When it does not apply:** incidents in the group that began the same way but turned out to be
   something else, and what told them apart. "None in this group" if none.
3. **Impact and severity:** what was affected and for whom; how severity was set, changed and announced.
4. **Roles and escalation:** the roles involved, who is paged and pulled in, on what condition. "Role not
   stated" where no record states one; the name goes in the evidence.
5. **Before you start:** the access, permissions, tools, dashboards and connections responders needed,
   exactly as the brief gives them; "not in the brief" where it gives none.
6. **Branch map:** every decision point with its branches and the incidents in each, as a list. No prose
   summary.
7. **Procedure as practised:** one sequence, from the first check to recovery.
   - Each line: a number for reading, an identifier, a type (check, action, wait, decision, declined,
     gate, handoff, comms), (triage) where it only establishes what is happening, the actor (role or
     automation), the target as the records name it, the tool or command exactly, any gate stated in full,
     the recorded times where the records show how long it took.
   - Under each line: **Done in** (incident and citation), **Declined in** (incident, the reason quoted,
     who said it), **Not mentioned in** (incidents that reached this point and did neither). An incident
     that never reached this point is not listed.
   - A decision point splits into branches. A branch's condition is written only as the records state
     it; otherwise "condition not stated", what each incident did and the circumstances at the time.
     "Found later:" holds the cause concluded afterwards. Every incident that reached a decision point is
     in exactly one branch or under Not mentioned.
   - Each branch ends with its own recovery and how it was confirmed (which signals returned to normal).
   - Variants that differ only in incidental detail stay under their branch as variants, not new
     branches. Branches with more incidents come first.
8. **If the procedure does not resolve it:** further escalation, reversal of earlier steps, who was brought
   in. "No incident in this group reached this point" if none.
9. **Communication:** updates, to whom, when, with what; each line with an identifier and evidence.
10. **Practices in every incident:** checks, actions or communications present in every incident whatever
    the branch, for rules that apply to the whole procedure.
11. **Closing and after:** when and how it was closed (close codes and notes), problem and change records,
    follow-ups, lessons stated.
12. **Holds, approvals and things not to do:** an index for the later rule stage. Each entry: the line
    identifier; "only if" or "never"; the action and target; when it applies and when it does not, as
    recorded; who approves; the reason quoted; any statement made as a rule, with who said it; the
    incidents behind it and those that went the other way. The gate itself is stated in full only in its
    line.
13. **Causes and conditions:** each cause as stated, who stated it and when; the context it arose in
    (windows, recent changes, schedules); the incidents.

**Appendix (for the judge and the interviews; not part of the procedure):**
- **A. Written procedures referred to:** what responders said about a written runbook or procedure,
  quoted, with the line identifier.
- **B. Open questions:** the brief's open questions carried forward unchanged, then new ones (every
  "condition not stated", gaps, conflicting accounts, practice seen once), each naming line identifiers.
- **C. Brief gaps:** what this runbook needed that the brief did not give.

## Rules for every line

- Say only what the brief shows. Never a path that no incident followed.
- Name every incident; never "most", "usually", "typically", "standard", "always" or "should".
- People become roles; assets, services, values, thresholds and time windows keep their names and values.
- Never write a tool, command, query or threshold the brief does not quote; never infer a rule from
  values.
- Keep each stated reason separate, with its own incidents; do not merge reasons for the same action.
- A departure is called a mistake only if someone in the records called it one.
- One marker for uncertainty: inline ("seen once", "condition not stated"), with Open questions pointing
  at identifiers rather than restating.
- A group of one: no branches derived across incidents; every section written from that incident alone.

## Choices

- **Markdown, not JSON,** with the fixed line layout above (identifier, type, text, then the Done in /
  Declined in / Not mentioned in lines), so prose carries conditions and reasons and the lines can still
  be aligned by the judge.
- **From the brief alone.** If the writer needs more, it says so under Brief gaps, and the brief is fixed.
- **Replaces the walk-based design** in DESIGN.md. Kept from it, now as the model's output: every
  incident in exactly one branch; the incidents that went the other way; "mistake" only when called one.
- **Code checks only** that every incident the runbook cites belongs to the group (validation, not
  synthesis).
