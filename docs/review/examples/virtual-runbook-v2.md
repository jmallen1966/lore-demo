## When it applies
Payments stack connection saturation. In each incident an ITSI KPI threshold event created the episode via aggregation policy "payments-api service health"; the Splunk Add-on for ServiceNow then created the ticket, the ticket triggered PagerDuty on payments-sre via the ServiceNow integration, and the payments-sre primary on-call (Ravi) was notified by push and SMS. The payments-api connection pool and a database connection count crossed thresholds in each. A ticket, a PagerDuty incident and a Slack channel were created automatically.
- INC0010001: first signal payments-db db_connections_pct 84%, threshold 80, medium (monitoring, 10:35:00); 96% critical at 10:40:00; pool_in_use_pct 96% and pool-monitor "payments-api connection pool saturated" at 10:42:00; ticket 10:42:10; PagerDuty 10:42:25.
- INC0010002: first signal ledger-db-2 db_connections_pct 80%, threshold 80, medium (monitoring, 13:50); nothing recorded between 13:50 and 14:05; at 14:05 ledger-db-2 97% critical, payments-api pool 91% high, pool-monitor "ledger-db-2 connections above 90%"; ticket 14:05:01; PagerDuty 14:05:10. Ravi said connections had "been climbing for a while, not a spike" (chat, 14:06:10).
- INC0010003: first signal payments-db db_connections_pct 91%, threshold 90, high (monitoring, 02:01:00); pool 92% at 02:01:10; pool-monitor 02:03:00; ticket 02:03:10; PagerDuty 02:03:25. Connections jumped from 45% to 91% at 02:01 (chat, 02:07:50).
- INC0010004: first signal payments-db storage_latency_ms 46 ms, medium (monitoring, 16:19:00), not connections; db_connections_pct 95% critical and pool-monitor alert at 16:20:00; pool 97% and error rate 6.4% at 16:20:30; ticket 16:20:10; PagerDuty 16:20:25. Ravi said latency "was 2ms at 16:17" (chat, 16:27).

## When it does not apply
None in this group.

## Impact and severity
- INC0010001: payments-api pool saturated, payments-db connections near max; error rate 1.2% (monitoring, 10:42:30); timeouts getting a connection (Ravi, chat, 10:43:30); merchants reporting failed checkouts, "a few dozen tickets so far" (Dana, chat, 10:48:30). Traffic flat (Priya, chat, 10:45:20).
- INC0010002: ledger-db-2 connections 97% and pool 91% (monitoring, 14:05); error rate 2.1%, "creeping up" (Ravi, chat, 14:07:30). Affected customers or users not in the brief. Request rate flat (Tomas, chat, 14:11:00).
- INC0010003: pool 92% and payments-db connections 91% (monitoring, 02:01:10); error rate 0.1% with "volume is tiny right now" (chat, 02:04:25). No user or customer impact stated.
- INC0010004: payments through payments-api failing, payments-db primary degraded; connections 95%, pool 97%, error rate 6.4% (monitoring, 16:20:30); 8% (Ravi, chat, 16:21:10; Jun, ticket and chat, 16:38); latency about 190ms (chat, 16:45:30). Who was affected is not stated beyond "payments".
Severity:
- All four tickets were created at priority 3 - Moderate; chat bot showed P3 in INC0010001 (chat, 10:42:28), INC0010002 (chat, 14:05:13), INC0010004 (chat, 16:20:28).
- Raised to SEV2 and priority 2 - High by Ravi: INC0010001 (ticket work note, 10:47:00; paging, 10:47:00); INC0010002 (ticket, 14:10:00; paging, 14:10:00). Reason not in the brief.
- Raised to SEV1 and priority 1 - Critical by Ravi: INC0010004 (ticket, 16:24; paging, 16:24:00). Reason not in the brief.
- INC0010003 stayed at 3 - Moderate / P3, urgency low (ticket, 02:03:10; paging); no incident declared. Ravi's note: "Decision per Lena: monitor only, no incident declared; revisit if still firing after 20 min." (ticket, 02:09:00).

## Roles and escalation
- INC0010001: Ravi (payments-sre primary on-call) paged 10:42:27, acknowledged 10:43:00, joined chat 10:42:39. Priya joined 10:44:09, Dana 10:48:29 (relayed merchant tickets), Tomas 10:52:39; roles not stated. Ravi requested database engineering on-call, "database engineering on-call added" (paging, 10:53:00); Marco accepted 10:53:00 and joined chat 10:53:09 (role: database engineering on-call, per the request).
- INC0010002: Ravi paged 14:05:12, acknowledged 14:05:20, joined 14:05:24. Mei joined 14:06:49, Tomas 14:07:54, Dana 14:12:04, Priya 14:12:39 (chat); roles not stated. No one other than Ravi recorded as paged; how others were requested is not recorded. Dana gave guidance (chat, 14:21:15).
- INC0010003: Ravi paged 02:03:27, acknowledged 02:03:30. Mei joined 02:04:49 and Lena 02:07:34 ("just got on, catching up"); no page recorded; roles not stated. Lena gave the monitor-only direction and resolved the ticket and PagerDuty incident. Nobody requested or added.
- INC0010004: Ravi paged 16:20:27, acknowledged 16:20:40. Mei joined 16:21:29, Tom 16:23:19, Jun 16:24:34 ("taking IC", chat, 16:24:35; incident commander), Priya 16:31:09, Dana 16:53:19; roles not stated except Jun and Dana (dba). Ravi requested "dba on-call added" at 16:50:00; Dana accepted 16:53:20.
- A responder was explicitly added by request in INC0010001 and INC0010004. An incident commander was named only in INC0010004.

## Before you start
- All four: PagerDuty, Slack channel, ServiceNow ticket, ITSI KPIs (db_connections_pct, pool_in_use_pct, error_rate_pct) and pool-monitor.
- INC0010001: Marco "reading the session list on payments-db" (chat, 10:53:10); command or console used to end sessions not in the brief. No access or approvals mentioned.
- INC0010002: pool restart tool or command not in the brief; how open connections were observed not tied to a tool.
- INC0010003: the deploy log (chat, 02:05:10); other dashboards or commands not in the brief.
- INC0010004: treasury-ops approval was needed for failover; consoles or commands for checks and failover not in the brief; access not in the brief.

## Branch map
- [decision-after-ruling-out-deploy-and-jobs] condition not stated (the branches differ by what the incidents did next):
  - [branch-end-idle-sessions]: INC0010001
  - [branch-restart-pool-after-leak]: INC0010002
  - [branch-monitor-only-batch]: INC0010003
  - [branch-failover-after-approval]: INC0010004
- [decision-declare-severity]: declared (SEV2: INC0010001, INC0010002; SEV1: INC0010004); not declared: INC0010003.
- [decision-pool-restart]: declined: INC0010001, INC0010004; done: INC0010002; INC0010003 not mentioned.

## Procedure as practised
Order varied across incidents; each incident's own order is given where lines differ.

1. [acknowledge-page] (action) The on-call engineer acknowledged the page. Actor: payments-sre primary on-call. Target: PagerDuty incident. Tool or command: PagerDuty (push and SMS notification). Gate: none. Time: as listed.
   - Done in: INC0010001 (paging, 10:43:00); INC0010002 (paging, 14:05:20); INC0010003 (paging, 02:03:30); INC0010004 (paging, 16:20:40).
2. [check-deploys] (check) (triage) order varied: INC0010001 checked deploys first among the ruled-out causes (10:46:30), before declaring severity (10:47:00); INC0010002 noted climbing connections (14:06:10), then ruled out deploy (14:08:20) and reporting-job (14:09:30), before declaring SEV2 (14:10:00); INC0010003 checked error rate (02:04:25), then deploys (02:05:10), storage latency (02:06:05), fraud-scoring (02:06:50), reporting-job (02:07:15); INC0010004 checked deploys (16:21:55) and connection open rate (16:22:15) before declaring SEV1 (16:24:00). Checked deploys; ruled it out. Actor: responders (Ravi in INC0010001 per the work note and chat; others role not stated). Tool: deploy log in INC0010003 (chat, 02:05:10); otherwise command not in the brief.
   - Done in: INC0010001 ("last payments-api deploy was 6 days ago. so not that", chat, 10:46:30); INC0010002 ("last deployed 6 days ago", chat, 14:08:20); INC0010003 (no deploys in last 12h per deploy log, chat, 02:05:10); INC0010004 ("nothing shipped to payments-api in days", chat, 16:21:55).
3. [check-error-rate-and-load] (check) (triage) Checked error rate or load. Target: error rate / request rate.
   - Done in: INC0010002 (load flat, Tomas, chat, 14:11:00); INC0010003 (error rate, chat, 02:04:25); INC0010004 (connection open rate flat, chat, 16:22:15).
   - Not mentioned in: INC0010001 (traffic flat noted by Priya, chat, 10:45:20, which is the equivalent; listed here for completeness).
4. [rule-out-fraud-scoring] (check) (triage) Checked fraud-scoring; ruled it out. 
   - Done in: INC0010001 ("fraud-scoring volume is normal, ruling it out", chat, 10:50:30); INC0010002 ("fraud-scoring doesn't talk to ledger-db-2", chat, 14:12:40); INC0010003 ("connections flat, not it", chat, 02:06:50); INC0010004 (volume normal, Mei, chat, 16:25:45).
5. [rule-out-batch-or-reporting-job] (check) (triage) Checked recon-batch or reporting-job.
   - Done in: INC0010001 (recon-batch "that only runs at 02:00, not it", chat, 10:51:50); INC0010002 (reporting-job idle, last run finished 13:10, chat, 14:09:30; recon-batch not scheduled until 02:00, chat, 14:13:10); INC0010003 (reporting-job quiet, chat, 02:07:15; matched the jump to recon-batch start at 02:00:05, chat, 02:08:10; found it was the cause); INC0010004 (reporting_job idle, last finished 15:40, chat, 16:25:10; recon-batch not until 02:00, Tom, chat, 16:29:10).
6. [declare-severity] (decision) Declared severity (condition not stated; reason not in the brief). Actor: Ravi, payments-sre primary on-call. Tool: ticket and PagerDuty.
   - Done in: INC0010001 SEV2/P2 (ticket work note and paging, 10:47:00); INC0010002 SEV2/P2 (ticket and paging, 14:10:00); INC0010004 SEV1/P1 (ticket and paging, 16:24:00).
   - Not done in: INC0010003, which stayed P3 with no incident declared (ticket, 02:03:10; Ravi's note "Decision per Lena: monitor only, no incident declared; revisit if still firing after 20 min.", ticket, 02:09:00).
7. [send-status-update] (comms) Sent a status update. Actor: Ravi (INC0010001, INC0010002); Jun (INC0010004). Recipients not stated.
   - Done in: INC0010001 (10:48:30; 11:06:00, ticket comment and paging); INC0010002 (14:10:15; 14:28:10, paging; ticket comment); INC0010004 (16:38; 17:41:10, ticket; paging).
   - Not mentioned in: INC0010003 (no stakeholder updates).
8. [request-specialist-on-call] (handoff) Requested a specialist on-call.
   - Done in: INC0010001 (database engineering on-call added, paging, 10:53:00; Marco accepted 10:53:00); INC0010004 (dba on-call added, 16:50:00; Dana accepted 16:53:20).
   - Not mentioned in: INC0010002, INC0010003 (nobody requested or added in INC0010003).
9. [decision-pool-restart] (decision) Whether to restart payments-api pods or pool. Condition not stated for INC0010001 and INC0010004 beyond quoted reasons.
   9a. [pool-restart-declined] (declined) 
   - Declined in: INC0010001 (Ravi, chat, 10:55:40, "they'd just reconnect into the same full db"); INC0010004 (Ravi, chat, 16:26:10, "reconnect into the same slow queries").
   9b. [restart-payments-api-pool] (action) Restarted the payments-api pool on Dana's guidance to bounce the pool, not ledger-db-2. Actor: role not stated. Tool or command not in the brief. Time: 14:23:20.
   - Done in: INC0010002 (chat, 14:21:15; pool restarted 14:23:20). Recovery: connections normal 14:24:30, error rate normal 14:26:00, recovery through 14:28:00; resolved 14:28:10 by Ravi.
   - Not mentioned in: INC0010003.
10. [decline-pool-bump] (declined) Did not raise or bump the pool.
   - Declined in: INC0010001 (Marco, "Last time that tipped the database over", chat, 10:57:30; "Don't raise the pool"); INC0010004 (Mei, "wouldn't help, db is the bottleneck not the pool", chat, 16:26:55); INC0010002 (raising max_connections not performed; Mei "neither feels great at 97%", chat, 14:18:30).
11. [decision-after-ruling-out-deploy-and-jobs] (decision) Condition not stated. Branches:
   11a. [branch-end-idle-sessions] INC0010001
   11a.1 [identify-idle-sessions] (check) Marco read the session list on payments-db; found idle sessions from reporting-job were the cause ("Cause: idle sessions from reporting-job", ticket work note, 10:57:30). Also earlier: disk latency and replication fine (10:52:40).
   11a.2 [end-idle-sessions] (action) Tomas ended the idle reporting-job sessions (ticket work note, 10:59:00; chat "ok on it" 10:58:20). Command not in the brief. No approval or wait recorded.
   11a.3 Recovery: signals recovered 10:59:40 to 11:04:00; status update 11:06:00; waited ("we'll watch it for a while"); resolved 11:19:30 by Ravi ("stable for 15 min, closing out").
   11b. [branch-restart-pool-after-leak] INC0010002
   11b.1 [observe-connection-growth] (check) (triage) Observed open connections growing linearly with many idle 30+ min (14:14:00); recorded payments-api connection leak (14:17:30; Dana, "that looks like the app side", 14:16:10).
   11b.2 [hold-failover-and-max-connections] (declined) Runbook options of raising max_connections or failover discussed (Mei, 14:18:30); failover held (Dana? stated in chat 14:19:15: "failover would drop in-flight writes too, i'd avoid that"). Then step 9b. Recovery as in 9b.
   11c. [branch-monitor-only-batch] INC0010003
   11c.1 Lena directed "It's the 2am recon batch. Leave it unless it's still firing after 20 minutes." (chat, 02:08:40); Ravi noted in ticket (02:09:00); held; Mei recorded cause "batch job load" (02:12:20). No action taken.
   11c.2 Recovery: connections dropped 02:14:00, pool 71% at 02:16:00; alert cleared 02:16; recon-batch finished 02:17:00; resolved by Lena 02:18:30 ("thanks both, closing out"). The 20-minute condition was not reached.
   11d. [branch-failover-after-approval] INC0010004
   11d.1 [reject-pool-restart-bump-and-query-kill] Pool restart (16:26:10) and pool bump (16:26:55) rejected; killing queries rejected (Mei, "they'd retry straight back in", 16:29:40).
   11d.2 [hold-failover-for-approval] (gate) Failover held pending treasury-ops approval (Priya, "No failover until treasury ops says so", 16:31:10); request sent by 16:31:45; Mei 16:33:20 "waiting on their reply"; storage provider ticket opened 16:49:00; dba requested 16:50:00; pinged again 17:12:00; approval 17:32:15 (chat). Who approved not stated.
   11d.3 [fail-over-to-standby] (action) Failover started 17:33:30, done 17:34:20 (ticket note says 17:34). Command not in the brief.
   11d.4 Recovery: signals recovered 17:37:30 to 17:41:00; resolved 17:41:10 (Jun, "error rate under 0.5%").

## If the procedure does not resolve it
No incident in this group reached this point.

## Communication
1. [send-status-update] See Procedure line 7. Done in: INC0010001 (10:48:30; 11:06:00); INC0010002 (14:10:15; 14:28:10); INC0010004 (16:38; 17:41:10). Not mentioned in: INC0010003. Recipients not stated; no customer-facing communication recorded in INC0010004.
2. [relay-merchant-reports] (comms) Dana relayed merchant tickets ("a few dozen tickets so far", chat, 10:48:30). Done in: INC0010001 (seen once).
3. [open-storage-provider-ticket] (action) Storage provider ticket opened 16:49; no provider response recorded. Done in: INC0010004 (seen once).

## Practices in every incident
- [check-deploys]: INC0010001 (chat, 10:46:30); INC0010002 (chat, 14:08:20); INC0010003 (chat, 02:05:10); INC0010004 (chat, 16:21:55).
- [rule-out-fraud-scoring]: INC0010001 (chat, 10:50:30); INC0010002 (chat, 14:12:40); INC0010003 (chat, 02:06:50); INC0010004 (chat, 16:25:45).
- [acknowledge-page]: INC0010001 (paging, 10:43:00); INC0010002 (paging, 14:05:20); INC0010003 (paging, 02:03:30); INC0010004 (paging, 16:20:40).

## Closing and after
- INC0010001: ticket opened 10:42:10, resolved 11:19:30 by Ravi, closed 2026-06-06 11:19:30 by system; close code "Workaround provided". PRB0040001 linked 11:20:00. Open: follow-up with reporting owners next day (reason not in the brief). Lesson: Marco's "Don't raise the pool" (chat, 10:57:30).
- INC0010002: resolved 14:28:10 by Ravi, closed 2026-06-14 14:28:10 by system; close code "Workaround provided". PRB0040002 linked 14:28:40. The leak itself appears left open (inferred in the brief). No follow-ups or lessons recorded. Ravi: "i'll watch it for a bit" (14:28:10).
- INC0010003: resolved by Lena 02:18:30, closed 2026-06-21 02:18:30 by system; close code "No resolution provided" (reason not in the brief). No linked problem or change records. Follow-ups or lessons not in the records.
- INC0010004: resolved 17:41:10, closed 2026-06-27 17:41:10 by system; close code "Workaround provided". PRB0040004 linked 17:41:40. Open: storage provider ticket. No other follow-ups recorded.

## Holds, approvals and things not to do
- [hold-failover-for-approval] only if: fail over payments-db to standby. Applies: INC0010004, slow storage on payments-db primary. Approver: treasury-ops (individual not stated). Reason/rule: Priya, "No failover until treasury ops says so" (chat, 16:31:10). Incidents: INC0010004 (approval 17:32:15, failover 17:33:30). Went other way: none.
- [hold-failover-and-max-connections] declined, not a never: failover in INC0010002. Reason: "failover would drop in-flight writes too, i'd avoid that" (chat, 14:19:15). Kept as a decline.
- [lesson-dont-raise-pool] never: raise the payments-api pool. Marco, "Don't raise the pool" (chat, 10:57:30), reason "Last time that tipped the database over". Incidents: INC0010001. Other incidents: INC0010004 declined with Mei's reason "wouldn't help, db is the bottleneck not the pool" (a decline, not a rule); INC0010002 did not raise it. No incident went the other way.
- [restart-payments-api-pool] ledger-db-2 never restarted: Dana, do not restart ledger-db-2 (chat, 14:21:15), guidance given as the instruction to bounce the pool instead. Incidents: INC0010002.
- [monitor-only-revisit] only if: act on INC0010003 batch alert only if still firing after 20 minutes; Lena (chat, 02:08:40). Incidents: INC0010003 (condition not reached).

## Causes and conditions
- INC0010001: Marco, "Cause: idle sessions from reporting-job" (ticket work note, 10:57:30). Last payments-api deploy 6 days ago (10:46:30). Why the job left idle sessions not stated; caused_by empty.
- INC0010002: Ravi, "payments-api connection leak. Connections grow linearly, many idle 30+ min." (ticket; paging, 14:17:30); Dana, "that looks like the app side" (chat, 14:16:10); Dana: ledger-db-2 primary since the April migration and "the catalog was never fixed" (chat, 14:21:15). Last deploy 6 days ago; reporting-job last finished 13:10. Problem PRB0040002.
- INC0010003: Lena, "It's the 2am recon batch" (chat, 02:08:40); Mei recorded "batch job load" (ticket and chat, 02:12:20). recon-batch started 02:00:05; no deploys in last 12h. Middle of the night.
- INC0010004: no explicit root cause. Jun: "due to a degraded payments-db primary" (ticket, 16:38). PRB0040004: "Storage latency degradation on payments-db primary; ticket open with storage provider". Underlying cause not stated. Priya: "We're inside the settlement window" (chat, 16:31:10).

## Appendix A. Written procedures referred to
- Mei: "runbook says raise max_connections or fail over the db. neither feels great at 97%" (INC0010002, chat, 14:18:30); runbook not named; the team did not follow it. Relates to [hold-failover-and-max-connections] and [decline-pool-bump].
- INC0010001: no written procedure. INC0010003, INC0010004: none referred to.

## Appendix B. Open questions
Brief's questions, carried forward:
- INC0010001, INC0010002, INC0010004: why was SEV2 or SEV1 declared at those moments (10:47:00, 14:10:00, 16:24) and what rule decided between them?
- INC0010003: why was no incident declared while a PagerDuty incident and channel existed, and who is Lena and what authority did she have? Why was the close code "No resolution provided"?
- INC0010002: what exactly was done to restart the pool, and what is the runbook Mei cited? Why was Ravi's "opened this channel" said when the integration created it? How were others requested to join?
- INC0010001: how were sessions ended, and what happened "last time" when the pool was raised? Why does reporting-job leave idle sessions?
- INC0010004: why did latency degrade, who at treasury-ops approved, why did the approval take until 17:32:15, and why was Jun made IC? What commands were used for the failover?
- Which tools or dashboards were used for the deploy, load, latency and session checks in all four?
- Why was a pool restart right in INC0010002 but wrong in INC0010001 and INC0010004, beyond the circumstances noted?
New:
- [decision-after-ruling-out-deploy-and-jobs], [declare-severity], [decision-pool-restart]: conditions not stated.
- [request-specialist-on-call]: how Mei, Tomas, Dana, Priya (INC0010002) and Mei, Lena (INC0010003) came to join is not recorded.
- [open-storage-provider-ticket], [relay-merchant-reports]: seen once.
- [send-status-update]: recipients not stated.
- Order of checks differs between incidents ([check-deploys], [check-error-rate-and-load]).
- Line 3 lists INC0010001 as Not mentioned although Priya noted traffic flat (chat, 10:45:20); treat as a gap in the record of that check.

## Appendix C. Brief gaps
- Commands, consoles and tools for most checks, session ending, pool restart and failover.
- Reasons for severity declarations; recipients of updates; roles of most responders; who at treasury-ops approved.
- Discrepancies in the brief: INC0010001 first event 10:42:00 vs episode 10:35:00 and pool-monitor 94% vs KPI 96%; INC0010002 close notes recovery 14:28 vs connections normal 14:24:30; INC0010003 ticket alert at 02:03 vs KPI 02:01:00; INC0010004 error rate 6.4% vs 8% and failover time 17:34 vs 17:33:30.