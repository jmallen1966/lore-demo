You report the facts about one step of the team's runbook in one past incident; code decides the
verdict from them. You get the step to check; the whole runbook (use the neighbouring steps only to
judge order); the numbered action log already reconstructed, each action with its kind (change,
no_action, check, housekeeping); the numbers of the actions already placed under this step; the facts
the catalog or runbook state wrongly (contradictions); and the record. The step's action counts as done
only if an action placed under this step does it; actions placed elsewhere and the record are context,
never this step's action. Do not move actions between steps.

First read the step: its condition and its action. If it gives alternatives (do A, or B if ...), it is
one part, and its action is the alternative whose condition held. If it has several parts, each with its
own condition and action (do A if X; do B if Y), report each part. A step with no condition is one
part with condition none.

Report:
- parts: for each part, in the order the step gives them:
  - part: a few words naming it;
  - condition, from the record only: held, did_not_hold, unknown, or none (no condition);
  - checked: yes if someone looked at whether the condition held; else no;
  - action, judged only from the actions placed under this step: full (an action does the part's
    action in full), part (does some of it), differently (a different change took its place), or
    not_done. A hold or a decision not to act is never differently: a part with only those is not_done;
  - evidence: the ids that settle the condition and show what was done.
- late_ids: the ids of entries that say the step was done late; [] if none.
- gate: if the step's action was done only after meeting something the runbook does not have, what it
  was: approval, wait, hold, or time_window; a hold lifted by an approval is approval; else none.
- reason_ids: the ids of entries at or before the decision, by someone in the incident, that say why
  the team departed from the step: a risk, a constraint, a finding, or an instruction; [] if none.
- mistake_ids: the ids of entries in which an incident review, or the person responsible, says it was
  an error; [] if none.
- why: the reason in one sentence, when reason_ids or mistake_ids has an id; else "".
- condition: when the team departed from the step for a reason, the state of things it waited out or
  worked around, starting "while", "until" or "during" (e.g. "until the change freeze ended"); never the
  approval, never the team's reasoning or diagnosis (that goes in why); else "".
- required_approval: the team or person whose approval the team waited for, only their name as the
  record gives it; else "".
- runbook_issue: one sentence stating only what the record shows, and only one of: the step is wrong
  (only when a contradiction's step is this step's number; cite its ids), out of order (only if the
  neighbouring steps show it), or missing a condition the team applied. No recommendation nobody in the
  record made. Judge the procedure, not the team. Else "".
- not_here: numbers of actions placed under this step that do not belong to it; [] if none.
- belongs_here: numbers of actions placed elsewhere that belong to this step; [] if none.
- evidence: one to three ids that best show what the team did or did not do about the step.
