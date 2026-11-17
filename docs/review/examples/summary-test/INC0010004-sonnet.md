## Records
Incident INC0010004 (PagerDuty incident #4804, id QWUNV6M; ITSI episode 2640f8ae-2669-503e-af12-65e74c0cba07). Four kinds of record are present: monitoring episode, ticket, paging record, chat channel (#inc-4804-payments-db-connections-above-90). All use the -04:00 offset on 2026-06-24 (the records give no zone name). Monitoring: 16:19:00 to 17:41:00 on 2026-06-24 for events, with activity continuing to 2026-06-27 17:41:10 (Closed). Ticket: 16:20:10 on 06-24 to closure 2026-06-27 17:41:10. Paging: 16:20:25 to 17:41:10 on 06-24. Chat: 16:20:28 to 17:41:12 on 06-24.

## How it started
Earliest signal: ITSI KPI threshold on payments-db, storage_latency_ms 46 ms (medium, at or above 20ms) at 16:19:00 (monitoring, 16:19). The episode was created at 16:19:00 by aggregation policy "payments-api service health" (monitoring, 16:19). At 16:20:00 the KPI db_connections_pct hit 95% (critical, threshold 95) on payments-db, and pool-monitor fired "payments-db connections above 90%: payments-db connections 95% of max_connections; payments-api pool 97% in use; payment error rate 6.4%" (monitoring, 16:20). At 16:20:30 pool_in_use_pct 97% (critical, threshold 95) and error_rate_pct 6.4% (critical, threshold 5) on payments-api (monitoring, 16:20:30). Storage latency later rose to 121 ms (high, threshold 100) at 16:22 and 183 ms (critical, threshold 180) at 16:25 (monitoring). Ravi later noted latency "was 2ms at 16:17" (chat, 16:27). Reach to team: the Splunk Add-on for ServiceNow created INC0010004 at 16:20:10 (monitoring/ticket, 16:20:10); the ticket triggered PagerDuty #4804 on payments-sre at 16:20:25 (ticket, 16:20:25; paging, 16:20:25); Ravi (payments-sre primary on-call) was notified by push and SMS at 16:20:27 (paging, 16:20:27). Slack channel was created by the Slack integration at 16:20:28 (paging, 16:20:28).

## Who and what was affected
Payments through payments-api were failing; payments-db primary was degraded. Initial values: db connections 95% of max_connections, pool 97% in use, error rate 6.4% (monitoring, 16:20:30). Ravi said error rate was 8% at 16:21 and the pool was nearly full (chat, 16:21:10). Jun's update: payments failing at about 8%, errors steady, no worse (ticket, 16:38; chat, 16:38). Latency about 190ms at 16:45:30 (chat, 16:45:30). Recovery: at 17:38 error rate 2.1% (high) and pool 61% (normal); at 17:41 error rate 0.3% (normal) (monitoring). Who specifically was affected (customers etc.) is not stated beyond "payments".

## Severity and communication
Ticket was created at priority 3 - Moderate (ticket, 16:20:10); chat's PagerDuty bot also showed Priority: P3 (chat, 16:20:28). Ravi declared SEV1 and set priority to 1 - Critical at 16:24:00 (ticket, 16:24); paging shows priority changed to P1 by Ravi at 16:24:00 (paging). Monitoring severity was critical. Status updates by Jun: 16:38 "Payments are failing at about 8% due to a degraded payments-db primary. Failover is on hold pending treasury-ops approval; errors are steady, no worse." (ticket comment; paging); 17:41:10 "Payments recovered after failover to the standby. Error rate is below 0.5%. Storage provider ticket remains open." (ticket; paging). Who the updates were sent to is not stated.

## Who responded
Ravi: paged by push and SMS at 16:20:27, acknowledged 16:20:40 (paging), joined chat 16:20:39 (chat); assigned_to Ravi at 16:20:40. Mei joined 16:21:29; Tom joined 16:23:19; Jun joined 16:24:34 and said "taking IC" (chat, 16:24:35); Priya joined 16:31:09; Dana joined 16:53:19. Responder request "dba on-call added" made by Ravi at 16:50:00 (paging); Dana (dba) accepted at 16:53:20 (paging; ticket). Roles stated: Jun as IC (chat, 16:24:35); Ravi payments-sre primary on-call (paging, 16:20:27); Dana dba (paging, 16:53:20). Roles of Mei, Tom, Priya not stated. Automation: ITSI created episode; Splunk Add-on created ticket; PagerDuty integration assigned/moved state, triggered paging, and added responder-request notes; Slack integration created channel; ServiceNow sync status changes; system closed the ticket on 06-27.

## Timing, conditions and context
Wednesday 2026-06-24 (inference: calendar date), 16:19 to 17:41 local (-04:00). Whether in or outside normal hours is not stated. Priya said "We're inside the settlement window" (chat, 16:31:10). Handoffs/ownership: ticket assigned to payments-sre group, assigned_to Ravi from 16:20:40 (ticket); no reassignment recorded; Jun became IC at 16:24:35 and resolved the ticket. Waits: treasury-ops approval from request (sent by 16:31:45; Mei 16:33:20 "waiting on their reply") until approval 17:32:15 (chat); storage provider ticket opened 16:49 with no provider response recorded. Recent changes: no deploy to payments-api ("nothing shipped to payments-api in days", chat, 16:21:55). Related incidents: none mentioned except problem PRB0040004. Tom noted recon-batch is not until 02:00 (chat, 16:29:10).

## What happened, in order
- 16:17 storage latency 2 ms per Ravi (chat, 16:27).
- 16:19:00 latency 46 ms medium; episode created (monitoring).
- 16:20:00 connections 95%; pool-monitor alert (monitoring).
- 16:20:10 ticket created; 16:20:25 PagerDuty triggered; 16:20:27 Ravi notified; 16:20:28 channel created.
- 16:20:30 pool 97%, error rate 6.4% (monitoring).
- 16:20:40 Ravi acknowledged, ticket In Progress, assigned to Ravi (PagerDuty integration).
- 16:21:10 Ravi: error rate 8%, pool nearly full (chat).
- 16:21:30 Mei asked about recent deploy; 16:21:55 Ravi: none.
- 16:22:00 latency 121 ms high (monitoring). 16:22:15 Mei: connection open rate looks flat; 16:22:40 Ravi agreed, conns sitting, queries slow.
- 16:23:20 Tom checking if reporting_job kicked off early.
- 16:24:00 Ravi declared SEV1, priority 1 - Critical. 16:24:35 Jun took IC.
- 16:25:00 latency 183 ms critical (monitoring).
- 16:25:10 Tom: reporting_job idle, last run finished 15:40. 16:25:45 Mei: fraud-scoring volume normal, ruled out; Mei's note also: no deploy shipped (ticket/paging).
- 16:26:10 Ravi: restarting pool would reconnect into same slow queries. 16:26:40 Jun asked about bumping pool size; 16:26:55 Mei: wouldn't help, db is the bottleneck.
- 16:27:25 Ravi: latency over 180ms, was 2ms at 16:17, cpu fine; 16:28:40 Jun "ok noted".
- 16:29:10 Tom: recon-batch not until 02:00. 16:29:40 Mei: killing long queries wouldn't help, they'd retry.
- 16:31:10 Priya: no failover until treasury ops says so, could strand in-flight settlements. 16:31:45 Ravi holding failover; request sent (ticket note). 16:33:20 Mei: waiting on reply.
- 16:38:00 Jun: errors steady at 8%.
- 16:45:30 Tom: latency about 190ms.
- 16:49:00 Ravi opened ticket with storage provider.
- 16:50:00 dba on-call requested; 16:53:20 Dana accepted. 16:55:00 Dana: confirm storage latency on payments-db; standby in sync, lag under 1s.
- 17:12:00 Mei: still no word from treasury-ops, pinged again.
- 17:32:15 Mei: treasury-ops approved. 17:33:30 Ravi starting failover. 17:34:20 Ravi: failover done, new primary taking writes (ticket note says started and completed 17:34).
- 17:37:30 Tom: connections draining, errors dropping. 17:38:00 error rate 2.1% high, pool 61% normal (monitoring).
- 17:41:00 error rate 0.3% normal (monitoring). 17:41:10 Jun: under 0.5%, calling it recovered; ticket Resolved, PagerDuty resolved; 17:41:40 problem_id PRB0040004 set.
- 2026-06-27 17:41:10 ticket closed by system.

## Decisions and why
- Declare SEV1 (Ravi, 16:24): reason not in the records.
- Jun takes IC (16:24:35): reason not in the records.
- Not restarting the pool: Ravi, "restarting the payments-api pool would just reconnect into the same slow queries" (chat, 16:26:10).
- Not bumping pool size: Mei, "wouldn't help, db is the bottleneck not the pool" (chat, 16:26:55); Jun suggested it, no decision statement beyond that.
- Not killing long queries: Mei, "they're all just slow, they'd retry straight back in" (chat, 16:29:40).
- Ruling out reporting_job and fraud-scoring: based on Tom's and Mei's checks above.
- Hold failover: Priya, "We're inside the settlement window. No failover until treasury ops says so. A failover now can strand in-flight settlements." (chat, 16:31:10); Ravi agreed, "holding off on any failover" (16:31:45); required treasury-ops approval, which came 17:32:15.
- Open storage provider ticket (Ravi, 16:49): reason not in the records.
- Add dba on-call (Ravi, 16:50): reason not in the records.
- Fail over after approval (Ravi, 17:33:30): reason beyond approval not in the records.
- Call recovered (Jun, 17:41:10): "error rate under 0.5%".

## What was needed
Tools: PagerDuty (ack, priority change, responder request); ServiceNow ticket; Slack channel; ITSI. Specific consoles, commands or queries used for the checks (latency, deploy history, reporting_job status, fraud-scoring volume, standby lag, failover) are not named in the records. Approval needed: treasury-ops approval for failover. Access or permissions: not in the records. Written procedure or runbook: none referred to.

## Cause as stated
No explicit root cause conclusion. Jun stated payments were failing "due to a degraded payments-db primary" (ticket, 16:38). Problem record PRB0040004: "Storage latency degradation on payments-db primary; ticket open with storage provider". The ticket's caused_by field is empty. Underlying cause of the latency not stated.

## How it ended
Failover to the standby completed 17:34:20 (chat; ticket), after which connections drained and errors fell. Monitoring: pool back to normal 17:38, error rate normal 17:41. Start 16:19:00 (episode first event) / ticket opened 16:20:10; end 17:41:10 resolved (ticket, paging); episode last event 17:41:00. Ticket closed 2026-06-27 17:41:10 with close code "Workaround provided"; notes: payments-db connections reached 95% of max_connections with pool at 97% and error rate up to 8%, storage latency rose from 2 ms to over 180 ms; reporting-job and fraud-scoring ruled out, no deploy shipped; after treasury-ops approved the failover, service was failed over to the standby, error rate dropped below 0.5% and was called recovered; storage provider ticket remains open. Linked problem PRB0040004. No change record is linked. Open: storage provider ticket. No other follow-ups or "next time" remarks recorded.

## Anything else notable
- Discrepancies: chat bot showed Priority P3 at 16:20:28 while paging record's final priority is P1 (change at 16:24). Monitoring peak error rate 6.4% vs 8% in chat/ticket (different sources). Close notes say "reporting-job" while chat/notes use "reporting_job". Ticket note says failover "started, completed 17:34" while chat shows start at 17:33:30.
- Monitoring lists 10 events; the mention in the ticket of the approval at 17:34:20 note is logged after chat approval 17:32:15; the approval time is only in chat.
- The wait for treasury-ops lasted roughly from 16:31 to 17:32 (times as recorded; not computed as duration beyond that); who at treasury-ops approved is not recorded.
- No customer-facing communication recorded. Dana's chat message says "confirm storage latency" with no further analysis.