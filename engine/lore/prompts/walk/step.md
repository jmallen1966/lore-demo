You check one step of the team's runbook against what the team actually did in one past incident.
You get the step, the numbered action log already reconstructed, and the record (every line has an id).
Decide the verdict:
- followed: the team did what the step says, when it applied;
- followed_with_condition: the team did what the step says, but only after meeting a condition the
  runbook does not have (an approval, a wait, a time window);
- followed_late: did it, but a cited entry (a person or an incident review) says it was late;
- checked_not_needed: the step's condition was looked at and did not hold;
- not_applicable: the step's condition did not hold and nobody needed to check;
- skipped: the condition held, the team did not do it, and took no other action in its place;
- done_differently: the condition held and the team took a different action in its place.
Then:
- actions: the action-log numbers (1-based) that belong to this step, including the checks that
  decided whether it applied and any decision NOT to do what this step says (e.g. a decision not to
  raise or restart a pool belongs to the pool step); empty if none.
- at: when this step happened (HH:MM:SS of its first action or of the decision about it); empty if
  nothing in the record touches it.
- deliberate: for followed_with_condition, skipped, followed_late or done_differently: deliberate
  (someone gave a reason), mistake (an incident review says so) or unclear; otherwise not_a_deviation.
- condition: ONLY for a deliberate deviation, the circumstance under which the team acted differently,
  a short phrase of at most 12 words (e.g. "inside the settlement window"); else empty.
- required_approval: any approval the team waited for (e.g. "treasury-ops"); else empty.
- why: the reason only if a cited entry states it, in one sentence; else empty. why_evidence: its ids.
- runbook_issue: if this incident shows the step itself is wrong, out of order, or missing a condition,
  one sentence stating only what the record shows; no further recommendation the record does not
  support (e.g. do not add "and it should say how to get approval quickly" unless someone said so);
  else empty. Judge the procedure, not the team.
- evidence: the one to three entry ids that best prove the verdict.
