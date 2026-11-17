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
- Only if: fail over payments-db to the standby — inside the settlement window; wait on approval ran from the request until the approval, and failover started only after the approval — treasury-ops — [Degraded payments-db primary]
- Only if: revisit monitor-only decision — if still firing after 20 minutes; the condition was not reached because the alert cleared — not an approval; direction came from a responder (role not stated) — [Scheduled recon-batch load]
- Never, stated as a rule: raise the payments-api pool size — the rule recorded was "Don't raise the pool"; the reason given was "last time that tipped the database over" — [do-not-raise-pool-size]
- Declined, not a rule: restart the payments-api pods or connection pool in INC0010001 — the reason given was that they would just reconnect into the same full db — [do-not-restart-payments-api-pool]
- Declined, not a rule: restart the payments-api pool in INC0010004 — the reason given was that they would reconnect into the same slow queries — [do-not-restart-payments-api-pool]
- Declined, not a rule: bump the pool in INC0010004 — the reason given was that it would not help, the db is the bottleneck, not the pool — [Degraded payments-db primary]
- Declined, not a rule: kill long queries in INC0010004 — the reason given was that they would retry straight back in — [Degraded payments-db primary]
- Declined, not a rule: raise max_connections in INC0010002 — no reason recorded beyond a responder's view that neither option felt right at 97% — [payments-api connection leak]
- Declined, not a rule: fail over in INC0010002 — the reason given was that failover would drop in-flight writes too — [payments-api connection leak]
- Declined, not a rule: restart ledger-db-2 in INC0010002 — the instruction was to bounce the payments-api pool, not ledger-db-2 — [payments-api connection leak]

## Appendix A. Why
- [acknowledge-page] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: not recorded.
- [check-recent-deploys] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: to rule a deploy out; last deploy was days ago or none in 12h.
- [check-connection-shape] (incidents: INC0010002, INC0010003, INC0010004) Why: not recorded.
- [check-error-rate] (incidents: INC0010001, INC0010002, INC0010003) Why: not recorded.
- [check-traffic-load] (incidents: INC0010001, INC0010002) Why: not recorded.
- [check-storage-latency] (incidents: INC0010001, INC0010003, INC0010004) Why: not recorded.
- [check-fraud-scoring] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: to rule fraud-scoring out.
- [check-reporting-job] (incidents: INC0010001, INC0010002, INC0010004; INC0010003 quiet) Why: to rule it out.
- [check-recon-batch] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: to rule it out or match it to the jump.
- [request-database-on-call] (incidents: INC0010001, INC0010004) Why: not recorded for INC0010004 or INC0010001 beyond reading the session list.
- [read-session-list] (incidents: INC0010001) Why: not recorded.
- [do-not-restart-payments-api-pool] (incidents: INC0010001, INC0010004; restarted in INC0010002) Why: on the step.
- [do-not-raise-pool-size] (incidents: INC0010001, INC0010004) Why: on the step.
- [determine-cause] (incidents: all four) Why: not recorded how to choose.
- [record-cause] (incidents: all four) Why: not recorded.
- [monitor-recovery] (incidents: all four) Why: not recorded.
- Gate: failover with treasury-ops approval (incidents: INC0010004) Why: on the precedent; no reason beyond the settlement window.
- Gate: monitor-only revisit after 20 minutes (incidents: INC0010003) Why: not recorded.
- [Idle sessions from reporting-job] (incidents: INC0010001) Why: on the precedent; cause was idle sessions from reporting-job.
- [payments-api connection leak] (incidents: INC0010002) Why: on the precedent.
- [Scheduled recon-batch load] (incidents: INC0010003) Why: on the precedent; a responder judged it the 2am recon batch.
- [Degraded payments-db primary] (incidents: INC0010004) Why: reasons for the storage provider ticket, dba request and IC are not recorded.

## Appendix B. Written procedures referred to
- INC0010002, concerning [do-not-restart-payments-api-pool] and the options considered: a responder said the runbook says raise max_connections or fail over the db, and that neither felt good at 97%; the runbook was not named and the team did not follow it.
- No procedure was referred to in INC0010001, INC0010003 or INC0010004.

## Appendix C. Open questions
### The on-call responders
- [determine-cause]: how did responders choose between causes? What are the signs distinguishing the four precedents beyond what was seen?
- Who is Lena (the person who directed monitor only), and what authority did she have? [Scheduled recon-batch load] (assumed role: none stated)
- Who at treasury-ops approved failover and why did the approval take until the wait ended? [Degraded payments-db primary]
- Why was Jun made incident commander? [Degraded payments-db primary]
- How did Tomas end the sessions, and what command or console was used? [read-session-list]
- What was done to restart the pool in INC0010002? [payments-api connection leak]
- How were others requested to join in INC0010002?
- How and with what tools were the checks in steps check-connection-shape, check-traffic-load, check-fraud-scoring, check-reporting-job and check-recon-batch done?
- Roles of Priya, Dana (in INC0010001 and INC0010002), Tomas, Mei, Tom are not stated; Dana is recorded as dba in INC0010004.
- Why was a pool restart right in INC0010002 but declined in INC0010001 and INC0010004?
- Why was Ravi's "opened this channel" said when the integration created it? [INC0010002]
### A specialist team
- What happened last time when Marco said raising the pool tipped the database over? [do-not-raise-pool-size]
- Why did latency degrade on payments-db? [Degraded payments-db primary]
- Why does reporting-job leave idle sessions? [Idle sessions from reporting-job]
### The owner of the service or the business
- Why was SEV2 or SEV1 declared when it was, and what rule decided? Reasons not recorded. [Severity and communication]
- Why was no incident declared in INC0010003, and why close code "No resolution provided"? [Scheduled recon-batch load]
- Who received the updates? Recipients not recorded.
- Conflicting accounts: INC0010001 first event 10:42:00 vs 10:35:00; pool-monitor 94% vs KPI 96%; INC0010004 error rate 6.4% vs 8%; INC0010002 critical threshold 95% vs above 90%; INC0010002 close notes recovery time vs earlier recovery.
### The runbook against the brief
- [Roles]: the runbook lists database engineering on-call and dba on-call as roles requested via PagerDuty; the brief says they were added by request and accepted in paging/chat, but does not record PagerDuty as the means for dba. Minor.
- [request-database-on-call] (2 of 4): the runbook merges two different actions, requesting database engineering on-call (INC0010001) and dba on-call (INC0010004), into one step.
- [check-connection-shape] (3 of 4): INC0010004 checked the open rate rather than shape and is described as varied while also counted; the count is supported only if INC0010004 is excluded (then 2 of 4: INC0010002, INC0010003). Count not supported as written.
- [check-error-rate] (3 of 4): the brief shows error rate checked in INC0010003 and recorded in all four as monitoring; the count is not tied to a check in the brief for INC0010001, INC0010002 and INC0010004 beyond Ravi's chat.
- [check-storage-latency] (3 of 4): the brief shows latency checked in INC0010003 (02:06:05) and INC0010001 (disk latency); INC0010004 latency was the first signal, not a check. Count uncertain.
- [check-reporting-job] (3 of 4) and [check-recon-batch] (4 of 4): INC0010003 reporting-job and INC0010004 reporting job were checked; supported.
- [do-not-raise-pool-size]: written as a general rule; the brief records the lesson as a rule from Marco only in INC0010001, while INC0010004 was an instruction for that incident, so only INC0010001 supports a rule.
- [do-not-restart-payments-api-pool]: in the brief this was a decision in each incident, not a stated rule; the runbook writes it as a Do not step.
- [Closing]: the close-code count of 3 of 4 matches the brief; link a problem record (3 of 4) is supported by INC0010001, INC0010002, INC0010004.
- Gate [Degraded payments-db primary]: the runbook omits the approval wait, which the brief records from the request until the approval; and the Before line lists treasury-ops approval without the settlement window.
- Roles: incident commander (1 of 4) and treasury-ops (1 of 4) are single-incident and written as roles of the procedure.

## Appendix D. Coverage and gaps
- Detection: shown. ITSI KPI events, aggregation policy, ticket, PagerDuty and channel were automatic in all four.
- Triage: shown. Checks of deploys, fraud-scoring, jobs, load and latency are recorded, though no single order.
- Mitigation: shown partly. Actions differ by incident; commands and consoles are not recorded.
- Verification: shown partly. Recovery of signals is recorded; the recovered mark was recorded as error rate under 0.5% in one incident and stable for 15 minutes in another.
- Communication: shown partly. Updates were posted by ticket comment and PagerDuty; recipients not recorded; no customer-facing communication.
- Follow-up: shown partly. Problem records linked in three incidents; follow-up with reporting owners and the storage provider ticket are open; none recorded for INC0010002 and INC0010003.
- Needed but not given: how to choose among causes; commands or consoles for ending sessions, restarting the pool and failover; the reason for severity levels; roles of most responders; approver at treasury-ops; the runbook Mei cited.
