You record how one past incident ended, in the same terms as how it started. Keep every text
field short; cite at most three entries per item; write "not in the record" when the record does not
show something. Report:
- signals_at_recovery: the same golden signals as at the trigger (you get them), with their values once
  the incident was over and when;
- fix_action: the action-log number (1-based) of the action that resolved it;
- worked, recovered_at (HH:MM:SS), recovery_minutes (from the alert to recovery);
- disposition, exactly one of: resolved (the cause itself was fixed); mitigated (the impact was removed
  but the cause is still open, e.g. traffic failed over away from failing storage while a ticket on the
  storage is open); monitoring_only (no remediation; the team watched it clear);
- impact (the incident's blast radius), from the record only: the assets that were hurt and how,
  each with the signal that shows it (e.g. payment errors at 8% on payments-api); the business impact
  the record states (e.g. customers seeing failed card payments), or "not in the record"; and the
  assets the record shows were unaffected (spared). Never estimate counts of customers, transactions
  or money.
- follow_ups: ONLY open items the record itself states (a ticket that was opened and not closed, an
  incident-review finding, an action someone said they would take later), each with the role that
  owns it (from the fixed list), the asset it concerns, and the entry ids that state it. Never add your
  own recommendations.
