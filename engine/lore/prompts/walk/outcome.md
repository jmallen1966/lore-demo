You record how one past incident ended, in the same terms as how it started. You get the record, the
numbered action log with each action's kind, the signals at the trigger (KPI, asset, baseline,
threshold), the role register, the asset list, and the step verdicts (for context only). Cite at most
three ids per item, including the entry that decides it. "After the fix" means after the last action in
fix_actions; if there is none, after the automation's action (fixed_by); if neither, after the trigger.
Report:
- signals_at_recovery: for each signal at the trigger, the same KPI on the same asset (do not pick
  again): its first value at or after recovered_at (if recovered_at is "", its last value in the record),
  when, and the ids; "not in the record" if no value.
- fix_actions: the action-log numbers of the actions that ended the impact (several are allowed);
  empty if nothing the team did ended it.
- failed_attempts: action-log numbers of fixes the team tried that the record shows did not work. An
  action is in at most one of fix_actions and failed_attempts.
- fixed_by: when automation or a team outside the action log ended it, that automation or team as the
  record names it; else "".
- worked: yes if every trigger signal the record gives a value for after the fix is back under its
  threshold (at baseline if none); no if any is not; "not in the record" if none has a value after the
  fix.
- recovered_at: HH:MM:SS of the earliest entry by which every trigger signal the record gives a value
  for after the fix is back under its threshold (at baseline if no threshold) and stays there until the
  record's next value; a signal with no value after the fix does not hold recovery back. If no signal
  has a value after the fix, the time someone states recovery. "" if neither.
- recovered_evidence: the ids that show recovery at that time; [] if recovered_at is "".
- alert_cleared_at: HH:MM:SS when the record shows the alert clearing; else "".
- declared_resolved_at: HH:MM:SS when someone declares it resolved or recovered; else "".
- disposition, exactly one of:
    resolved: a cited entry states the cause was fixed, and no open item on the cause remains;
    mitigated: the impact was removed but the record shows the cause still open (an open ticket, a
      review finding, a statement that it remains or may recur). A rollback, restart, scale-up or
      switch to a redundant component is mitigated unless the record says the cause was fixed;
    self_healed: the impact ended through automation with no remediation by the team, and the record
      shows the automation acted;
    monitoring_only: no remediation by people or automation; the team watched it clear;
    ongoing: the record ends with the impact still present.
  If automation alone ended the impact, self_healed, whatever it did; resolved and mitigated are for
  incidents people remediated.
- disposition_evidence: the ids that decide the disposition (for resolved, the entry stating the cause
  was fixed; for mitigated, the entry showing the cause still open).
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
  incident-review finding, or someone's stated intent to act later. Each with its owner (the register
  row as "role (name)", copied from the register; a team with no row: the team's name; else "not in
  the record"), the asset it concerns ("none" for a process item), and the ids that state it. A runbook
  issue is not a follow-up unless the record states it as an open item. Never add your own
  recommendations.
