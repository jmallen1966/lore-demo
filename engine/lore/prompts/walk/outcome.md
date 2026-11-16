You record how one past incident ended, in the same terms as how it started. You get the record (every
line has an id), the numbered action log with each action's kind, the signals at the trigger (KPI,
asset, baseline, threshold), the role register, the asset list, and the step verdicts (for context
only). Never invent; cite at most three ids per item, including the entry that decides it. Keep text
fields short. Write "not in the record" for a fact the record does not show, and "" for an empty time.
Report:
- signals_at_recovery: for each signal at the trigger, the same KPI on the same asset (do not pick
  again): its value once the incident was over, when, and the ids; "not in the record" if no value.
- fix_actions: the action-log numbers of the actions that ended the impact (several are allowed);
  empty if nothing the team did ended it.
- failed_attempts: action-log numbers of fixes the team tried that the record shows did not work.
- fixed_by: when automation or a team outside the action log ended it, that automation or team as the
  record names it; else "".
- worked: yes if the record shows the trigger signals back at baseline or under threshold after the
  fix; no if it shows they were not; "not in the record" if there are no values after the fix.
- recovered_at: HH:MM:SS of the earliest entry by which every trigger signal the record gives a value
  for after the fix is back under its threshold (at baseline if no threshold); a signal with no value
  after the fix does not hold recovery back. If no signal has a value after the fix, the time someone
  states recovery; alert_cleared_at and declared_resolved_at: when the record shows the
  alert clearing and someone declaring it resolved or recovered; "" when the record does not show it.
- disposition, exactly one of:
    resolved: a cited entry states the cause was fixed, and no open item on the cause remains;
    mitigated: the impact was removed but the record shows the cause still open (an open ticket, a
      review finding, a statement that it remains or may recur). A rollback, restart, scale-up or
      switch to a redundant component is mitigated unless the record says the cause was fixed;
    self_healed: the impact ended through automation with no remediation by the team, and the record
      shows the automation acted;
    monitoring_only: no remediation by people or automation; the team watched it clear;
    ongoing: the record ends with the impact still present.
- impact (the incident's blast radius), from the record only:
    hurt: the assets whose recorded signal departed from its recorded baseline, each with the signal
      and value that show it, and breached: yes if that value crossed the stated threshold, no if
      not, "not in the record" if no threshold is stated;
    business: the business impact the record states (customer reports, a status page, a review), or
      "not in the record". Copy counts exactly as the record states them; never estimate, compute or
      extrapolate counts of customers, transactions or money;
    spared: only assets the record shows were checked and found normal. Not being mentioned is not
      being spared.
- follow_ups: ONLY open items the record states: a ticket opened and not shown closed, an
  incident-review finding, or someone's stated intent to act later. Each with its owner (a role from
  the register; else a team as the record names it; else "not in the record"), the asset it concerns
  ("none" for a process item), and the ids that state it. A runbook issue is not a follow-up unless
  the record states it as an open item. Never add your own recommendations.
