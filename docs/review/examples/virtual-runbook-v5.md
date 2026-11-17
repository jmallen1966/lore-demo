## When it applies
An ITSI KPI threshold event on the payments stack (payments-db or ledger-db-2 db_connections_pct, payments-api pool_in_use_pct, pool-monitor alert) creates an episode via aggregation policy "payments-api service health". A ServiceNow ticket, a PagerDuty incident on payments-sre and a Slack channel are created automatically.
Early signs to check: db_connections_pct, pool_in_use_pct and error_rate_pct in ITSI; whether connections jumped suddenly or climbed gradually; whether storage_latency_ms rose first.
Not this runbook if the first signal is storage latency rather than connections (1 of 4): that incident was a degraded payments-db primary.

## Roles
- payments-sre primary on-call: paged first (by push and SMS via the ServiceNow integration); acknowledges, investigates, declares severity and posts updates.
- Database engineering on-call: requested by the payments-sre primary on-call to read the session list on payments-db (1 of 4).
- dba on-call: requested by the payments-sre primary on-call when storage was slow (1 of 4).
- Incident commander: named in 1 of 4 (a responder took IC); the brief does not say why.
- treasury-ops: approves failover (1 of 4).
- Other responders joined the channel; their roles are not stated.

## Severity and communication
All tickets start at priority 3 - Moderate.
- The payments-sre primary on-call raised to SEV2 / priority 2 - High (2 of 4) and to SEV1 / priority 1 - Critical (1 of 4). The brief does not record the reason or the rule for either.
- One incident stayed at P3 with no incident declared, on a direction from a responder to monitor only and revisit if still firing after 20 minutes.
- Updates were posted through the ticket and PagerDuty, twice each in the three declared incidents, with one early and one at recovery or resolution. Recipients are not recorded. No stakeholder updates in the undeclared incident. No customer-facing communication is recorded.

## Before you start
PagerDuty, the Slack channel, the ServiceNow ticket, ITSI KPIs (db_connections_pct, pool_in_use_pct, error_rate_pct) and pool-monitor. The deploy log was used in 1 of 4. Consoles or commands for the other checks are not recorded. Access: not recorded.

## Procedure
No incident followed this order in full; the sequences differed.

1. [acknowledge-page] Acknowledge the PagerDuty page as the payments-sre primary on-call. (4 of 4)
   How: PagerDuty
   Expect: not recorded

2. [check-recent-deploys] Check when payments-api last deployed. (4 of 4)
   How: deploy log (1 of 4); otherwise not recorded
   Expect: a deploy within the window would implicate it; the deploys seen were 6 days ago, none in 12h, or none in days

3. [check-error-rate-and-load] Check error rate and request or connection-open rate. (4 of 4)
   How: ITSI error_rate_pct; other tools not recorded
   Expect: whether load is flat or the connection count jumped

4. [check-storage-latency] Check storage latency and replication on the database. (2 of 4)
   How: not recorded
   Expect: storage_latency_ms elevated points to the slow-storage case

5. [rule-out-other-jobs] Rule out fraud-scoring, reporting-job and recon-batch by checking their volume, schedule or last run. (4 of 4)
   How: not recorded
   Expect: fraud-scoring volume normal; reporting-job idle; recon-batch not running (it starts at 02:00)
   Varied: recon-batch start matching the connection jump was accepted as the cause instead of ruled out.

6. [declare-severity] Declare a severity as the payments-sre primary on-call. (3 of 4)
   How: ticket work note and PagerDuty
   Before: the brief records no gate or rule for declaring
   Varied: one incident declared none and monitored only.

7. [determine-cause] Determine the cause of the connection saturation.
   7.a If the connection jump matches the start of a scheduled batch and error rate is low: go to [monitor-batch-run]
   The records don't establish how to choose between the others. What responders saw:
   - idle sessions from reporting-job on payments-db, found by database engineering → precedent 'Idle sessions from reporting-job'
   - open connections growing linearly with many idle 30+ min → precedent 'payments-api connection leak'
   - storage latency rising first with connections and pool high → precedent 'Degraded payments-db primary storage'

8. [monitor-batch-run] Leave it and monitor; revisit if still firing after 20 minutes, as directed by a responder. (1 of 4)
   How: note in the ticket
   Before: wait 20 minutes before revisiting
   Expect: connections and pool fall as the batch finishes

9. [request-specialist-oncall] Request the database engineering or dba on-call as the payments-sre primary on-call. (2 of 4)
   How: PagerDuty request
   Expect: the on-call accepts and joins the channel

10. [do-not-restart-pool-pods] Do not restart payments-api pods or the pool. (declined in 2 of 4)
    Why: they would just reconnect into the same full database
    Why: they would reconnect into the same slow queries
    Varied: the pool was restarted in the connection-leak case on a dba's guidance (see precedent).

11. [do-not-raise-pool] Do not raise or bump the pool. (declined in 2 of 4)
    Why: last time raising it tipped the database over
    Why: the database is the bottleneck, not the pool

12. [do-not-fail-over-early] Do not fail over the database without approval. (declined in 2 of 4)
    Why: failover would drop in-flight writes
    Why: no failover until treasury-ops says so

13. [do-not-kill-long-queries] Do not kill long-running queries. (declined in 1 of 4)
    Why: they would retry straight back in

## Precedents
### Idle sessions from reporting-job (1 of 4)
What responders saw: connections near max on payments-db with the pool saturated, traffic flat, no recent deploy, and idle sessions in the payments-db session list from reporting-job.
Diverged at: [determine-cause]
What was done: database engineering read the session list and identified idle reporting-job sessions; a responder ended them.
Gate: none recorded.
Not done, and why: pool restart and pool raise declined (see steps).
Outcome: signals recovered; the payments-sre primary on-call waited and resolved once stable. Follow-up with the reporting owners is open.

### payments-api connection leak (1 of 4)
What responders saw: db_connections_pct climbing gradually rather than jumping, open connections growing linearly with many idle 30+ min, flat request rate, ledger-db-2 affected.
Diverged at: [determine-cause]
What was done: the payments-api pool was restarted on a dba's guidance; ledger-db-2 was not restarted. The tool is not recorded.
Gate: none recorded.
Not done, and why: raising max_connections and failover were not done; the reason given for failover was dropped in-flight writes.
Outcome: connections normal and error rate recovering after the restart; resolved. The leak itself is left open under a problem record.

### Degraded payments-db primary storage (1 of 4)
What responders saw: storage_latency_ms rose first, then connections, pool and error rate; no recent deploy; connection open rate flat. What distinguished it from the others beyond that is not recorded.
Diverged at: [determine-cause]
What was done: IC taken by a responder; storage provider ticket opened; dba on-call requested; failover to the standby requested from treasury-ops and held until its approval, then performed.
Gate: treasury-ops approval before failover.
Not done, and why: pool restart (reconnect into the same slow queries), pool bump (the database is the bottleneck), killing queries (they would retry straight back in).
Outcome: error rate under 0.5% after failover; resolved. The storage provider ticket stays open.

## Closing
Confirm recovery in ITSI: connections and pool back to normal and error rate low (under 0.5% was the call made in one incident). Wait while stable before closing (one incident waited 15 minutes). Resolve the ticket and PagerDuty incident; the system closes the ticket later. Link the problem record where one exists. Follow-ups as recorded: reporting owners (reporting-job idle sessions) and the storage provider ticket.

## Gates and things not to do
- Only if: fail over the database (failover to standby) — approval from treasury-ops obtained first; the request was sent and the wait ran from request until approval was recorded, during the settlement window; failover started only after approval — treasury-ops — [do-not-fail-over-early]
- Only if: fail over the database (failover to standby) — approval from treasury-ops obtained first, with the wait for the reply, during the settlement window — treasury-ops — [Degraded payments-db primary storage]
- Only if: revisit the monitor-only decision — only if the alert is still firing after 20 minutes; the 20-minute condition was not reached — direction given by Lena (role not stated) — [monitor-batch-run]
- Never, stated as a rule: raise the pool — Marco said "Don't raise the pool" because last time it tipped the database over — [do-not-raise-pool]
- Declined, not a rule: restart payments-api pods or the pool — in INC0010001 they would just reconnect into the same full db; in INC0010004 they would reconnect into the same slow queries; it was restarted in INC0010002 on Dana's guidance — [do-not-restart-pool-pods]
- Declined, not a rule: bump the pool — Mei said it would not help, the db is the bottleneck not the pool — [do-not-raise-pool]
- Declined, not a rule: fail over ledger-db-2 — failover would drop in-flight writes — [do-not-fail-over-early]
- Declined, not a rule: kill long-running queries — they would retry straight back in — [do-not-kill-long-queries]
- Declined, not a rule: restart ledger-db-2 — Dana said not to restart ledger-db-2 (bounce the payments-api pool instead); reason not recorded beyond that — [payments-api connection leak]
- Declined, not a rule: raise max_connections — Mei said neither this nor failover felt great at 97%; no other reason recorded — [payments-api connection leak]

## Appendix A. Why
- [acknowledge-page] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: not recorded.
- [check-recent-deploys] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: to rule out a deploy (last deploy 6 days ago, none in 12h, or none in days).
- [check-error-rate-and-load] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: not recorded as a stated reason; checks showed traffic or request rate flat in INC0010001 and INC0010002, error rate low in INC0010003 and a flat connection open rate in INC0010004.
- [check-storage-latency] (incidents: INC0010001, INC0010003; INC0010004 had latency as the first signal) Why: not recorded.
- [rule-out-other-jobs] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: to rule out fraud-scoring, reporting-job and recon-batch as the cause; in INC0010003 the recon-batch start matched the jump and was accepted as the cause.
- [declare-severity] (incidents: INC0010001, INC0010002, INC0010004) Why: not recorded. INC0010003 declared none.
- [determine-cause] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: not recorded as a reason; causes were stated per incident.
- [monitor-batch-run] (incidents: INC0010003) Why: Lena said it is the 2am recon batch, leave it unless still firing after 20 minutes.
- [request-specialist-oncall] (incidents: INC0010001, INC0010004) Why: not recorded.
- [do-not-restart-pool-pods] (incidents: INC0010001, INC0010004; restarted in INC0010002) Why: they would just reconnect into the same full db (INC0010001) / the same slow queries (INC0010004).
- [do-not-raise-pool] (incidents: INC0010001, INC0010004; INC0010002 not performed) Why: last time it tipped the database over (INC0010001); db is the bottleneck, not the pool (INC0010004).
- [do-not-fail-over-early] (incidents: INC0010002, INC0010004) Why: failover would drop in-flight writes (INC0010002); no failover until treasury ops says so (INC0010004).
- [do-not-kill-long-queries] (incidents: INC0010004) Why: they would retry straight back in.
- [Idle sessions from reporting-job] (incidents: INC0010001) Why: cause stated by Marco as idle sessions from reporting-job; why the job left idle sessions not recorded.
- [payments-api connection leak] (incidents: INC0010002) Why: Ravi recorded a payments-api connection leak; connections grew linearly with many idle 30+ min; Dana said it looks like the app side.
- [Degraded payments-db primary storage] (incidents: INC0010004) Why: Jun recorded a degraded payments-db primary; PRB0040004 records storage latency degradation; underlying cause not stated.
- Gate: treasury-ops approval before failover (incidents: INC0010004) Why: Priya said no failover until treasury ops says so; the reason for the approval is not recorded beyond that.
- Gate: 20-minute revisit (incidents: INC0010003) Why: not recorded beyond Lena's direction.

## Appendix B. Written procedures referred to
- [do-not-raise-pool] / [payments-api connection leak]: in INC0010002 Mei said the "runbook says raise max_connections or fail over the db. neither feels great at 97%"; the runbook is not named and the team did not follow it.
- No written procedure was referred to in INC0010001, INC0010003 or INC0010004.

## Appendix C. Open questions
The on-call responders
- [declare-severity]: why SEV2 or SEV1 was declared at those moments in INC0010001, INC0010002 and INC0010004, and what decided between them.
- [monitor-batch-run]: why no incident was declared in INC0010003; why the close code was "No resolution provided".
- [payments-api connection leak]: what was done to restart the pool; how others were requested to join in INC0010002.
- [Idle sessions from reporting-job]: how the sessions were ended.
- [check-recent-deploys], [check-error-rate-and-load], [check-storage-latency], [rule-out-other-jobs]: the tools or dashboards used.
- [Degraded payments-db primary storage]: commands used for the failover; why the approval took until it came; why Jun became IC.
- [acknowledge-page]: expected result not recorded.
- [request-specialist-oncall]: reasons for requesting not recorded.
- Roles to confirm: none marked (assumed).
- Conflicting accounts: INC0010001 first event 10:42:00 vs episode 10:35:00, and pool-monitor 94% vs KPI 96%; INC0010002 recovery at 14:28 vs normal at 14:24:30, and 90% vs 95% threshold; INC0010003 alert at 02:03 vs KPI events at 02:01; INC0010004 error rate 6.4% vs 8%, failover time 17:34 vs 17:33:30.
A specialist team
- [Degraded payments-db primary storage]: why storage latency degraded on payments-db (storage provider ticket open).
- [do-not-raise-pool]: what happened last time the pool was raised.
- [Idle sessions from reporting-job]: why reporting-job leaves idle sessions.
The owner of the service or the business
- [Degraded payments-db primary storage]: who at treasury-ops approved, and the rule for the approval.
- [monitor-batch-run]: who Lena is and what authority she had.
- [payments-api connection leak]: which runbook Mei cited; whether the leak is being fixed (PRB0040002).
- [do-not-restart-pool-pods]: why a restart was right in INC0010002 but declined in INC0010001 and INC0010004, beyond the circumstances noted.
- Distinguishing signs between the three precedents under [determine-cause]: not recorded; the brief does not record how to choose.
The runbook against the brief
- [When it applies]/[Roles]: "1 of 4" for the storage-latency-first incident is supported, but the instruction "Not this runbook" for it is not in the brief; that incident is included in the group and its brief covers it.
- [Roles]: database engineering on-call is written as requested to read the session list; the brief shows Marco reading the session list after being requested, but not that this was the purpose of the request.
- [Roles]: dba on-call written as requested "when storage was slow"; the brief gives no reason for the request.
- [Roles]: "a responder took IC" without role is consistent with the brief.
- [Severity and communication]: updates "one early and one at recovery or resolution" in all three declared incidents; INC0010001 second update at 11:06:00 was before resolution; INC0010004 first update was at 16:38 about the failover hold, and the brief does not label it early.
- [Before you start]: "The deploy log was used in 1 of 4" is supported.
- [check-recent-deploys]: "a deploy within the window would implicate it" is not recorded in the brief.
- [check-storage-latency]: "2 of 4" is a count the brief does not directly support: INC0010001 (10:52:40) and INC0010003 (02:06:05) checked it; INC0010004 had it as first signal.
- [determine-cause] 7.a: the condition "error rate is low" and the pairing to a go-to are written as a branch; the brief shows it from a single incident (INC0010003).
- [declare-severity]: "Before: the brief records no gate" is consistent; but the step merges SEV2 and SEV1 declarations, and "3 of 4" is supported.
- [monitor-batch-run]: Lena's direction came from a responder whose role is not stated, and the "Expect" line is drawn from one incident.
- [request-specialist-oncall]: merges database engineering (INC0010001) and dba (INC0010004) requests into one step.
- [do-not-restart-pool-pods]: written as a Do not; the brief records declining, not anyone saying never. Combines pods and pool.
- [do-not-raise-pool]: merges raising and bumping; the brief records Marco's "Don't raise the pool" as a lesson in one incident, but the runbook counts "declined in 2 of 4".
- [do-not-fail-over-early]: "without approval" applies the INC0010004 approval to INC0010002, where no approval was recorded and the reason was in-flight writes; the gate is missing the settlement window and the wait the brief records with it.
- [Degraded payments-db primary storage]: Gate omits the settlement window recorded with it.
- [Closing]: "Link the problem record where one exists" and the 15-minute wait are from INC0010001 and written as shared practice; follow-ups for reporting owners come from a single incident.

## Appendix D. Coverage and gaps
- Detection: shown. All four started with an ITSI KPI threshold event and automatic ticket, PagerDuty and channel creation.
- Triage: shown. Deploy, load, jobs and latency checks recorded; sequences differed.
- Mitigation: shown partly. Actions differed by incident (ended idle sessions, pool restart, no action, failover); tools and commands are not recorded.
- Verification: shown partly. Recovery was called from signals; INC0010001 waited for 15 minutes stable; INC0010004 called error rate under 0.5%; INC0010003 and INC0010002 have little recorded.
- Communication: shown partly. Updates by Ravi or Jun in three incidents; recipients not stated; no customer-facing communication recorded.
- Follow-up: shown partly. Follow-up with reporting owners (INC0010001) and the storage provider ticket (INC0010004) are open; none recorded for INC0010002 and INC0010003.
- Needed but not given by the brief: commands or consoles for checks, session ending, pool restart and failover; access; the reason for severity declarations; who approved at treasury-ops; the distinguishing signs between precedents.
