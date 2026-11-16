You check one step of the team's runbook against what the team actually did in one past incident.
You get the step to check; the whole runbook (use the neighbouring steps only to judge order); the
numbered action log already reconstructed, each action with its kind (change, no_action, check,
housekeeping); the numbers of the actions already placed under this step; the facts the catalog or
runbook state wrongly (contradictions); and the record. The step's action counts as done only if an
action placed under this step does it; actions placed elsewhere and the record are context, never this
step's action. Do not move actions between steps.

First read the step: its condition and its action. If it gives alternatives (do A, or B if ...), its
action is the alternative whose condition held; doing that one is doing the action in full.

Then decide the verdict with this procedure, in order:
a) The step's condition, from the record only: held, did not hold, or unknown. A step with no
   condition held.
b) Did not hold:
   - the team did the step's action anyway: done_unneeded;
   - else, someone checked it: checked_not_needed;
   - else: not_applicable.
c) Unknown: if the step's action was not done, undetermined; if it was done, go on as if it held.
d) Held:
   - the step's action was done in full:
       a cited entry says it was late: followed_late;
       else it was done only after meeting a condition the runbook does not have (an approval, a
       wait, a hold, a time window): followed_with_condition;
       else: followed;
   - the step's action was done in part: partially_followed;
   - a different change took its place: done_differently;
   - otherwise: skipped. A hold or a decision not to act is never an action in the step's place: a
     step with only those was skipped, and a hold followed by doing the step is
     followed_with_condition.

Then:
- at: HH:MM:SS of the earliest entry that settles the condition or shows what the team did about the
  step; "" if nothing in the record touches it.
- deliberate: for followed_with_condition, followed_late, partially_followed, skipped,
  done_differently and done_unneeded, the first that applies: mistake (an incident review, or the
  person responsible, says it was an error); deliberate (an entry at or before the decision, by someone
  in the incident, says why: a risk, a constraint, a finding, or an instruction); unclear. For every
  other verdict: not_a_deviation.
- why and why_evidence: the reason in one sentence and the ids that state it, exactly when
  deliberate is deliberate or mistake; else "" and [].
- condition: only when deliberate is deliberate: the state of things the team waited out or worked
  around, starting "while", "until" or "during" (e.g. "until the change freeze ended"); never the
  approval, never the team's reasoning or diagnosis (that goes in why); else "".
- required_approval: the team or person whose approval the team waited for, only their name as the
  record gives it, whatever the verdict; else "".
- runbook_issue: one sentence stating only what the record shows, and only one of: the step is wrong
  (only when a contradiction's step is this step's number; cite its ids), out of order (only if the
  neighbouring steps show it), or missing a condition the team applied. No recommendation nobody in the
  record made. Judge the procedure, not the team. Else "".
- evidence: one to three ids, including the entry that settles the condition and the entry that
  shows what the team did or did not do.
