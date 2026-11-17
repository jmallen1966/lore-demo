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
