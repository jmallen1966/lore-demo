## Records
Incident INC0010001 (PagerDuty incident #4801, id QSYD6M5; ITSI episode 755ef02a-2e81-589b-8e49-7d4de0e3d6f8). Four kinds of record are present: monitoring episode, ticket, paging record and chat channel (#inc-4801-payments-api-connection-pool-saturated). Monitoring: 2026-06-03 10:35:00 to 2026-06-06 11:19:30 (episode activity), UTC-04:00 offsets. Ticket: 10:42:10 on 2026-06-03 to 2026-06-06 11:19:30, -04:00. Paging: 10:42:25 to 11:19:30 on 2026-06-03, -04:00. Chat: 10:42:28 to 11:19:32 on 2026-06-03, -04:00.

## How it started
Earlier signal: an ITSI KPI threshold event on payments-db, db_connections_pct ("Database connections (% of max_connections)"), value 84%, threshold 80, severity medium; the episode was created by aggregation policy "payments-api service health" (monitoring, 10:35:00). At 10:40:00 payments-db db_connections_pct reached 96%, threshold 95, critical (monitoring, 10:40:00). At 10:42:00 payments-api pool_in_use_pct ("Connection pool in use") fired at 96%, threshold 95, critical (monitoring, 10:42:00). At the same time pool-monitor reported "payments-api connection pool saturated: payments-api pool 96% in use; payments-db connections 94% of max_connections", critical (monitoring, 10:42:00). At 10:42:30 payments-api error_rate_pct was 1.2%, threshold 1, medium (monitoring, 10:42:30). The Splunk Add-on for ServiceNow created INC0010001 at 10:42:10 (monitoring, 10:42:10; ticket, 10:42:10). The ticket triggered PagerDuty incident #4801 on payments-sre at 10:42:25 via the ServiceNow integration (paging, 10:42:25; ticket, 10:42:25). PagerDuty notified Ravi (payments-sre primary on-call) by push and SMS at 10:42:27 (paging, 10:42:27). Slack channel was created at 10:42:28 (paging, 10:42:28).

## Who and what was affected
payments-api connection pool saturated, with payments-db connections near max_connections (monitoring, 10:42:00). Ravi reported error rate up and timeouts getting a connection from the pool (chat, 10:43:30). Payment error rate was 1.2% (monitoring, 10:42:30; ticket comment, 10:48:30). Dana said merchants were reporting failed checkouts, "a few dozen tickets so far" (chat, 10:48:30). Improvement: payments-db connections fell from 10:59:40 (chat, 10:59:40); pool 70% at 11:00:30 (chat, 11:00:30); under 50% at 11:02:10 (chat, 11:02:10); Dana said checkout tickets were slowing down (chat, 11:03:30); error rate 0.1% and pool 38% at 11:04:00 (monitoring, 11:04:00). Traffic was described by Priya as flat, not a load spike (chat, 10:45:20). Tomas said db disk latency was fine, 2-3 ms, and replication looked clean (chat, 10:52:40).

## Severity and communication
Monitoring severity was critical (monitoring, 10:40:00 and 10:42:00). The ticket was created at priority 3 - Moderate (ticket, 10:42:10); the PagerDuty chat trigger message shows Priority: P3 (chat, 10:42:28). Ravi declared SEV2 and set priority to 2 - High at 10:47:00 (ticket work note, 10:47:00; ticket activity, 10:47:00); PagerDuty recorded priority changed to P2 by Ravi (paging, 10:47:00). Status updates by Ravi: 10:48:30, "Payments-api connection pool saturated; payment errors at 1.2% and merchants report failed checkouts. Investigating the database connection load; causes being ruled out." (ticket comment and paging, 10:48:30). 11:06:00: "Idle database sessions from reporting-job were ended. Connection pool and error rate are back to normal. Monitoring before closing the incident." (ticket comment and paging, 11:06:00). No other stakeholder communications are in the records; the recipients of the status updates are not stated.

## Who responded
Ravi, payments-sre primary on-call, was paged by push and SMS at 10:42:27 (paging, 10:42:27); the ticket's assignment group was payments-sre. He joined chat at 10:42:39 (chat) and acknowledged in PagerDuty at 10:43:00 (paging, 10:43:00); the ticket was assigned to Ravi at 10:43:00 (ticket activity, 10:43:00). Priya joined at 10:44:09 (chat); role not stated. Dana joined at 10:48:29 (chat); role not stated (she relayed merchant tickets). Tomas joined at 10:52:39 (chat); role not stated. Ravi requested responders: "database engineering on-call added" at 10:53:00 (paging, 10:53:00); Marco (database engineering) accepted at 10:53:00 (paging, 10:53:00) and joined chat at 10:53:09. Automation: ITSI created the episode; the Splunk Add-on for ServiceNow created the ticket; the ServiceNow and PagerDuty integrations triggered the page, created the Slack channel, and synced state/assignment; a system step closed the ticket on 2026-06-06 (ticket activity). Ravi resolved the incident (paging, 11:19:30).

## Timing, conditions and context
The incident began Wednesday-or-other weekday not stated; the date is 2026-06-03 and the day of week is not stated in the records. Time of day was about 10:35 to 11:19 -04:00. Whether this was within normal hours is not stated in the records. No handoffs, shift changes or ownership transfers are recorded; the ticket was assigned to Ravi at 10:43:00 and no reassignment is recorded. Database engineering was added as a responder at 10:53:00. No waits on other teams or vendors are recorded. Recent changes: last payments-api deploy was 6 days ago (ticket work note, 10:46:30; chat, 10:46:30). Marco said "Last time that tipped the database over" regarding raising the pool (chat, 10:57:30); details of that earlier event are not in the records. No concurrent incidents are mentioned.

## What happened, in order
- 10:35:00 ITSI: episode created; payments-db db_connections_pct 84% (medium, threshold 80) (monitoring).
- 10:40:00 payments-db db_connections_pct 96% (critical, threshold 95) (monitoring).
- 10:42:00 payments-api pool_in_use_pct 96% (critical); pool-monitor saturation event (monitoring).
- 10:42:10 Add-on created INC0010001, state New, priority 3 - Moderate (ticket).
- 10:42:25 PagerDuty #4801 triggered; 10:42:27 Ravi notified by push and SMS; 10:42:28 channel created (paging).
- 10:42:30 payments-api error_rate_pct 1.2% (medium, threshold 1) (monitoring).
- 10:42:39-10:42:40 Ravi joined: "ack, looking" (chat).
- 10:43:00 Ravi acknowledged; ticket assigned to Ravi, state In Progress (paging; ticket).
- 10:43:30 Ravi: error rate up, timeouts getting a connection from the pool (chat).
- 10:44:10 Priya joined, asked about recent deploys (chat). 10:44:50 Ravi: checking deploys now (chat).
- 10:45:20 Priya: traffic looks flat, not a load spike (chat).
- 10:46:30 Ravi: last payments-api deploy 6 days ago; deploy ruled out (chat; ticket; paging).
- 10:47:00 Ravi declared SEV2, priority 2 - High (ticket).
- 10:48:30 Ravi posted status update; Dana reported merchants' failed checkouts, a few dozen tickets (chat; ticket).
- 10:49:10 Priya asked if fraud-scoring was hammering the db (chat). 10:50:30 Ravi: fraud-scoring volume normal, ruled out; also recon-batch ruled out (it "only runs at 02:00", prompted by Priya at 10:51:20, answered 10:51:50) (chat; ticket).
- 10:52:40 Tomas: db disk latency fine, 2-3 ms; replication clean (chat).
- 10:53:00 Ravi requested database engineering on-call; Marco accepted (paging). 10:53:10 Marco: reading the session list on payments-db (chat).
- 10:55:00 Priya asked about restarting payments-api pods; 10:55:40 Ravi declined, holding (chat; ticket).
- 10:57:30 Marco: cause idle sessions from reporting-job; do not raise pool; end the reporting job's idle sessions (chat; ticket).
- 10:58:20 Tomas: "ok on it" (chat). 10:59:00 Tomas ended idle reporting-job sessions on payments-db; connections falling (ticket work note; paging).
- 10:59:40 payments-db db_connections_pct 71%, back to normal (monitoring); Ravi: connections dropping (chat).
- 11:00:30 Priya: pool down to 70% (chat). 11:02:10 Tomas: pool under 50% (chat).
- 11:03:30 Dana: checkout tickets slowing down (chat).
- 11:04:00 error rate 0.1% and pool 38%, both back to normal (monitoring).
- 11:06:00 Ravi: error rate at baseline, will watch; status update sent (chat; ticket).
- 11:12:00 Marco: will follow up with reporting owners tomorrow (chat).
- 11:19:30 Ravi: "stable for 15 min, closing out"; ticket Resolved with close code Workaround provided; PagerDuty resolved (chat; ticket; paging). 11:20:00 problem PRB0040001 linked (ticket activity).
- 2026-06-06 11:19:30 ticket Closed by system (ticket).

## Decisions and why
- Rule out deploy: Ravi; reason "last payments-api deploy was 6 days ago. so not that" (chat, 10:46:30).
- Declare SEV2 and set priority 2 - High: Ravi; reason not in the records (ticket, 10:47:00).
- Rule out fraud-scoring: Ravi; "fraud-scoring volume is normal, ruling it out" (chat, 10:50:30).
- Rule out recon-batch: Ravi; "that only runs at 02:00, not it" (chat, 10:51:50).
- Request database engineering on-call: Ravi; reason not in the records (paging, 10:53:00).
- Not restart payments-api pods: Ravi; "they'd just reconnect into the same full db. holding off" (chat, 10:55:40).
- Not raise the pool: Marco; "Last time that tipped the database over" (chat, 10:57:30).
- End the reporting job's idle sessions: Marco decided; Tomas carried it out; reason recorded as the cause: "idle sessions from reporting-job" (ticket, 10:57:30). No approval or wait is recorded.
- Wait before closing: Ravi; "we'll watch it for a while" (chat, 11:06:00); closed when "stable for 15 min" (chat, 11:19:30).
- Follow up with reporting owners next day: Marco; reason not in the records (chat, 11:12:00).

## What was needed
Tools and commands are mostly unnamed. Recorded: Marco "reading the session list on payments-db" (chat, 10:53:10); Tomas ended idle reporting-job sessions on payments-db; the exact command or console is not in the records. Monitoring was ITSI KPIs (db_connections_pct, pool_in_use_pct, error_rate_pct). Checks of deploys, fraud-scoring volume and recon-batch schedule: tool not stated. PagerDuty and Slack were used for paging and chat; ServiceNow for the ticket. No access, permissions or approvals are mentioned. No written procedure or runbook is referred to.

## Cause as stated
Marco stated "Cause: idle sessions from reporting-job" (ticket work note, 10:57:30; chat 10:57:30 said to end the reporting job's idle sessions). Ticket close notes (Ravi resolved the ticket) say idle sessions left by reporting-job were ended on payments-db. The ticket's caused_by field is empty (ticket). Why the job left idle sessions is not in the records.

## How it ended
Idle reporting-job sessions on payments-db were ended (ticket, 10:59:00); connections fell, pool usage dropped below 50% and error rate returned to baseline (ticket close notes). Signals returned to normal: payments-db connections 71% at 10:59:40; error rate 0.1% and pool 38% at 11:04:00 (monitoring). Monitoring episode first event 10:35:00, last event 11:04:00; ticket opened 10:42:10, resolved 11:19:30 by Ravi; PagerDuty created 10:42:25, resolved 11:19:30; ticket closed 2026-06-06 11:19:30 (system). Close code: "Workaround provided". Close notes: "payments-api pool reached 96% in use with payments-db connections near max_connections, causing timeouts acquiring connections, a payment error rate of 1.2% and merchant reports of failed checkouts. Idle sessions left by reporting-job were ended on payments-db; connections fell, pool usage dropped below 50% and the error rate returned to baseline. Marco will follow up with the reporting owners about the job the next day." Linked problem record PRB0040001: "Follow up with reporting owners on reporting-job leaving idle sessions on payments-db". No linked change records. Open: the follow-up with reporting owners; no other open items recorded. No "next time" remarks other than Marco's "Don't raise the pool" warning (chat, 10:57:30).

## Anything else notable
Discrepancies: the chat trigger message shows Priority: P3 while the ticket was created at 3 - Moderate and later raised to P2 (consistent with timing, chat 10:42:28). The paging record shows priority P2 and urgency high. The ticket's description gives First event 10:42:00 while the monitoring episode's first event is 10:35:00. The pool-monitor event states payments-db connections 94% of max_connections, while the KPI showed 96% at 10:40:00 and no KPI value of 94% is recorded. The chat says 11:19:30 "stable for 15 min" while the error rate returned to normal at 11:04:00 (about 15 minutes, as stated by Ravi). Ravi's comment says the ticket and PagerDuty resolution times are identical (11:19:30). Monitoring shows status Resolved at 11:19:30 via ServiceNow sync. The ticket work note says Tomas ended the sessions at 10:59:00, while the chat shows Tomas saying "ok on it" at 10:58:20 and does not carry his own completion message. Priya, Dana and Tomas have no stated roles. Ticket activity shows PagerDuty integration set state to In Progress at 10:43:00.