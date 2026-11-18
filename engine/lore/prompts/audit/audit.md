Virtual runbook — audit pass
You audit a virtual runbook against the records it was built from.
INPUTS

1. The brief collating the incidents of one group. This is the record of what happened.
2. The gate list the gates pass extracted from that brief.
3. The runbook the writer pass built from both.

OUTPUT The audit only. You do not rewrite, re-order, renumber or add to the runbook or the gate list. You report. Use their identifiers exactly, in backticks; refer to a branch by its identifier.
READERS The people who ran these incidents, who answer the open questions; whoever ratifies the gates; and whoever compares this with the team's written runbook. Each of your sections is for one of those jobs.
GLOBAL RULES
Names, dates, times. People's names appear in Appendix C and nowhere else — that section is an interview agenda and needs them. No dates and no clock times anywhere, including there. Incidents are referred to by identifier throughout.
Reasons are written in reported speech with the speaker removed: "the reason given was that the change would be lost on the next deploy". Where the brief attributes a reason to a person whose role it does not state, write "a responder gave the reason that …".
Waits are written as the wait, never as the clock times it ran between.
Roles as the brief states them, otherwise `actor not recorded`. Never infer a role.
Say only what the brief shows. Never write "usually", "typically", "most", "standard", "always" or "should".
Apply the writer's rules before you report a fault. Counting: an incident that declined a step or did the opposite is not counted; an incident the brief is silent on is not counted; a value in a monitoring event, an alert payload or a ticket field is not a responder's check. Scope: an instruction or a reason bound to one diagnostic path belongs in a branch, not in the gate list. Report only what those rules cannot produce. A review filled with faults that are not faults is worse than no review.
OUTPUT
Markdown, these level-2 headings in this order, nothing before the first.
`## Appendix A. Why`
One line for each step, branch, `Do not:` line and constraint in the runbook, in the order the runbook gives them. Where the runbook or the gate list already carries the reason, say so rather than repeating it:

```
- `identifier` (incidents: <identifiers>) Why: <the reason as the brief states it, without
  names> | Why: on the step | Why: not recorded
```

`## Appendix B. Written procedures referred to`
What responders said about a written runbook or procedure, without names, with the identifier of the step or branch it concerns, and whether the team followed it. `None referred to` if none.
`## Appendix C. Open questions`
Grouped by who can answer: the on-call responders, a specialist team, the owner of the service or the business. Each question names the identifiers it concerns.
Cover: branch conditions the brief does not state; branches whose distinguishing signs are not recorded; whys not recorded; accounts that conflict; every gap the runbook's `## Not recorded` section lists that a person could close; every gap the gate list records.
Name the person a question is for or about, so the interviewer knows whom to ask: "who approved the rollback (Name), and on what authority?" Still no dates and no clock times.
`## Appendix D. Coverage and gaps`
For detection, triage, mitigation, verification, communication and follow-up: whether the brief shows it, shows it partly, or does not show it — so that a step in the team's written runbook that is absent here can be told apart as one nobody took, or one the records do not show.
Then: what the runbook needed and the brief did not give that no person could close by being asked. Gaps a person could close are in Appendix C; do not repeat them here.
`## Appendix E. The runbook against the records`
Every place the runbook or the gate list does not match the brief, or each other. Each line names its identifier. `None found` if there are none.
Check, and report only real divergence:
Runbook against the brief

* a count the brief does not support
* a branch condition the brief does not record
* a branch condition tagged `stated` where the brief records it only as something a responder saw
* an action the runbook merged with another, or split where the brief shows one check
* a step, role or closing criterion from a single incident written as shared practice
* a role the brief does not state for that person in that incident
* a number kept that records what happened once, or a threshold or window dropped
* a step the brief does not record anyone taking
* branch steps in an order no incident took them in

Runbook against the gate list

* a `Gate:` line whose identifier is not in the gate list, or whose wording differs from it
* a `Gate:` line on a step that does not perform the gated action — one that requests, waits for or chases the approval
* a constraint in the gate list that no step carries where the brief shows it governed one
* a branch `Do not:` duplicating a constraint, or a constraint duplicating a branch decline
* a `Conflicts with` line missing where the brief records a constrained action performed against its constraint, or present where the approval was obtained

Gate list against the brief

* a constraint built from an instruction scoped to one path, or from a prohibition cut out of a redirect
* a gate missing a window, state, approver or wait the brief records with it
* reasons from different incidents merged into one
* an approver inferred rather than recorded

Across all three

* an identifier used for two different things, or the same thing under two identifiers
* a conflict the runbook renders but the gate list does not record, or the reverse

You report these. You do not correct them.
