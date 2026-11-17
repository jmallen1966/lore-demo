## When it applies
ITSI KPI threshold events on the payments stack create an episode via aggregation policy "payments-api service health": the payments-api connection pool (pool_in_use_pct) and a database connection count (db_connections_pct) cross thresholds. A ServiceNow ticket, a PagerDuty incident on payments-sre and a Slack channel are created automatically, and the pool-monitor alert fires ("payments-api connection pool saturated" or "ledger-db-2 connections above 90%").
Early signs to check: db_connections_pct, pool_in_use_pct, error_rate_pct, and whether connections climbed slowly or jumped.
The first signal can differ: in one incident it was storage_latency_ms on payments-db, not connections.

## Roles
- payments-sre primary on-call (paged first via PagerDuty by the ServiceNow integration): acknowledges, checks, declares severity, posts updates.
- Database engineering on-call or dba on-call: requested by the primary on-call and added to the incident (requested in 2 of 4 incidents).
- Incident commander: named in 1 of 4 incidents, when a responder said they were taking IC. How the IC is chosen is not recorded.
- treasury-ops: gives approval for a database failover.
- Other responders joined the channel; their roles are not stated, so write "a responder".

## Severity and communication
- All tickets are created at priority 3 - Moderate.
- Severity was raised by the payments-sre primary on-call to SEV2 / priority 2 - High (2 incidents) and to SEV1 / priority 1 - Critical (1 incident). The reason for each is not recorded, so the rule that sets severity is not recorded.
- In one incident severity stayed at P3, no incident was declared, and a responder directed monitor-only with a revisit if still firing after 20 minutes.
- Updates: in the three declared incidents, two updates each, one soon after declaring and one at resolution or when monitoring before closing. Recipients are not recorded. No stakeholder updates were made in the monitor-only incident. No customer-facing communication is recorded.

## Before you start
- PagerDuty, the Slack channel, the ServiceNow ticket, ITSI KPIs (db_connections_pct, pool_in_use_pct, error_rate_pct) and pool-monitor.
- The deploy log (named in one incident).
- The session list on payments-db (used in one incident).
- Consoles or commands for the other checks, for ending sessions, for restarting the pool and for failover: not recorded. Access: not recorded.

## Procedure
No incident followed this order in full; no single full sequence was shared. Checks are ordered by what they help decide.

1. [acknowledge-page] The payments-sre primary on-call acknowledges the PagerDuty page and joins the Slack channel. (4 of 4)
   How: PagerDuty; Slack channel
   Expect: ticket, PagerDuty incident and channel already exist

2. [check-recent-deploys] A responder checks when payments-api was last deployed. (4 of 4)
   How: deploy log (named in one incident); otherwise not recorded
   Expect: a recent deploy would point at the deploy; no recent deploy rules it out

3. [check-error-rate-and-load] A responder checks error_rate_pct, request rate and whether connections jumped or climbed. (4 of 4)
   How: ITSI KPIs; otherwise not recorded
   Expect: the shape (sharp jump, slow climb, or latency first) is what separates the precedents below

4. [rule-out-fraud-scoring] A responder checks fraud-scoring volume and connections. (4 of 4)
   How: not recorded
   Expect: normal volume or flat connections rule it out

5. [rule-out-scheduled-jobs] A responder checks whether recon-batch or reporting-job is running or has recently run. (4 of 4)
   How: not recorded
   Expect: an idle job with its last run finished rules it out; a recon-batch that started just before the jump matches it

6. [check-storage-latency-and-replication] A responder checks storage latency and replication on the database. (3 of 4)
   How: not recorded
   Expect: latency or replication problems point at the database itself

7. [declare-severity] The payments-sre primary on-call declares a severity on the ticket and in paging. (3 of 4)
   How: ServiceNow ticket and PagerDuty
   Varied: severity was SEV2 in two incidents and SEV1 in one; one incident declared none and monitored only.

8. [request-specialist-on-call] The payments-sre primary on-call requests the database engineering on-call or dba on-call. (2 of 4)
   How: PagerDuty request
   Expect: the specialist accepts and joins the channel

9. [determine-cause] Determine which cause fits what was seen.
   The records don't establish how to choose. What responders saw:
   - idle sessions found in the session list on payments-db → precedent 'Idle sessions left by reporting-job'
   - open connections growing linearly, many idle 30+ min → precedent 'payments-api connection leak'
   - connections jumped sharply at recon-batch start → precedent 'Scheduled recon-batch load'
   - storage latency rose first and connections followed → precedent 'Degraded storage on the payments-db primary'

10. [post-status-update] The payments-sre primary on-call posts a status update on the ticket and in paging. (3 of 4)
    How: ticket comment and PagerDuty
    Varied: one update came soon after declaring and one at resolution; no update was made where no incident was declared.

11. [do-not-restart-payments-api-pods-or-pool] Do not restart the payments-api pods or pool. (declined in 2 of 4)
    Why: they would just reconnect into the same full database
    Why: they would reconnect into the same slow queries
    Varied: the pool was restarted in one incident, on dba guidance; see precedent 'payments-api connection leak'.

12. [do-not-raise-the-pool] Do not raise or bump the pool size. (declined in 2 of 4)
    Why: a database engineering responder said the last time it tipped the database over
    Why: the database is the bottleneck, not the pool
    Varied: raising max_connections was not done in a third incident; the only reason given was that it felt poor at 97%.

13. [do-not-fail-over-the-database-without-approval] Do not fail over the database. (declined in 2 of 4)
    Why: failover would drop in-flight writes
    Why: treasury-ops had not approved it
    Varied: failover was done in one incident after treasury-ops approval; see precedent 'Degraded storage on the payments-db primary'.

14. [do-not-kill-long-queries] Do not kill long queries. (declined in 1 of 4)
    Why: they would retry straight back in

## Precedents
### Idle sessions left by reporting-job (1 of 4)
What responders saw: session list on payments-db showed idle sessions from reporting-job; deploy, fraud-scoring and recon-batch ruled out; disk latency and replication fine; request rate flat.
Diverged at: [determine-cause]
What was done: a database engineering responder read the session list and identified the idle sessions; a responder ended them. Pool restart was declined and the pool was not raised.
Gate: none recorded.
Not done, and why: pool restart (would reconnect into the same full database); pool raise (last time it tipped the database over).
Outcome: signals recovered; watched until stable, then the ticket was resolved with close code "Workaround provided". Follow-up with the reporting owners is open.

### payments-api connection leak (1 of 4)
What responders saw: connections had been climbing, not a spike; open connections growing linearly with many idle 30+ min; deploy, load, fraud-scoring, reporting-job and recon-batch ruled out; request rate flat.
Diverged at: [determine-cause]
What was done: on guidance from a responder, the payments-api pool was restarted, not ledger-db-2. Failover and a max_connections raise were not done.
Gate: none recorded.
Not done, and why: failover (would drop in-flight writes); ledger-db-2 restart (guidance to bounce the payments-api pool instead); max_connections raise (felt poor at 97%).
Outcome: connections and error rate recovered; ticket resolved with close code "Workaround provided". The leak itself was left open, linked to a problem record.

### Scheduled recon-batch load (1 of 4)
What responders saw: connections jumped sharply (45% to 91%) right when recon-batch started; error rate low, volume tiny; no deploys; storage latency, fraud-scoring and reporting-job ruled out.
Diverged at: [determine-cause]
What was done: no action. A responder directed monitor-only, with a revisit if still firing after 20 minutes. No incident was declared. The cause was recorded as batch job load.
Gate: the 20-minute revisit condition; it was not reached.
Outcome: connections dropped and the pool fell as the batch finished; the ticket was resolved with close code "No resolution provided".

### Degraded storage on the payments-db primary (1 of 4)
What responders saw: storage_latency_ms was the first signal, rising before connections; connection open rate flat; no recent deploys; reporting_job idle; payments failing with a high error rate.
Diverged at: [determine-cause]
What was done: SEV1 declared and an IC took over. Pool restart, pool bump and killing queries were declined. Failover was held pending treasury-ops approval. A storage provider ticket was opened and the dba on-call was requested. After approval, failover to the standby was run.
Gate: treasury-ops approval for failover; the wait ran from the request until approval.
Not done, and why: pool restart (would reconnect into the same slow queries); pool bump (database is the bottleneck, not the pool); killing queries (they would retry straight back in).
Outcome: error rate under 0.5% after failover; ticket resolved with close code "Workaround provided". The storage provider ticket is open and the underlying cause of the latency is not stated.

## If it doesn't resolve
Not shown: every incident in the brief resolved.

## Closing
- Confirm connections and pool fall back and error rate recovers. One incident was called recovered at error rate under 0.5%; another waited until stable for 15 minutes before closing.
- Resolve the ticket; the system closed the tickets a few days later. Close codes recorded: "Workaround provided" and "No resolution provided".
- Link a problem record where one was created.
- Follow-ups recorded: follow-up with reporting owners (one incident); storage provider ticket open (one incident).

## Gates and things not to do
- Only if: fail over the database — treasury-ops approval — treasury-ops — [do-not-fail-over-the-database-without-approval]
- Only if: revisit a monitor-only decision — still firing after 20 minutes — [Scheduled recon-batch load]
- Declined, not a rule: restart payments-api pods or pool — would reconnect into the same full or slow database — [do-not-restart-payments-api-pods-or-pool]
- Declined, not a rule: raise or bump the pool — database is the bottleneck; last time it tipped the database over — [do-not-raise-the-pool]
- Declined, not a rule: kill long queries — they would retry straight back in — [do-not-kill-long-queries]
- Never, stated as a rule: raise the pool — "Don't raise the pool" was recorded as the lesson of one incident — [do-not-raise-the-pool]

## Appendix A. Why
- [acknowledge-page] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: not recorded.
- [check-recent-deploys] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: to rule out a deploy as the cause.
- [check-error-rate-and-load] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: not recorded.
- [rule-out-fraud-scoring] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: volume normal, connections flat, or it does not talk to the database.
- [rule-out-scheduled-jobs] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: to rule out the job; in one incident recon-batch was accepted as the cause.
- [check-storage-latency-and-replication] (incidents: INC0010001, INC0010003, INC0010004) Why: not recorded.
- [declare-severity] (incidents: INC0010001, INC0010002, INC0010004) Why: not recorded.
- [request-specialist-on-call] (incidents: INC0010001, INC0010004) Why: not recorded.
- [post-status-update] (incidents: INC0010001, INC0010002, INC0010004) Why: not recorded.
- [determine-cause] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: no stated condition separates the paths.
- [do-not-restart-payments-api-pods-or-pool] (incidents: INC0010001, INC0010004) Why: they would reconnect into the same full database or slow queries.
- [do-not-raise-the-pool] (incidents: INC0010001, INC0010004) Why: it tipped the database over last time; the database is the bottleneck.
- [do-not-fail-over-the-database-without-approval] (incidents: INC0010002, INC0010004) Why: failover would drop in-flight writes; treasury-ops had not approved.
- [do-not-kill-long-queries] (incidents: INC0010004) Why: they would retry straight back in. Declined in only 1 incident.
- [Scheduled recon-batch load] (incidents: INC0010003) Why: leave it unless still firing after 20 minutes.
- [Idle sessions left by reporting-job] (incidents: INC0010001) Why: idle sessions from reporting-job.
- [payments-api connection leak] (incidents: INC0010002) Why: connections grew linearly with many idle 30+ min; the app side was blamed.
- [Degraded storage on the payments-db primary] (incidents: INC0010004) Why: storage latency degradation on the primary.

## Appendix B. Written procedures referred to
- [determine-cause] A responder said the runbook gives the options of raising max_connections or failing over the database, and neither felt good at 97%. The runbook is not named and the team did not follow it.
- No other written procedure was referred to.

## Appendix C. Open questions
On-call responders:
- [declare-severity] Why was SEV2 or SEV1 declared when it was, and what rule decided between them? Why was no incident declared in the monitor-only case?
- [determine-cause] What distinguishes the four causes beyond the signals listed? Why was a pool restart right in one incident and declined in two?
- [request-specialist-on-call] How were other responders asked to join where no page is recorded?
- Which tools or dashboards were used for the deploy, load, latency and session checks, for ending sessions, for the pool restart and for failover?
- [Idle sessions left by reporting-job] How were sessions ended?

A specialist team:
- What happened last time the pool was raised? Why did reporting-job leave idle sessions? Why did storage latency degrade?

The owner of the service or the business:
- [do-not-fail-over-the-database-without-approval] Who at treasury-ops approves, and why did approval take so long?
- Why was an IC named in only one incident, and who is a responder with authority to direct monitor-only?
- Why was the close code "No resolution provided" used? Recipients of updates are not recorded.

Conflicting accounts: error rate 6.4% in monitoring vs 8% in chat and ticket (one incident); the critical threshold fired on was 95%, not 90% as the episode description says.
No "(assumed)" roles are used.

## Appendix D. Coverage and gaps
- Detection: shown. The ITSI KPI event, the ticket, PagerDuty and the channel are created automatically.
- Triage: shown partly. The checks are recorded, but the tools used mostly are not.
- Mitigation: shown partly. Each cause had a different action; the commands are not recorded.
- Verification: shown partly. The signals are recorded; thresholds are recorded in one incident only.
- Communication: shown partly. Severity and updates are recorded; recipients and rules are not.
- Follow-up: shown partly. A reporting-owner follow-up, a storage provider ticket and problem records are recorded; the rest are not.
Needed but not given: the rule for setting severity, the rule for choosing among the causes, the commands and consoles, and the IC rule.