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
- Only if: fail payments-db over to the standby — inside the settlement window, with the wait running from the request until the approval; failover was held until the approval and started only after it — treasury-ops — [Degraded payments-db primary]
- Only if: act further on a connection jump matched to recon-batch (revisit) — still firing after 20 minutes; the condition was not reached because the alert cleared — direction given by a responder whose role the brief does not state — [Scheduled recon-batch load]
- Never, stated as a rule: raise the payments-api pool size — the reason given was that last time it tipped the database over (INC0010001; in INC0010004 a responder declined a pool bump with the reason that it would not help because the db is the bottleneck, not the pool) — [do-not-raise-pool-size]
- Never, stated as a rule: restart ledger-db-2 — a responder gave the direction to bounce the payments-api pool instead; the reason given was that the problem looked like the app side — [payments-api connection leak]
- Declined, not a rule: restart the payments-api pods or pool — the reason given was that they would reconnect into the same full db (INC0010001) and into the same slow queries (INC0010004); the pool was restarted in INC0010002 on a responder's guidance — [do-not-restart-payments-api-pool]
- Declined, not a rule: failover of the database in INC0010002 — the reason given was that failover would drop in-flight writes too — [payments-api connection leak]
- Declined, not a rule: raise max_connections — no reason recorded beyond a responder's view that neither option felt right at 97% — [payments-api connection leak]
- Declined, not a rule: kill long-running queries — the reason given was that they would retry straight back in — [Degraded payments-db primary]

## Appendix A. Why
- [acknowledge-page] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: not recorded.
- [check-recent-deploys] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: the reason given was to rule a deploy out (last deploy days ago, so not that).
- [check-connection-shape] (incidents: INC0010002, INC0010003, INC0010004) Why: not recorded.
- [check-error-rate] (incidents: INC0010002, INC0010003, INC0010004) Why: not recorded.
- [check-traffic-load] (incidents: INC0010001, INC0010002) Why: not recorded beyond flat traffic being noted.
- [check-storage-latency] (incidents: INC0010001, INC0010003, INC0010004) Why: not recorded.
- [check-fraud-scoring] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: the reason given was to rule fraud-scoring out.
- [check-reporting-job] (incidents: INC0010002, INC0010003, INC0010004) Why: the reason given was to rule reporting-job out.
- [check-recon-batch] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: the reason given was to rule recon-batch out; in INC0010003 it was accepted as the cause.
- [request-database-on-call] (incidents: INC0010001, INC0010004) Why: not recorded.
- [read-session-list] (incidents: INC0010001) Why: not recorded.
- [do-not-restart-payments-api-pool] (incidents: INC0010001, INC0010004; INC0010002 did the opposite) Why: on the step.
- [do-not-raise-pool-size] (incidents: INC0010001, INC0010004) Why: on the step.
- [determine-cause] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: not recorded; the records do not establish how to choose.
- [record-cause] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: not recorded.
- [monitor-recovery] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: not recorded; in INC0010001 and INC0010002 the stated intent was to watch before closing.
- Gate, failover inside the settlement window (incidents: INC0010004) Why: not recorded beyond the instruction that there be no failover until treasury-ops says so.
- Gate, revisit after 20 minutes (incidents: INC0010003) Why: not recorded.
- Never, ledger-db-2 restart (incidents: INC0010002) Why: the problem looked like the app side.
- [Idle sessions from reporting-job] (incidents: INC0010001) Why: not recorded for ending the sessions; the follow-up with reporting owners has no reason recorded.
- [payments-api connection leak] (incidents: INC0010002) Why: the pool restart followed a leak judged to be app side; no reason for the watch period is recorded.
- [Scheduled recon-batch load] (incidents: INC0010003) Why: the cause was matched to the recon-batch start; the reason for the close code No resolution provided is not recorded.
- [Degraded payments-db primary] (incidents: INC0010004) Why: not recorded for the storage provider ticket, adding the dba on-call, or the incident commander taking charge.

## Appendix B. Written procedures referred to
- [payments-api connection leak] and [determine-cause]: in INC0010002 a responder said the runbook says to raise max_connections or fail over the db, and that neither felt right at 97%; the runbook was not named and the team did not follow it.
- INC0010001: no written procedure referred to. INC0010003 and INC0010004: no procedure referred to.

## Appendix C. Open questions
### The on-call responders
- [Severity and communication] INC0010001, INC0010002, INC0010004: why did Ravi raise SEV2 or SEV1 at those points, and what decided between them?
- INC0010003, [Scheduled recon-batch load]: who is Lena and what authority did she have to direct monitor only? Why was no incident declared while a PagerDuty incident and channel existed? Why was the close code No resolution provided?
- [Scheduled recon-batch load]: what was meant by still firing after 20 minutes, and who would have acted?
- [read-session-list], INC0010001: how did Tomas end the sessions, with what command or console?
- [payments-api connection leak]: how was the pool restarted and with what tool? How were open connections observed? How did Mei, Tomas, Dana and Priya come to join when no page is recorded? Why was the channel said to be opened by Ravi when the integration created it?
- [Degraded payments-db primary]: which commands or consoles were used for the checks and the failover? Why was Jun made incident commander?
- Which tools or dashboards were used for the connection shape, traffic, fraud-scoring, reporting-job and recon-batch checks (steps 3, 5, 7, 8, 9)?
- Roles to confirm: Priya, Dana (INC0010001, INC0010002), Tomas, Mei, Tom, Lena. Dana is recorded as dba in INC0010004 only.
### A specialist team
- [Degraded payments-db primary]: why did payments-db storage latency rise, and what did the storage provider say? Dana's message to confirm storage latency came with no further analysis.
- [Idle sessions from reporting-job]: what happened last time when the pool was raised, as Marco said? Why does reporting-job leave idle sessions?
- [payments-api connection leak]: why was restarting the pool acceptable here but declined in INC0010001 and INC0010004, beyond the circumstances noted?
### The owner of the service or the business
- [Degraded payments-db primary]: who at treasury-ops approved, and why did the approval take from the request until it was given? Does the settlement window have a defined start and end?
- [Idle sessions from reporting-job]: who are the reporting owners and what is the follow-up?
- [payments-api connection leak]: is the leak still open? The brief only infers it from the close code and problem record PRB0040002.
### Accounts that conflict
- INC0010001: ticket first event vs episode first event; pool-monitor 94% vs KPI 96%; the work note puts the session ending at a time the chat does not show.
- INC0010002: close notes say recovery later than the connection and error-rate recovery; the episode says above 90% but the threshold fired at 95%.
- INC0010003: ticket says the alert fired later than the KPI events; ticket priority Moderate vs monitoring severity high.
- INC0010004: error rate 6.4% in monitoring vs 8% in chat and ticket; reporting-job vs reporting_job; ticket and chat differ on the failover start.
### The runbook against the brief
- [read-session-list] (2 of 4): only INC0010001 shows the session list being read; for INC0010002 the brief says only that open connections were observed growing, not tied to a tool. The count is not supported.
- [request-database-on-call]: merges requesting the database engineering on-call (INC0010001) and the dba on-call (INC0010004) into one action.
- [Degraded payments-db primary] gate and [Before you start] line on treasury-ops approval: both omit the wait the brief records from the request until the approval. The Before line also omits the settlement window.
- [payments-api connection leak] outcome: the leak is stated as left open; the brief gives this only as an inference.
- [payments-api connection leak]: the direction not to restart ledger-db-2 is written as a Not done item, not as a Do not step.
- [Scheduled recon-batch load] gate: the brief records no approver; the runbook does not say who directed the revisit.
- [do-not-raise-pool-size]: a stated lesson in INC0010001 and a view that it would not help in INC0010004 are merged into one Do not step.

## Appendix D. Coverage and gaps
- Detection: shown. ITSI, ServiceNow, PagerDuty and Slack created automatically in all four.
- Triage: shown. Checks for deploy, fraud-scoring, recon-batch and reporting-job in the incidents; no full sequence was shared.
- Mitigation: shown. Ending sessions, pool restart, monitor only and failover each in one incident; the tools or commands are not recorded.
- Verification: shown partly. Signals watched in all four; the recovered mark was stated only in INC0010001 and INC0010004.
- Communication: shown partly. Two updates each in INC0010001, INC0010002 and INC0010004; none in INC0010003; recipients not stated and no customer-facing communication recorded.
- Follow-up: shown partly. Reporting-owner follow-up and storage provider ticket open; none recorded for INC0010002 and INC0010003.
- Needed but not given: the rule for choosing a severity; the rule for choosing among the four causes; the commands for ending sessions, restarting the pool and failing over; the name of the runbook Mei cited; the roles of most responders; the defined settlement window; who approved at treasury-ops.
