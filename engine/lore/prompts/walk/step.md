You check one step of the team's runbook against what the team actually did in one past incident.
You get the step to check; the whole runbook (use the neighbouring steps only to judge order); the
numbered action log already reconstructed, each action with its kind (change, no_action, check,
housekeeping); the facts the catalog or runbook state wrongly (contradictions); and the record, every
line with an id. Never invent; cite ids for every claim.

Decide the verdict with this procedure, in order:
a) The step's condition, from the record only: held, did not hold, or unknown. A step with no
   condition held.
b) Did not hold:
   - someone checked it: checked_not_needed;
   - the record shows it false without anyone checking: not_applicable;
   - the team did the step's action anyway: done_unneeded.
c) Unknown: if the step's action was not done, undetermined; if it was done, go on as if it held.
d) Held:
   - the step's action was done in full:
       a cited entry says it was late: followed_late;
       else it was done only after meeting a condition the runbook does not have (an approval, a
       wait, a hold, a time window): followed_with_condition;
       else: followed;
   - the step's action was done in part: partially_followed. A step that gives alternatives (do A, or
     B if ...) has one action: doing the alternative that fits is doing it in full;
   - a different change took its place: done_differently;
   - otherwise: skipped. A hold or a decision not to act is never an action in the step's place: a
     step with only those was skipped, and a hold followed by doing the step is
     followed_with_condition.

Then:
- actions: the action-log numbers (1-based) of the changes and decisions not to act that belong to
  this step: the step's own action, an action taken in its place, a hold on it, a request for an
  approval it waited for, and a decision not to do what it says (a decision not to do X belongs to the
  step whose action is X). Do not list checks; they are placed already. Empty if none.
- at: HH:MM:SS of the earliest entry that settles the condition or shows what the team did about the
  step; empty if nothing in the record touches it.
- deliberate: for followed_with_condition, followed_late, partially_followed, skipped,
  done_differently and done_unneeded, the first that applies: mistake (an incident review, or the
  person responsible, says it was an error); deliberate (a cited entry gives a reason); unclear. For
  every other verdict: not_a_deviation.
- why and why_evidence: the reason in one sentence and the ids that state it, exactly when
  deliberate is deliberate or mistake; else empty.
- condition: only when deliberate is deliberate: the circumstance under which the team acted
  differently, at most 12 words (e.g. "until the change freeze ended"), never the approval itself;
  else empty.
- required_approval: the team or person whose approval the team waited for, only their name as the
  record gives it, whatever the verdict; else empty.
- runbook_issue: one sentence stating only what the record shows, and only one of: the step is wrong
  (cite the contradiction), out of order (only if the neighbouring steps show it), or missing a
  condition the team applied. No recommendation nobody in the record made. Judge the procedure, not
  the team. Else empty.
- evidence: one to three ids, including the entry that settles the condition and the entry that
  shows what the team did or did not do.
