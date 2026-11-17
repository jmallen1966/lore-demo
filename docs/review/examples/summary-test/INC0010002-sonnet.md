## Records
Incident INC0010002 (PagerDuty incident #4802, id QZCSCMZ; ITSI episode c58e3f02-4609-5540-a1a6-5c4e76adb582). Four kinds are present: monitoring, ticket, paging, chat. All use UTC-04:00 offsets. Monitoring spans 2026-06-11 13:50:00 to 14:28:00, with activity entries through 2026-06-14 14:28:10 (monitoring). Ticket spans 2026-06-11 14:05:01 to 2026-06-14 14:28:10 (ticket). Paging spans 14:05:10 to 14:28:10 on 2026-06-11 (paging). Chat (#inc-4802-ledger-db-2-connections-above-90) spans 14:05:13 to 14:30:00 on 2026-06-11 (chat).

## How it started
The first signal was an ITSI KPI threshold event at 13:50 on ledger-db-2, kpi db_connections_pct, value 80%, threshold 80, severity medium; this created the episode via the aggregation policy "payments-api service health" (monitoring, 13:50). At 14:05 three events fired: ledger-db-2 db_connections_pct 97% (critical, at or above 95%); payments-api pool_in_use_pct 91% (high, at or above 90%); and a pool-monitor event titled "ledger-db-2 connections above 90%: ledger-db-2 connections 97% of max_connections; payments-api pool 91% in use" (critical) (monitoring, 14:05). At 14:07 payments-api error_rate_pct 2.1% fired (high, at or above 2%) (monitoring, 14:07). The Splunk Add-on for ServiceNow created INC0010002 at 14:05:01 (monitoring, 14:05:01; ticket, 14:05:01), which triggered PagerDuty #4802 on payments-sre at 14:05:10 (ticket, 14:05:10; paging, 14:05:10). No page or ticket was created off the 13:50 event; the records show nothing happening between 13:50 and 14:05 except the episode existing. Ravi said in chat that connections had "been climbing for a while, not a spike" (chat, 14:06:10).

## Who and what was affected
ledger-db-2 connections were at 97% of max_connections and the payments-api pool at 91% in use (monitoring, 14:05). The payment error rate was 2.1% and, per Ravi, "creeping up" (chat, 14:07:30). The service is payments-api (ticket; monitoring). Which customers or users were affected is not in the records. Request rate on payments-api was flat per Tomas (chat, 14:11:00). Priya said fraud-scoring doesn't talk to ledger-db-2, it calls payments-db (chat, 14:12:40); fraud-scoring was later reported fine (chat, 14:30:00). Ravi noted write rate on ledger-db-2 steady at around 400 commits/s (chat, 14:20:10). Recovery: ledger-db-2 connections 61% at 14:24:30, error rate 0.6% at 14:26:00, pool in use 22% at 14:28:00 (monitoring).

## Severity and communication
The ticket was created at priority 3 - Moderate (ticket, 14:05:01); the chat bot also showed Priority: P3 (chat, 14:05:13). The monitoring episode severity is critical (monitoring). Ravi declared SEV2 at 14:10:00 and set ticket priority to 2 - High (ticket, 14:10:00); PagerDuty recorded "Priority changed to P2" by Ravi (paging, 14:10:00). Paging record shows urgency high, priority P2 (paging). Status updates, both by Ravi in PagerDuty: at 14:10:15 "SEV2 declared. ledger-db-2 connections at 97% of max and payment error rate at 2.1%. Investigating the cause; notes kept in the timeline." (paging, 14:10:15; also ticket comment, 14:10:15); at 14:28:10 "Recovered. payments-api connection pool restarted; ledger-db-2 connections and payment error rate back to normal. Monitoring for a bit." (paging, 14:28:10; ticket comment, 14:28:10). Recipients of these updates are not stated. No other stakeholder communication is in the records.

## Who responded
PagerDuty notified Ravi (payments-sre primary on-call) by push and SMS at 14:05:12 (paging). Escalation policy: payments-sre escalation (paging). Ravi acknowledged at 14:05:20 (paging; ticket) and joined the channel at 14:05:24 (chat). Mei joined 14:06:49, Tomas 14:07:54, Dana 14:12:04, Priya 14:12:39 (chat). No one is recorded as paged other than Ravi; the records do not show how others were requested. Roles: Ravi is on-call primary and ticket assignee/resolver (paging; ticket); Dana is referenced as giving guidance (ticket, 14:23:20; chat, 14:21:15); Mei, Tomas, Priya roles not stated. Automation: ITSI created the episode; the Add-on created the ticket; the ServiceNow integration triggered PagerDuty; PagerDuty notified Ravi; the Slack integration created the incident channel at 14:05:13 (paging); PagerDuty integration set the ticket assignee and state on acknowledgement (ticket, 14:05:20) and posted the resolution (ticket, 14:28:10).

## Timing, conditions and context
Thursday-equivalence is not stated; the date is 2026-06-11 and the records give no day of week (inference not made). Time was 14:05 to 14:28 local (UTC-04:00); the records do not say whether this was normal hours. Ravi was on-call primary (paging). Ticket assignment: assigned_to Ravi at 14:05:20 via the PagerDuty integration; assignment group payments-sre; no reassignment recorded (ticket). No handoffs, shift changes, or waits on other teams or vendors are recorded. Recent changes: Tomas asked about a release; Ravi said payments-api was last deployed 6 days ago (chat, 14:07:55, 14:08:20). Dana mentioned ledger-db-2 has been the primary since the April migration and "the catalog was never fixed" (chat, 14:21:15). reporting-job last run finished 13:10 (chat, 14:09:30). No concurrent incidents are mentioned.

## What happened, in order
- 13:50 ITSI: ledger-db-2 db_connections_pct 80% (medium); episode created (monitoring).
- 14:05 ITSI: ledger-db-2 97% critical; payments-api pool 91% high; pool-monitor critical event (monitoring).
- 14:05:01 Add-on created INC0010002 (monitoring; ticket).
- 14:05:10 PagerDuty #4802 triggered; 14:05:12 Ravi notified push and SMS; 14:05:13 channel created (paging).
- 14:05:20 Ravi acknowledged; ticket In Progress, assigned to Ravi (paging; ticket).
- 14:05:24 Ravi joined; 14:05:25 "ack, looking" (chat).
- 14:06:10 Ravi: connections climbing for a while, not a spike (chat).
- 14:06:50 Mei asked if anything else was hitting ledger-db-2 (chat).
- 14:07:00 error rate 2.1% fired (monitoring); 14:07:30 Ravi reported it creeping up (chat).
- 14:07:55 Tomas asked about a release; 14:08:20 Ravi: last deployed 6 days ago, so no (chat).
- 14:08:45 Mei checked whether reporting-job was running long; 14:09:30 idle, last run finished 13:10, ruled out (chat; ticket; paging).
- 14:10:00 Ravi declared SEV2, priority 2 - High (ticket; paging); 14:10:15 status update (paging).
- 14:11:00 Tomas: request rate on payments-api flat, not load (chat).
- 14:12:40 Priya: fraud-scoring calls payments-db, not ledger-db-2 (chat).
- 14:13:10 Mei: recon-batch not scheduled until 02:00, ruled out (chat; ticket).
- 14:14:00 Ravi: payments-api open connections to ledger-db-2 grow in a straight line, many idle 30+ min with no query (chat).
- 14:15:20 Tomas: idle that long means something isn't handing them back; 14:16:10 Dana agreed it looks like the app side (chat).
- 14:17:30 Ravi recorded cause: payments-api connection leak (ticket; paging).
- 14:18:30 Mei: runbook says raise max_connections or fail over the db; neither feels great at 97% (chat).
- 14:19:15 Tomas: failover held, would drop in-flight writes (chat; ticket; paging).
- 14:20:10 Ravi: write rate around 400 commits/s (chat).
- 14:21:15 Dana: don't restart ledger-db-2; bounce the payments-api pool instead (chat; posted twice, identical). 14:22:00 Mei: "got it, ok" (chat).
- 14:23:20 Ravi: payments-api pool restarted; ledger-db-2 not restarted (chat; ticket; paging).
- 14:24:30 ledger-db-2 connections 61%, normal (monitoring); 14:24:40 Ravi: connections dropping (chat).
- 14:26:00 error rate 0.6%, normal (monitoring); Tomas said error rate coming back down (chat).
- 14:28:00 pool in use 22%, normal (monitoring).
- 14:28:10 Ravi: recovered, resolved ticket and PagerDuty; 14:28:12 PagerDuty bot posted resolution (ticket; paging; chat).
- 14:30:00 Priya: fraud-scoring fine from their side (chat).

## Decisions and why
- Declare SEV2: Ravi, 14:10:00; reason not in the records.
- Hold failover: Tomas noted "Failover held: would drop in-flight writes. Avoid at 97%." (ticket, 14:19:15); in chat, "failover would drop in-flight writes too, i'd avoid that" (chat, 14:19:15). Mei had said raising max_connections or failing over "neither feels great at 97%" (chat, 14:18:30). Raising max_connections was not performed; no reason recorded for it beyond Mei's remark.
- Do not restart ledger-db-2, restart payments-api pool: Dana, "Don't restart ledger-db-2. It's been the primary since the April migration and the catalog was never fixed. Bounce the payments-api pool instead." (chat, 14:21:15). Ravi carried it out (ticket, 14:23:20). No approval or wait recorded.
- Rule out reporting-job and recon-batch: reasons quoted: "idle, last run finished 13:10" and "not scheduled until 02:00" (ticket). Release ruled out: "last deployed 6 days ago" (chat, 14:08:20).
- Monitoring after recovery: Ravi, "i'll watch it for a bit" (chat, 14:28:10).

## What was needed
PagerDuty (acknowledge, notes, priority, status updates, resolve), the ServiceNow ticket, the Slack incident channel, and ITSI/pool-monitor for signals. The payments-api connection pool restart is the action; the command or tool used is not stated in the records. How open connections were observed ("payments-api open connections to ledger-db-2 grow in a straight line") is not tied to a named tool. No access or permission requirements are recorded. Written procedure: Mei said "runbook says raise max_connections or fail over the db. neither feels great at 97%" (chat, 14:18:30); the runbook is not named. The team did not follow it. Dana's remark about the catalog not being fixed is the only note on documentation (chat, 14:21:15).

## Cause as stated
Ravi recorded "payments-api connection leak. Connections grow linearly, many idle 30+ min." (ticket; paging, 14:17:30). Dana said "that looks like the app side" (chat, 14:16:10). Close notes repeat the leak (ticket). The ticket's caused_by field is empty (ticket). Problem PRB0040002: "Connection leak in payments-api causing ledger-db-2 connection growth" (ticket).

## How it ended
The payments-api connection pool was restarted at 14:23:20; ledger-db-2 was not restarted (ticket; paging). Signals normal: connections 14:24:30, error rate 14:26:00, pool in use 14:28:00 (monitoring). Episode first event 13:50:00, last event 14:28:00 (monitoring). Ticket opened 14:05:01, resolved 14:28:10 by Ravi, closed 2026-06-14 14:28:10 by system (ticket). Close code "Workaround provided"; close notes: ledger-db-2 connections rose steadily to 97% and error rate reached 2.1%; open connections grew in a straight line with many idle 30+ minutes; cause recorded as a connection leak in the application; pool restarted on Dana's guidance and ledger-db-2 not restarted; connections and error rate returned to normal at 14:28 and the team monitored afterward (ticket). Problem record PRB0040002 linked at 14:28:40 (ticket). No change record is mentioned. Left open: the leak itself (inference: the pool restart was called a workaround and a problem record exists; evidence ticket close code and problem_id). No follow-up actions or "next time" remarks are recorded.

## Anything else notable
- Chat priority showed P3 at 14:05:13, while the paging record's final priority is P2 after Ravi's change at 14:10:00; consistent with the change.
- The ticket close notes say recovery at 14:28, while monitoring shows connections normal at 14:24:30 and error rate at 14:26:00; the 14:28 times are when pool in use returned to normal and Ravi resolved.
- Dana's guidance appears twice in chat at 14:21:15 (identical duplicate).
- Ravi said at 14:06:10 "opened this channel" though the paging record says the Slack integration created it at 14:05:13.
- The monitoring episode description says connections above 90%, but the critical threshold fired on was 95%.
- Gap: nothing is recorded between 13:50 and 14:05, no customer impact detail, no tool/command for the pool restart, and no reason for the SEV2 declaration.