You get the runbook's steps and, for each incident that used the runbook, the items the team did that the
runbook does not have, each with an id, the runbook step it came after, its actions (each with its kind:
change, no_action or check) and evidence.

Report:
- clusters: group the items that are the same practice across incidents, however they are worded. Every
  item in exactly one cluster; an item seen once is its own cluster. Group by what was done and to which
  kind of asset, not by wording; never group a decision not to act with an action that was taken. For each:
  - name: a few words naming the practice;
  - practice: one sentence: what the team does;
  - state: when the team does it, starting "when", "while", "until" or "during", or "always";
  - members: the item ids;
  - evidence: one to three refs per incident that best show it.
- guardrail_candidates: hard limits in these items, for a later step to decide as guardrails. Only from a
  decision not to act with the team's stated reason (type never), or an action an incident review or the
  person responsible called an error (type never). For each:
  - rule: one sentence, "never ..." or "... only if ...";
  - state: when it applies, starting "when", "while", "until" or "during", or "always";
  - approver: the role or team whose approval it needs, else "";
  - incidents that support it; evidence;
  - against: incidents where the team did it in that state anyway; against_evidence. [] if none.
  [] if none.
