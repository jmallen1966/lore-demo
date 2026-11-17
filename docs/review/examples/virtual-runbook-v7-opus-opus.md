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
- Only if: fail over payments-db to the standby — inside the settlement window; treasury-ops approval; the wait ran from the request to treasury-ops until the approval, with a second ping sent during it — treasury-ops (who at treasury-ops approved is not recorded) — [Degraded payments-db primary]
- Only if: stay at monitor only with no incident declared — revisit if still firing after 20 minutes (the condition was not reached; the alert cleared first) — a responder whose role is not stated gave the direction — [Scheduled recon-batch load]
- Never, stated as a rule: raise the payments-api pool — the reason given was that last time that tipped the database over; it was also recorded as the lesson of INC0010001 — [do-not-raise-pool-size]
- Never, stated as a rule: restart ledger-db-2 — a responder gave the guidance to bounce the payments-api pool, not ledger-db-2; the same message noted that ledger-db-2 has been the primary since a migration and that the catalog was never fixed; no other reason recorded — [payments-api connection leak]
- Declined, not a rule: restart the payments-api pods (INC0010001) — the reason given was that they would just reconnect into the same full database — [do-not-restart-payments-api-pool]
- Declined, not a rule: restart the payments-api pool (INC0010004) — the reason given was that they would reconnect into the same slow queries — [do-not-restart-payments-api-pool]
- Declined, not a rule: bump the pool (INC0010004) — the reason given was that it would not help, as the database was the bottleneck, not the pool — [do-not-raise-pool-size]
- Declined, not a rule: kill long queries — the reason given was that they would retry straight back in — [Degraded payments-db primary]
- Declined, not a rule: raise max_connections — no reason recorded beyond the view that neither runbook option felt right at 97% — [payments-api connection leak]
- Declined, not a rule: fail over the database (INC0010002) — the reason given was that failover would drop in-flight writes too — [payments-api connection leak]

## Appendix A. Why
- [acknowledge-page] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: not recorded.
- [check-recent-deploys] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: not recorded; the results were given as the reason to rule a deploy out (last payments-api deploy six days earlier in INC0010001 and INC0010002; no deploys in the deploy log in the preceding 12 hours in INC0010003; nothing shipped to payments-api in days in INC0010004).
- [check-connection-shape] (incidents: INC0010002, INC0010003; INC0010004 checked the connection open rate) Why: not recorded.
- [check-error-rate] (incidents: INC0010002, INC0010003, INC0010004) Why: not recorded.
- [check-traffic-load] (incidents: INC0010001, INC0010002) Why: not recorded.
- [check-storage-latency] (incidents: INC0010001, INC0010003, INC0010004) Why: not recorded.
- [check-fraud-scoring] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: not recorded; it was ruled out on normal volume (INC0010001, INC0010004), on fraud-scoring not talking to ledger-db-2 (INC0010002) and on flat connections (INC0010003).
- [check-reporting-job] (incidents: INC0010002, INC0010003, INC0010004) Why: not recorded.
- [check-recon-batch] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: not recorded; ruled out on its schedule in INC0010001, INC0010002 and INC0010004; accepted as the cause in INC0010003.
- [request-database-on-call] (incidents: INC0010001, INC0010004) Why: not recorded.
- [read-session-list] (incidents: INC0010001; INC0010002 as counted by the runbook) Why: not recorded.
- [do-not-restart-payments-api-pool] (incidents: INC0010001, INC0010004; restarted in INC0010002) Why: on the step.
- [do-not-raise-pool-size] (incidents: INC0010001, INC0010004) Why: on the step.
- [determine-cause] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: not recorded.
- [record-cause] (incidents: INC0010001, INC0010002, INC0010003; INC0010004 as counted by the runbook) Why: not recorded.
- [monitor-recovery] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: not recorded; in INC0010001 a responder said they would watch it for a while before closing and resolved once it was stable for 15 minutes; in INC0010004 recovery was called at an error rate under 0.5%.
- [Degraded payments-db primary] gate (incidents: INC0010004) Why: the reason given was that it was inside the settlement window, and that there would be no failover until treasury ops said so.
- [Scheduled recon-batch load] gate (incidents: INC0010003) Why: the reason given was that it was the scheduled recon batch.
- [Idle sessions from reporting-job] (incidents: INC0010001) Why: not done is on the precedent; for ending the sessions, the cause was recorded as idle sessions from reporting-job; no other reason recorded. Why reporting-job left idle sessions: not recorded.
- [payments-api connection leak] (incidents: INC0010002) Why: not done is on the precedent; the pool restart followed a responder's guidance to bounce the payments-api pool, not ledger-db-2, after the leak was judged to be on the app side; no other reason recorded.
- [Scheduled recon-batch load] (incidents: INC0010003) Why: monitor only because it was the scheduled recon batch; why no incident was declared beyond that, and why the close code was "No resolution provided": not recorded.
- [Degraded payments-db primary] (incidents: INC0010004) Why: not done is on the precedent; for the failover, a status update attributed the impact to a degraded payments-db primary; why a responder took incident commander, why the storage provider ticket was opened and why the dba on-call was added: not recorded.

## Appendix B. Written procedures referred to
- INC0010002: a responder said the runbook says raise max_connections or fail over the db, and that neither felt right at 97%. The runbook is not named and the team did not follow it. It concerns no step; it bears on [payments-api connection leak] and [determine-cause].
- INC0010001, INC0010003, INC0010004: none referred to.

## Appendix C. Open questions
The on-call responders (payments-sre):
- Which tools, dashboards or commands were used for the checks: [check-recent-deploys] (the deploy log is recorded in INC0010003 only), [check-connection-shape], [check-error-rate], [check-traffic-load], [check-storage-latency], [check-fraud-scoring], [check-reporting-job], [check-recon-batch], [monitor-recovery].
- Why SEV2 or SEV1 was declared in INC0010001, INC0010002 and INC0010004, and what decided between them (Severity and communication).
- Why the database engineering on-call and the dba on-call were requested: [request-database-on-call].
- How others were requested to join in INC0010002, and why a responder said they opened the channel when the integration created it.
- Who received the status updates (Severity and communication).
- How the payments-api pool was restarted: [payments-api connection leak].
- Why a responder took incident commander, and why the storage provider ticket was opened: [Degraded payments-db primary].
- What error rate counts as recovered beyond the one incident that used under 0.5%: [monitor-recovery].

A specialist team (database engineering, dba):
- How the idle sessions were ended: [Idle sessions from reporting-job].
- What happened the last time the pool was raised: [do-not-raise-pool-size].
- Whether not restarting ledger-db-2 is tied to its being primary since a migration and the catalog never being fixed: [payments-api connection leak].
- What commands were used for the failover, and what came of the dba message asking to confirm storage latency: [Degraded payments-db primary].
- Distinguishing signs not recorded: the records do not establish how to choose between precedents at [determine-cause], or why a pool restart was right in INC0010002 but declined in INC0010001 and INC0010004 beyond the circumstances noted: [do-not-restart-payments-api-pool].

The owner of the service or the business (treasury-ops, reporting owners, payments-api owners):
- Who at treasury-ops approves, how to reach them, why the approval took as long as it did, and whether the settlement window gate is a standing rule: [Degraded payments-db primary].
- Why reporting-job leaves idle sessions: [Idle sessions from reporting-job].
- The fix for the leak (PRB0040002): [payments-api connection leak]. The cause of the storage latency (PRB0040004): [Degraded payments-db primary].
- What authority the responder who directed monitor only had, why no incident was declared while a PagerDuty incident and channel existed, and why the close code was "No resolution provided": [Scheduled recon-batch load].
- Whether any of the incidents were in or out of normal hours.

Roles marked "(assumed)": none are marked in the runbook.

Whys not recorded: [acknowledge-page], [check-recent-deploys], [check-connection-shape], [check-error-rate], [check-traffic-load], [check-storage-latency], [check-fraud-scoring], [check-reporting-job], [check-recon-batch], [request-database-on-call], [read-session-list], [determine-cause], [record-cause], [monitor-recovery].

Accounts that conflict:
- INC0010001: the ticket description gives a later first event than the episode; pool-monitor gave payments-db at 94% where the KPI showed 96%; the work note records the sessions ended at a time when chat shows only an acknowledgement of the task ([Idle sessions from reporting-job]).
- INC0010002: the guidance was posted twice; close notes place recovery later than connections and error rate returned to normal; the episode description says above 90% while the threshold fired on was 95% ([payments-api connection leak]).
- INC0010003: the monitor-only direction was posted twice; the ticket places the alert later than the KPI events; ticket priority 3 - Moderate against monitoring severity high ([Scheduled recon-batch load]).
- INC0010004: error rate 6.4% in monitoring against 8% in chat and ticket; "reporting-job" against "reporting_job"; the ticket note gives failover start and completion together while chat shows an earlier start; the approval appears only in chat ([Degraded payments-db primary]).

The runbook against the brief:
- [record-cause] counts 4 of 4, but the brief records no explicit root cause for INC0010004, only a status update attributing impact to a degraded primary and the problem record description; the brief supports 3 of 4. Its How (ServiceNow ticket work note) is recorded for INC0010001 only; INC0010002 and INC0010003 were recorded in the ticket, paging or chat.
- [read-session-list] counts 2 of 4; INC0010002 observed open connections growing with many idle, but the brief does not tie this to a tool or show a session list was read.
- [check-error-rate] merges checking error_rate_pct with checking request volume; request volume is recorded only in INC0010003 and overlaps [check-traffic-load].
- [do-not-restart-payments-api-pool] merges a declined pod restart (INC0010001) with a declined pool restart (INC0010004), and is written as a Do not where the brief records only declines with reasons; no one said never, and INC0010002 restarted the pool.
- [request-database-on-call] merges requests to two different on-calls (database engineering in INC0010001, dba in INC0010004), each from a single incident.
- [check-recent-deploys] How (the deploy log) comes from INC0010003 only and is written as shared practice.
- [check-storage-latency] How (ITSI storage_latency_ms) is not recorded as the means of the check; the brief leaves the latency check tools open, and INC0010001 recorded disk latency.
- [Degraded payments-db primary] gate omits the wait recorded with it: from the request to treasury-ops until the approval, with a second ping.
- Before you start: "treasury-ops approval for a failover" omits the settlement window the brief records with it.
- Roles: the database engineering on-call is written as requested to read the session list; the brief does not record why it was requested.
- [payments-api connection leak] Outcome says a responder watched for a while, then resolved; the brief records the remark about watching at the moment of resolution, so the order is not shown.
- [Scheduled recon-batch load] says connections jumped from normal; the brief gives the starting level, not that it was normal.
- Closing: "No resolution provided" where no action was taken states a condition the brief does not record; the reason for that close code is not in the brief.

## Appendix D. Coverage and gaps
- Detection: shown. All four started with an ITSI KPI threshold event, a ServiceNow ticket, a PagerDuty page to payments-sre and a Slack channel. In INC0010002 nothing is recorded between the first medium signal and the critical one.
- Triage: shown partly. The checks and their results are recorded; the tools and commands used for them are not, apart from the deploy log in INC0010003 and the session list in INC0010001.
- Mitigation: shown partly. Ending idle sessions, the pool restart, monitor only and the failover are recorded with who decided them; the commands and consoles are not.
- Verification: shown partly. Recovery of connections, pool and error rate is recorded, with stable for 15 minutes in INC0010001 and under 0.5% in INC0010004; how it was watched is not tied to a tool, and INC0010002 and INC0010003 record no criterion.
- Communication: shown partly. Severity changes and two updates in each of INC0010001, INC0010002 and INC0010004 are recorded; recipients and severity reasons are not; no customer-facing communication is recorded; INC0010003 had no updates.
- Follow-up: shown partly. Problem records were linked in INC0010001, INC0010002 and INC0010004; follow-up with reporting owners and the open storage provider ticket are recorded; INC0010002 and INC0010003 record no follow-ups or lessons, so a written follow-up step absent here cannot be told apart from one the records do not show.

What this runbook needed that the brief did not give: the tools and commands for each check, for ending sessions, for restarting the pool and for failing over; the reasons and criteria for SEV2 against SEV1; signs that tell the four precedents apart at [determine-cause] and that say when a pool restart is acceptable; why the database on-calls were requested; who at treasury-ops approves and how to reach them; what the settlement window covers and whether the incidents fell in normal hours; recipients of updates; what happened the last time the pool was raised; the authority behind the monitor-only direction; and the reasons for the close codes.
