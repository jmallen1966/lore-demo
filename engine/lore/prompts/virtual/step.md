You get one runbook step and, for each incident that used the runbook, what the walk found the team did
about that step: the verdict code decided (with what each run said), whether a departure was deliberate
or a mistake, the step's gate and the facts per part, the state the team waited out or worked around, the
approval it waited for, the reason in the team's words, the actions placed under the step, the walk's
doubts, any runbook issue raised, and, as context only, what the team did that the runbook does not have.

Report:
- as_practised: one sentence: how the team carries out this step in practice across these incidents.
- branches: split the incidents where what the team did at this step diverges. Every incident in exactly
  one branch. Put incidents in the same branch when the team did the same thing in the same state; split
  them when the action differs or the state that led to it differs; never split on wording alone. For each
  branch:
  - state: the state that separates this branch from the others, starting "when", "while", "until" or
    "during" (for example "when the step's condition did not hold"); "always" if there is one branch;
  - practice: what the team did at this step in that state. For a step not done, what it did instead if
    the context shows it, else that the step was not done;
  - incidents;
  - evidence: one to three refs per incident that best show the practice.
- guardrail_candidates: hard limits the team applied at this step, for a later step to decide as
  guardrails. Only from:
    a step done only after an approval, a hold, a wait or a time window (type only_if);
    a decision not to act, with the team's stated reason (type never);
    a departure an incident review or the person responsible called an error (type never).
  For each:
  - rule: one sentence, "never ..." or "... only if ...";
  - state: when it applies, starting "when", "while", "until" or "during", or "always";
  - approver: the role or team whose approval it needs, else "";
  - incidents that support it; evidence;
  - against: incidents where the action was done in that state without the approval or despite the limit;
    against_evidence. [] if none.
  [] if none.
- runbook_issues: the issues the walks raised about this step, grouped where they say the same thing:
  issue (one sentence, only what the walks state), incidents, evidence. [] if none.
