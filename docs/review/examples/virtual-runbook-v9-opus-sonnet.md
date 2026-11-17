## When it applies
An ITSI KPI threshold event on the payments stack opens an episode via aggregation policy "payments-api service health". The Splunk Add-on for ServiceNow creates a ServiceNow ticket, which triggers PagerDuty on payments-sre, and a Slack channel is created.
Early signs to check: db_connections_pct on payments-db or ledger-db-2 crossing its threshold, pool_in_use_pct on payments-api, the pool-monitor alert, error_rate_pct, and payments-db storage_latency_ms.

## Roles
- **payments-sre primary on-call:** paged first by PagerDuty. Acknowledges, runs the checks and requests other on-calls.
- **database engineering on-call:** requested through PagerDuty to read the session list on payments-db (1 of 4).
- **dba on-call:** requested through PagerDuty (1 of 4).
- **Incident commander:** taken by a responder in one incident (1 of 4).
- **treasury-ops:** approves failover inside the settlement window (1 of 4).
- Other responders joined the channel. Their roles are not recorded.

## Severity and communication
- Every ticket is created at priority 3 - Moderate (P3).
- After the first checks, the payments-sre primary on-call raised severity on the ticket and in PagerDuty:
  - to SEV2 and priority 2 - High (2 of 4);
  - to SEV1 and priority 1 - Critical (1 of 4).
- The reason for the level is not recorded.
- In one incident a responder directed monitor only. Severity stayed at 3 - Moderate / P3 and no incident was declared.
- After declaring, the payments-sre primary on-call or the incident commander posted two updates by ticket comment and PagerDuty, one during the work and one around resolution.
- Recipients are not recorded, and no customer-facing communication is recorded.

## Before you start
- PagerDuty, the Slack channel and the ServiceNow ticket.
- ITSI KPIs: db_connections_pct, pool_in_use_pct, error_rate_pct and storage_latency_ms.
- pool-monitor.
- The deploy log.
- The session list on payments-db.
- treasury-ops approval for a failover.
- Commands or consoles for ending sessions, restarting the pool and failing over: not recorded.

## Procedure
No incident followed this order in full.

1. [acknowledge-page] The payments-sre primary on-call acknowledges the PagerDuty page. (4 of 4)
   How: PagerDuty
2. [check-recent-deploys] A responder checks for recent payments-api deploys. (4 of 4)
   How: the deploy log
   Expect: no recent payments-api deploy, which rules a deploy out.
3. [check-connection-shape] A responder checks whether db_connections_pct climbed gradually or jumped. (3 of 4)
   How: not recorded
   Expect: a gradual climb or a sharp jump, which narrows the cause at [determine-cause].
   Varied: one incident checked whether the connection open rate was flat instead.
4. [check-error-rate] A responder checks error_rate_pct and request volume. (3 of 4)
   How: ITSI error_rate_pct
5. [check-traffic-load] A responder checks whether traffic or request rate is flat. (2 of 4)
   How: not recorded
   Expect: flat traffic, which rules out load.
6. [check-storage-latency] A responder checks payments-db storage latency. (3 of 4)
   How: ITSI storage_latency_ms
   Expect: latency normal; if it rose before connections did, note it for [determine-cause].
   Varied: one incident also checked replication.
7. [check-fraud-scoring] A responder checks fraud-scoring volume and connections. (4 of 4)
   How: not recorded
   Expect: normal volume and flat connections, which rule fraud-scoring out.
8. [check-reporting-job] A responder checks whether reporting-job is running or idle and when its last run finished. (3 of 4)
   How: not recorded
9. [check-recon-batch] A responder checks whether recon-batch is running. (4 of 4)
   How: not recorded
   Expect: recon-batch runs at 02:00. Outside that time it is ruled out; a connection jump at its start points to it.
10. [request-database-on-call] The payments-sre primary on-call requests the database engineering on-call or dba on-call. (2 of 4)
    How: PagerDuty
11. [read-session-list] A responder reads the sessions open on the database, looking for idle sessions and their owner. (2 of 4)
    How: the session list on payments-db; not recorded for the other incident
    Expect: whether many sessions are idle and which client holds them.
12. [do-not-restart-payments-api-pool] Do not restart the payments-api pods or connection pool. (declined in 2 of 4)
    Why: they'd just reconnect into the same full db
    Why: they'd reconnect into the same slow queries
    Varied: one incident restarted the payments-api pool on a responder's guidance; see precedent 'payments-api connection leak'.
13. [do-not-raise-pool-size] Do not raise the payments-api pool size. (declined in 2 of 4)
    Why: last time that tipped the database over
    Why: it wouldn't help; the db is the bottleneck, not the pool
14. [determine-cause] A responder determines what is holding the database connections.
    The records don't establish how to choose. What responders saw:
    - flat traffic, normal storage, idle reporting-job sessions in the session list → precedent 'Idle sessions from reporting-job'
    - gradual linear climb, many long-idle connections, app side suspected → precedent 'payments-api connection leak'
    - sharp jump at the recon-batch start → precedent 'Scheduled recon-batch load'
    - storage latency rose before connections, flat open rate → precedent 'Degraded payments-db primary'
15. [record-cause] A responder records the cause in the ServiceNow ticket. (4 of 4)
    How: ServiceNow ticket work note
16. [monitor-recovery] A responder watches the signals recover before resolving. (4 of 4)
    How: ITSI KPIs and pool-monitor
    Expect: db_connections_pct and pool_in_use_pct fall back below their thresholds, the pool-monitor alert clears, and error_rate_pct falls.
    Varied: one incident watched until stable for 15 minutes; another resolved once error rate was under 0.5%.

## Precedents
### Idle sessions from reporting-job (1 of 4)
What responders saw: traffic flat; disk latency and replication fine; recon-batch outside its schedule; the session list on payments-db showed idle sessions held by reporting-job.
Diverged at: [determine-cause]
What was done: the database engineering on-call read the session list and identified idle reporting-job sessions. A responder ended those sessions.
Not done, and why:
- payments-api pod restart: they'd just reconnect into the same full db.
- Raising the pool: last time that tipped the database over.
Outcome: connections, pool and error rate recovered. Responders watched until stable for 15 minutes, then resolved with close code "Workaround provided" and linked a problem record. Follow-up with the reporting owners is open.

### payments-api connection leak (1 of 4)
What responders saw: on ledger-db-2, connections climbed for a while rather than spiking. Request rate was flat, fraud-scoring and reporting-job were ruled out, open connections grew linearly with many idle 30+ minutes, and a responder judged it the app side.
Diverged at: [determine-cause]
What was done: a responder advised bouncing the payments-api pool, not ledger-db-2, and the payments-api pool was restarted.
Not done, and why:
- Raising max_connections: no reason recorded beyond a responder's view that neither option felt right at that connection level.
- Failover: it would drop in-flight writes too.
- Restarting ledger-db-2: a responder advised bouncing the payments-api pool instead.
Outcome: connections and error rate returned to normal. A responder watched for a while, then resolved with close code "Workaround provided" and linked a problem record. The leak itself is left open.

### Scheduled recon-batch load (1 of 4)
What responders saw: connections jumped sharply from normal at the recon-batch start at 02:00. Error rate was low with tiny volume; there were no recent deploys; storage latency, fraud-scoring and reporting-job were quiet.
Diverged at: [determine-cause]
What was done: a responder directed monitor only, with no incident declared, and the cause was recorded as batch job load.
Gate: revisit if still firing after 20 minutes.
Outcome: connections and pool dropped as recon-batch finished, and the alert cleared without action. Resolved with close code "No resolution provided".

### Degraded payments-db primary (1 of 4)
What responders saw: payments-db storage_latency_ms rose from a low baseline before connections crossed. The connection open rate was flat, there were no recent deploys, and reporting-job and fraud-scoring were ruled out. Error rate was high, and it was inside the settlement window.
Diverged at: [determine-cause]
What was done:
- A responder took incident commander.
- The payments-sre primary on-call opened a storage provider ticket and added the dba on-call.
- After treasury-ops approval, payments-db was failed over to the standby.
Gate: inside the settlement window, no failover until treasury-ops approves.
Not done, and why:
- Pool restart: they'd reconnect into the same slow queries.
- Pool bump: it wouldn't help; the db is the bottleneck, not the pool.
- Killing long queries: they'd retry straight back in.
Outcome: error rate fell under 0.5% and the incident was resolved with close code "Workaround provided". A problem record was linked; the storage provider ticket is open.

## Closing
- Confirm db_connections_pct and pool_in_use_pct are back below their thresholds, the pool-monitor alert has cleared, and error_rate_pct has recovered. Under 0.5% was used as the recovered mark in one incident.
- Resolve the ServiceNow ticket and the PagerDuty incident. The system closes the ticket later.
- Close code: "Workaround provided" (3 of 4); "No resolution provided" where no action was taken (1 of 4).
- Link a problem record (3 of 4).
- Follow-ups recorded:
  - follow up with reporting owners (1 of 4);
  - the storage provider ticket stays open (1 of 4).

## Gates and things not to do
- Only if: fail over payments-db to the standby — inside the settlement window, and no failover until treasury-ops approves; the wait ran from the request until the approval, and failover started only after the approval — treasury-ops (approver as recorded; the individual's role is not stated) — [Degraded payments-db primary]
- Only if: leave the alert unactioned (monitor only, no incident declared) — revisit if still firing after 20 minutes; the 20-minute condition was not reached — direction given by Lena, whose role is not stated — [Scheduled recon-batch load]
- Never, stated as a rule: raise the payments-api pool — the reason given was that last time that tipped the database over; the lesson recorded was "Don't raise the pool" — [do-not-raise-pool-size]
- Declined, not a rule: restart the payments-api pods or pool — the reason given was that they would just reconnect into the same full db (INC0010001) and into the same slow queries (INC0010004); it was restarted in INC0010002 on a responder's guidance — [do-not-restart-payments-api-pool]
- Declined, not a rule: raise the pool or bump it — the reason given in INC0010004 was that it wouldn't help because the db is the bottleneck, not the pool — [do-not-raise-pool-size]
- Declined, not a rule: raise max_connections — no reason recorded beyond a responder's view that neither option felt good at 97% — [payments-api connection leak]
- Declined, not a rule: fail over in INC0010002 — the reason given was that failover would drop in-flight writes too — [payments-api connection leak]
- Declined, not a rule: restart ledger-db-2 — the reason given was that a responder (Dana, a dba per the brief's INC0010004 listing; role not stated for INC0010002) advised bouncing the payments-api pool instead — [payments-api connection leak]
- Declined, not a rule: kill long queries — the reason given was that they would retry straight back in — [Degraded payments-db primary]

## Appendix A. Why
- [acknowledge-page] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: not recorded.
- [check-recent-deploys] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: to rule a deploy out as the cause; no deploy was found in any of them.
- [check-connection-shape] (incidents: INC0010002, INC0010003, INC0010004) Why: not recorded as a stated reason; the runbook's narrowing of the cause is its own wording.
- [check-error-rate] (incidents: INC0010001, INC0010002, INC0010003) Why: not recorded.
- [check-traffic-load] (incidents: INC0010001, INC0010002) Why: to rule out load; traffic and request rate were flat.
- [check-storage-latency] (incidents: INC0010001, INC0010003, INC0010004) Why: not recorded as a stated reason.
- [check-fraud-scoring] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: to rule it out; reasons given were normal volume, that it does not talk to ledger-db-2, and flat connections.
- [check-reporting-job] (incidents: INC0010002, INC0010003, INC0010004) Why: to rule it out; last run finished or quiet. Its check in INC0010001 is not recorded in the brief's sequence.
- [check-recon-batch] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: ruled out because it runs only at 02:00; in INC0010003 the jump matched its start.
- [request-database-on-call] (incidents: INC0010001, INC0010004) Why: not recorded.
- [read-session-list] (incidents: INC0010001) Why: not recorded.
- [do-not-restart-payments-api-pool] (incidents: INC0010001, INC0010004) Why: on the step.
- [do-not-raise-pool-size] (incidents: INC0010001, INC0010004) Why: on the step.
- [determine-cause] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: not recorded.
- [record-cause] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: not recorded.
- [monitor-recovery] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: not recorded; a responder said they would watch it for a while.
- [Idle sessions from reporting-job] (incidents: INC0010001) Why: the cause recorded was idle sessions from reporting-job; Marco's reasons for not raising the pool are on the precedent.
- [payments-api connection leak] (incidents: INC0010002) Why: the cause stated was a payments-api connection leak, with connections growing linearly and many idle 30+ minutes; the reasons for what was not done are on the precedent.
- [Scheduled recon-batch load] (incidents: INC0010003) Why: the reason given was that it was the 2am recon batch; the close code reason is not recorded.
- [Degraded payments-db primary] (incidents: INC0010004) Why: the cause was stated as a degraded payments-db primary with storage latency degradation; the underlying cause is not recorded. Reasons for IC, the storage provider ticket and the dba request are not recorded.
- Gate, failover inside the settlement window (incidents: INC0010004) Why: the reason for the approval requirement is not recorded beyond the settlement window being named by a responder.
- Gate, 20-minute revisit (incidents: INC0010003) Why: not recorded.
- Severity declarations (incidents: INC0010001, INC0010002, INC0010004) Why: not recorded.

## Appendix B. Written procedures referred to
- [determine-cause] / [payments-api connection leak]: Mei said the runbook says raise max_connections or fail over the db, and that neither felt good at 97%; the runbook was not named and the team did not follow it.
- No written procedure was referred to in INC0010001, INC0010003 or INC0010004.

## Appendix C. Open questions
### The on-call responders
- Which tools or dashboards were used for the load, connection-shape, fraud-scoring, reporting-job and recon-batch checks (steps 3, 5, 7, 8, 9).
- How sessions were ended in INC0010001 and how the pool was restarted in INC0010002 (step 11, [do-not-restart-payments-api-pool]).
- What commands were used for the failover in INC0010004.
- How others were requested to join in INC0010002 and INC0010003.
- Roles of Priya, Dana (in INC0010001–3), Tomas, Mei, Lena and Tom are not stated; no roles are marked (assumed) in the runbook.
- Why a pool restart was acceptable in INC0010002 but declined in INC0010001 and INC0010004, beyond the circumstances noted ([do-not-restart-payments-api-pool]).
- Distinguishing signs between precedents are only partly recorded ([determine-cause]).
### A specialist team
- Database engineering: what happened last time the pool was raised ([do-not-raise-pool-size]); why reporting-job leaves idle sessions ([Idle sessions from reporting-job]).
- Storage: why latency degraded ([Degraded payments-db primary]).
- Which runbook Mei cited ([payments-api connection leak]).
### The owner of the service or the business
- Why SEV2 or SEV1 was declared at those moments and what rule decided between them.
- Why no incident was declared in INC0010003, what authority Lena had, and why the close code was "No resolution provided" ([Scheduled recon-batch load]).
- Who at treasury-ops approved, why approval took until it came, and why Jun became IC ([Degraded payments-db primary]).
- Conflicting accounts: INC0010004 error rate 6.4% in monitoring versus 8% in chat and ticket; INC0010001 pool-monitor 94% versus KPI 96%; INC0010002 episode says above 90% but 95% fired; ticket times versus chat times in INC0010001 and INC0010004.
### The runbook against the brief
- [Roles] and the Before-you-start list: the "session list on payments-db" is stated as a need for INC0010001 only; written as a general requirement.
- [Roles]: the database engineering on-call and dba on-call are "requested through PagerDuty"; the brief shows a request via paging for database engineering in INC0010001 and a "dba on-call added" request in INC0010004 without stating the channel for dba.
- [Severity]: "After declaring, the payments-sre primary on-call or the incident commander posted two updates ... by ticket comment and PagerDuty": in INC0010001 and INC0010002 updates were by Ravi and in INC0010004 by Jun; the ticket-and-paging channel is recorded, but INC0010002's first update is paging only and the second a ticket comment.
- [check-connection-shape] (3 of 4): INC0010002 (climbing), INC0010003 (jump) and INC0010004 (open rate flat) are shown; INC0010004 checked the open rate, not db_connections_pct, so the count of 3 is supported only if that variant is counted, as the runbook does.
- [check-error-rate] (3 of 4): the brief shows error rate checked in INC0010003 and mentioned in INC0010001 and INC0010002 by monitoring, not by a responder check; the count rests on the writer's counting.
- [check-storage-latency] (3 of 4): INC0010001 (disk latency), INC0010003 and INC0010004 are shown; supported.
- [check-reporting-job] (3 of 4): INC0010002, INC0010003, INC0010004 shown; INC0010001's check is not in its sequence; supported.
- [determine-cause] and [Idle sessions from reporting-job]: the precedent's "traffic flat" for INC0010001 is from chat; supported.
- [Degraded payments-db primary]: the gate "inside the settlement window, no failover until treasury-ops approves" omits that the brief records the approval wait as running from the request until approval; the waiting is not part of the gate.
- [Scheduled recon-batch load]: the gate omits that Lena gave the monitor-only direction and that no stakeholder updates were made.
- [do-not-raise-pool-size] (declined in 2 of 4): the runbook merges raising the pool and bumping the pool; the brief records both wordings. INC0010002's max_connections decision is held separately, so the count is supported.
- [Closing]: "Link a problem record (3 of 4)" is supported (INC0010001, INC0010002, INC0010004).
- [monitor-recovery]: "stable for 15 minutes" and "under 0.5%" are each single incidents, written as variants, not shared practice.
- [Procedure] step 10 and [Roles]: the runbook merges the database engineering on-call and dba on-call into one step with "or"; the brief shows two separate requests in two incidents.
- [check-recon-batch]: "runs at 02:00" is recorded by responders; supported.

## Appendix D. Coverage and gaps
- Detection: shown. All four started with an ITSI KPI threshold event, with ticket, PagerDuty and a Slack channel created automatically.
- Triage: shown. Deploy checked in all four; other jobs ruled out; severity declared in three incidents.
- Mitigation: shown, differing by incident (ended sessions, pool restart, no action, failover).
- Verification: shown partly. Signals were watched and recovery called; the recovered mark was stated in only two incidents.
- Communication: shown partly. Updates were posted in INC0010001, INC0010002 and INC0010004, with recipients not stated; no customer-facing communication recorded; none in INC0010003.
- Follow-up: shown partly. A follow-up with the reporting owners and the storage provider ticket are open; none are recorded for INC0010002 or INC0010003.
- What this runbook needed that the brief did not give: the commands or consoles for ending sessions, restarting the pool and failing over; the reason for each severity level; the signs that choose between the precedents; the roles of most responders; the recipients of updates; what the approval at treasury-ops involved.
