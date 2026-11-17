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
- Only if: fail over payments-db to the standby — inside the settlement window, treasury-ops approval is needed first; the wait ran from the request until the approval, and failover started only after the approval — treasury-ops — [Degraded payments-db primary]
- Only if: revisit the monitor-only decision on the recon-batch connection jump — the alert is still firing after 20 minutes; in INC0010003 the condition was not reached because the alert cleared — direction given by a responder (role not stated) — [Scheduled recon-batch load]
- Declined, not a rule: restart the payments-api pods or connection pool — the reasons given were that they would just reconnect into the same full db (INC0010001) and that they would reconnect into the same slow queries (INC0010004) — [do-not-restart-payments-api-pool]
- Declined, not a rule: raise or bump the payments-api pool size — the reasons given were that last time that tipped the database over (INC0010001) and that it would not help because the db is the bottleneck, not the pool (INC0010004) — [do-not-raise-pool-size]
- Declined, not a rule: restart ledger-db-2 — the instruction given was to bounce the payments-api pool, not ledger-db-2 — [payments-api connection leak]
- Declined, not a rule: fail over ledger-db-2 — the reason given was that failover would drop in-flight writes too — [payments-api connection leak]
- Declined, not a rule: raise max_connections — no reason recorded beyond a responder's view that neither option felt right at 97% — [payments-api connection leak]
- Declined, not a rule: kill long queries — the reason given was that they would retry straight back in — [Degraded payments-db primary]

## Appendix A. Why
- [acknowledge-page] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: not recorded.
- [check-recent-deploys] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: on the step (a deploy is ruled out as the cause).
- [check-connection-shape] (incidents: INC0010002, INC0010003, INC0010004) Why: not recorded.
- [check-error-rate] (incidents: INC0010001, INC0010002, INC0010003) Why: not recorded.
- [check-traffic-load] (incidents: INC0010001, INC0010002) Why: on the step (flat traffic rules out load).
- [check-storage-latency] (incidents: INC0010001, INC0010003, INC0010004) Why: not recorded.
- [check-fraud-scoring] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: on the step (normal volume or flat connections, or no link to the database, rules it out).
- [check-reporting-job] (incidents: INC0010001, INC0010002, INC0010004; INC0010003 also noted it quiet) Why: not recorded.
- [check-recon-batch] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: on the step.
- [request-database-on-call] (incidents: INC0010001, INC0010004) Why: not recorded.
- [read-session-list] (incidents: INC0010001) Why: not recorded beyond the step's expectation.
- [do-not-restart-payments-api-pool] (incidents: INC0010001, INC0010004; restarted in INC0010002) Why: on the step.
- [do-not-raise-pool-size] (incidents: INC0010001, INC0010004; INC0010002 not performed) Why: on the step.
- [determine-cause] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: the records do not establish how the choice was made.
- [record-cause] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: not recorded.
- [monitor-recovery] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: not recorded.
- [Idle sessions from reporting-job] (incidents: INC0010001) Why: on the precedent (the cause was idle sessions from reporting-job); why the job left idle sessions is not recorded. Follow-up with reporting owners: reason not recorded.
- [payments-api connection leak] (incidents: INC0010002) Why: on the precedent; the leak was judged to be app side.
- [Scheduled recon-batch load] (incidents: INC0010003) Why: on the precedent (a responder said it was the 2am recon batch). Close code "No resolution provided": not recorded.
- [Degraded payments-db primary] (incidents: INC0010004) Why: on the precedent. Taking incident commander, opening the storage provider ticket and adding the dba on-call: not recorded.
- Gate, treasury-ops approval before failover (incidents: INC0010004) Why: not recorded beyond the settlement window; the gate is on the precedent.
- Gate, 20-minute revisit (incidents: INC0010003) Why: not recorded.
- Severity raised to SEV2 or SEV1 (incidents: INC0010001, INC0010002, INC0010004) Why: not recorded.

## Appendix B. Written procedures referred to
- [do-not-raise-pool-size] / [payments-api connection leak]: in INC0010002 a responder said the runbook says raise max_connections or fail over the db, and that neither felt right at 97%. The runbook was not named and the team did not follow it.
- INC0010001, INC0010003, INC0010004: no written procedure referred to.

## Appendix C. Open questions
### The on-call responders
- [Severity and communication] INC0010001, INC0010002, INC0010004: why were SEV2 or SEV1 declared at those moments, and what decided between them? Ask Ravi.
- INC0010003: why was no incident declared when a PagerDuty incident and channel existed? Why was the close code "No resolution provided"? Ask Ravi and Lena. Who is Lena and what authority did Lena have to direct monitor only?
- INC0010002: what exactly was done to restart the pool, and what is the runbook Mei cited? How were Mei, Tomas, Dana and Priya requested to join? Ask Ravi and Mei.
- INC0010001: how were the sessions ended (Tomas)? How were Priya, Dana and Tomas roles and requests handled?
- INC0010004: who at treasury-ops approved, and why did the approval take until it came? Why was Jun made IC? What commands were used for the failover? Ask Ravi, Jun and Mei.
- [check-connection-shape], [check-traffic-load], [check-fraud-scoring], [check-reporting-job], [check-recon-batch]: how each check was done is not recorded.
- Roles to confirm: Priya, Dana (INC0010001, INC0010002; Dana is recorded as dba in INC0010004), Tomas, Mei, Tom, Lena. Roles are not stated in the brief; none were assumed.
- Why was a pool restart right in INC0010002 but declined in INC0010001 and INC0010004, beyond the circumstances noted? [do-not-restart-payments-api-pool]
- INC0010002: why was "opened this channel" said when the integration created it?
### A specialist team
- Database engineering (Marco): what happened last time the pool was raised, and why does reporting-job leave idle sessions? [do-not-raise-pool-size], [Idle sessions from reporting-job]
- Storage provider or dba (Dana): why did payments-db latency degrade? [Degraded payments-db primary]
- treasury-ops: what are the terms of the settlement window and of the approval? [Degraded payments-db primary]
### The owner of the service or the business
- Reporting owners: the follow-up for INC0010001 and its owner.
- Owner of ledger-db-2 and payments-api: the leak left open in INC0010002.
- Whether a 20-minute revisit is a rule for recon-batch. [Scheduled recon-batch load]
### The runbook against the brief
- [Roles]: "requested through PagerDuty" for database engineering on-call and dba on-call: the brief records Marco accepting a page and "dba on-call added" in paging, so this is supported; the "(1 of 4)" for each counts matches the brief.
- [Severity and communication]: the runbook says the payments-sre primary on-call raised severity, supported by the brief (Ravi, INC0010001, INC0010002, INC0010004). The role of Ravi as primary on-call is stated. In INC0010004 the first update was by Jun; the runbook allows for this.
- [Severity and communication]: "two updates ... one during the work and one around resolution" is stated as shared practice, but INC0010003 had none and it is not a count the runbook gives; it is written for the incidents that declared.
- [check-connection-shape]: the count 3 of 4 is not shown by the brief; INC0010002 and INC0010003 are supported, and INC0010004 checked the open rate, which the runbook lists as varied; INC0010001 has no such check. The count of 3 may be reached only by including the varied one.
- [check-error-rate]: the brief shows error rate checked in INC0010003 (02:04:25) and noted in the others by monitoring; whether INC0010004 checked it as an action is not shown. Count 3 of 4 not clearly supported.
- [check-traffic-load]: 2 of 4 supported (INC0010001, INC0010002).
- [check-storage-latency]: 3 of 4: INC0010001 (disk latency, 10:52:40), INC0010003 (02:06:05), INC0010004 (first signal); supported.
- [check-reporting-job]: 3 of 4 supported (INC0010002, INC0010003, INC0010004), but INC0010001's recon-batch ruling counts for step 9; reporting-job in INC0010001 was the cause, not ruled out.
- [check-recon-batch]: 4 of 4: INC0010001, INC0010002, INC0010004 ruled it out and INC0010003 matched it; supported.
- [request-database-on-call]: the step merges database engineering on-call and dba on-call, which were two separate requests in two incidents.
- [read-session-list]: "not recorded for the other incident" is in the runbook though 2 of 4 is given; only INC0010001 read a session list. INC0010002 observed open connections, with no tool tied. Count 2 of 4 is not supported as written.
- [do-not-restart-payments-api-pool]: the count of 2 declined is supported. The Varied line is supported.
- [record-cause]: 4 of 4 with How "ServiceNow ticket work note": INC0010001 used a work note; INC0010002 used the ticket and paging; INC0010003 used the ticket and chat; INC0010004 had no explicit root cause (the ticket says "due to a degraded payments-db primary"). Count not clearly supported and the How is single-incident evidence.
- [monitor-recovery]: 4 of 4 is supported only loosely; INC0010002 and INC0010003 show recovery watched, and INC0010004 shows recovery; "stable for 15 minutes" is from INC0010001 only, flagged as varied.
- [Scheduled recon-batch load] Gate: "revisit if still firing after 20 minutes" is a direction from one responder in one incident, with a gate line missing the recorded condition that the revisit time was not reached.
- [Degraded payments-db primary] Gate: the brief records the wait from request to approval; the runbook gate omits the wait and records no approver beyond treasury-ops.
- [Before you start]: lists the deploy log and session list, which are from single incidents; commands unnamed.
- [Closing]: "Link a problem record (3 of 4)" matches INC0010001, INC0010002, INC0010004; supported. "Resolve the PagerDuty incident" is shown only for Lena in INC0010003.
- [Roles]: "Incident commander: taken by a responder in one incident" is supported.
- [Idle sessions from reporting-job]: "A responder ended those sessions" is Tomas; the brief shows the decision by Marco and no approval or wait.
- [Degraded payments-db primary]: "Error rate was high" is supported; the brief gives 6.4% in monitoring against 8% in chat and ticket.

## Appendix D. Coverage and gaps
- Detection: shown. ITSI KPI threshold events, the aggregation policy, the ticket, PagerDuty and the channel in all four.
- Triage: shown. Deploys, fraud-scoring, reporting-job, recon-batch, load, latency checked; how each was checked is largely not recorded.
- Mitigation: shown partly. Sessions ended, pool restarted, no action, and failover were done; the commands or consoles are not recorded.
- Verification: shown partly. Recovery watched in all four; the criteria differ (stable for 15 minutes in one, error rate under 0.5% in another).
- Communication: shown partly. Updates in three incidents; recipients not stated; no customer-facing communication recorded; none in INC0010003.
- Follow-up: shown partly. Problem records linked in three; follow-up with reporting owners and the storage provider ticket open; none recorded for INC0010002 and INC0010003.
- What this runbook needed that the brief did not give: the rule choosing the severity; how the cause was chosen among the four; the commands or consoles for ending sessions, restarting the pool and failing over; the approver at treasury-ops; the name of the runbook cited in INC0010002; what happened the last time the pool was raised; the cause of the storage latency; the reason for the close code "No resolution provided".
