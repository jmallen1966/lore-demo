## The group
The kind of problem: connection saturation on the payments stack. In each incident the payments-api connection pool and a database connection count crossed thresholds, and a ServiceNow ticket, a PagerDuty incident and a Slack channel were created automatically. Incidents covered: INC0010001, INC0010002, INC0010003, INC0010004.
Time span: 2026-06-03 (INC0010001, monitoring 10:35:00 to 11:19:30), 2026-06-11 (INC0010002, monitoring 13:50:00 to 14:28:00), 2026-06-18 (INC0010003, monitoring 02:01:00 to 02:18:30), 2026-06-24 (INC0010004, monitoring 16:19:00 to 17:41:00). Tickets were closed by the system on 2026-06-06, 2026-06-14, 2026-06-21 and 2026-06-27 respectively. All offsets are UTC-04:00.
Records available: all four incidents had a monitoring episode (ITSI), a ticket, a paging record (PagerDuty) and a chat channel (INC0010001 #inc-4801-payments-api-connection-pool-saturated; INC0010002 #inc-4802-ledger-db-2-connections-above-90; INC0010003 #inc-4803-payments-api-connection-pool-saturated; INC0010004 #inc-4804-payments-db-connections-above-90). PagerDuty numbers: #4801, #4802, #4803, #4804.

## How these incidents start
All four started with an ITSI KPI threshold event that created the episode via aggregation policy "payments-api service health". The Splunk Add-on for ServiceNow then created the ticket, the ticket triggered PagerDuty on payments-sre via the ServiceNow integration, and Ravi (payments-sre primary on-call) was notified by push and SMS.
- INC0010001: first signal payments-db db_connections_pct 84%, threshold 80, medium (monitoring, 10:35:00); then 96% critical at 10:40:00; pool_in_use_pct 96% and pool-monitor "payments-api connection pool saturated" at 10:42:00; ticket 10:42:10; PagerDuty 10:42:25; Ravi notified 10:42:27; channel 10:42:28.
- INC0010002: first signal ledger-db-2 db_connections_pct 80%, threshold 80, medium (monitoring, 13:50); nothing recorded happening between 13:50 and 14:05; at 14:05 ledger-db-2 97% critical, payments-api pool 91% high, pool-monitor "ledger-db-2 connections above 90%"; error rate 2.1% at 14:07; ticket 14:05:01; PagerDuty 14:05:10; Ravi notified 14:05:12. Ravi said connections had "been climbing for a while, not a spike" (chat, 14:06:10).
- INC0010003: first signal payments-db db_connections_pct 91%, threshold 90, high (monitoring, 02:01:00); payments-api pool 92% at 02:01:10; pool-monitor 02:03:00; ticket 02:03:10; PagerDuty 02:03:25; Ravi notified 02:03:27. Connections jumped from 45% to 91% at 02:01 (chat, 02:07:50).
- INC0010004: first signal payments-db storage_latency_ms 46 ms, medium (monitoring, 16:19:00); db_connections_pct 95% critical and pool-monitor alert at 16:20:00; pool 97% and error rate 6.4% at 16:20:30; ticket 16:20:10; PagerDuty 16:20:25; Ravi notified 16:20:27. Ravi said latency "was 2ms at 16:17" (chat, 16:27). The first signal here was storage latency, not connections.

## Who and what is affected
- INC0010001: payments-api pool saturated, payments-db connections near max; error rate 1.2% (monitoring, 10:42:30); timeouts getting a connection (Ravi, chat, 10:43:30); merchants reporting failed checkouts, "a few dozen tickets so far" (Dana, chat, 10:48:30). Traffic flat (Priya, chat, 10:45:20).
- INC0010002: ledger-db-2 connections 97% and pool 91% (monitoring, 14:05); error rate 2.1%, "creeping up" (Ravi, chat, 14:07:30). Which customers or users were affected is not in the summaries. Request rate flat (Tomas, chat, 14:11:00).
- INC0010003: pool 92% and payments-db connections 91% (monitoring, 02:01:10); error rate 0.1% with "volume is tiny right now" (chat, 02:04:25). No user or customer impact is stated.
- INC0010004: payments through payments-api failing, payments-db primary degraded; connections 95%, pool 97%, error rate 6.4% (monitoring, 16:20:30); error rate 8% (Ravi, chat, 16:21:10; Jun, ticket and chat, 16:38); latency about 190ms (chat, 16:45:30). Who specifically was affected is not stated beyond "payments".

## Severity and communication
Severity set or changed:
- Raised to SEV2 and priority 2 - High by Ravi: INC0010001 (ticket work note, 10:47:00; paging, 10:47:00) and INC0010002 (ticket, 14:10:00; paging, 14:10:00). Reason not in the summaries for either.
- Raised to SEV1 and priority 1 - Critical by Ravi: INC0010004 (ticket, 16:24; paging, 16:24:00). Reason not in the summaries.
- No change: INC0010003 stayed at 3 - Moderate / P3, urgency low (ticket, 02:03:10; paging); no incident declared. Ravi's note: "Decision per Lena: monitor only, no incident declared; revisit if still firing after 20 min." (ticket, 02:09:00).
- All four tickets were created at priority 3 - Moderate; the chat bot showed P3 in INC0010001 (chat, 10:42:28), INC0010002 (chat, 14:05:13) and INC0010004 (chat, 16:20:28).
Update patterns:
- INC0010001: two updates by Ravi, 10:48:30 and 11:06:00 ("Idle database sessions from reporting-job were ended... Monitoring before closing the incident.") (ticket comment and paging). Recipients not stated.
- INC0010002: two updates by Ravi, 14:10:15 and 14:28:10 (paging; ticket comment). Recipients not stated.
- INC0010003: no stakeholder updates; ticket comments empty (ticket). Lena's closing message "thanks both, closing out" (chat, 02:18:30).
- INC0010004: two updates by Jun, 16:38 ("Failover is on hold pending treasury-ops approval; errors are steady, no worse.") and 17:41:10 (ticket; paging). Recipients not stated; no customer-facing communication recorded.

## Who responds
- INC0010001: Ravi paged 10:42:27, acknowledged 10:43:00, joined chat 10:42:39. Priya joined 10:44:09, Dana 10:48:29, Tomas 10:52:39 (roles not stated; Dana relayed merchant tickets). Ravi requested database engineering on-call, "database engineering on-call added" (paging, 10:53:00); Marco accepted at 10:53:00 and joined chat 10:53:09.
- INC0010002: Ravi paged 14:05:12, acknowledged 14:05:20, joined 14:05:24. Mei joined 14:06:49, Tomas 14:07:54, Dana 14:12:04, Priya 14:12:39 (chat). No one other than Ravi is recorded as paged; how others were requested is not recorded. Dana gave guidance (chat, 14:21:15).
- INC0010003: Ravi paged 02:03:27, acknowledged 02:03:30. Mei joined 02:04:49 and Lena 02:07:34 ("just got on, catching up"); no page to either is recorded and roles are not stated. Lena gave the monitor-only direction and resolved the ticket and PagerDuty incident. Nobody was recorded as requested or added.
- INC0010004: Ravi paged 16:20:27, acknowledged 16:20:40. Mei joined 16:21:29, Tom 16:23:19, Jun 16:24:34 ("taking IC", chat, 16:24:35), Priya 16:31:09, Dana 16:53:19. Ravi requested "dba on-call added" at 16:50:00; Dana (dba) accepted 16:53:20.
A responder was explicitly added by request in INC0010001 (database engineering) and INC0010004 (dba). An incident commander was named only in INC0010004 (Jun).

## Timing, conditions and context
- INC0010001: 2026-06-03, about 10:35 to 11:19 -04:00; normal hours and day of week not stated. Last payments-api deploy 6 days ago (ticket work note and chat, 10:46:30). Marco: "Last time that tipped the database over" about raising the pool (chat, 10:57:30); details not in the summaries. No handoffs, waits on other teams, or concurrent incidents recorded.
- INC0010002: 2026-06-11, 14:05 to 14:28; normal hours not stated. Last deploy 6 days ago (chat, 14:07:55, 14:08:20). reporting-job last run finished 13:10 (chat, 14:09:30). Dana: ledger-db-2 has been the primary since the April migration and "the catalog was never fixed" (chat, 14:21:15). No handoffs or waits recorded.
- INC0010003: 2026-06-18 starting 02:01 local, the middle of the night; the records do not label it in or out of normal hours, though Lena called it "the 2am recon batch" (chat, 02:08:40). recon-batch started at 02:00:05 (chat, 02:08:10). No deploys in the last 12h per the deploy log (chat, 02:05:10). No handoffs or waits recorded.
- INC0010004: 2026-06-24, 16:19 to 17:41; normal hours not stated. Priya: "We're inside the settlement window" (chat, 16:31:10). "nothing shipped to payments-api in days" (chat, 16:21:55). Wait on treasury-ops approval from request (sent by 16:31:45; Mei 16:33:20 "waiting on their reply") until approval 17:32:15 (chat). Storage provider ticket opened 16:49 with no provider response recorded. Jun became IC at 16:24:35. Recon-batch not until 02:00 (Tom, chat, 16:29:10). Related: problem PRB0040004.

## What happens, in order
The sequences differ; each is listed by incident.
- INC0010001: acknowledged (10:43:00); checked deploy, last 6 days ago, ruled out (10:46:30); declared SEV2 (10:47:00); status update (10:48:30); ruled out fraud-scoring (10:50:30) and recon-batch (10:51:50); disk latency and replication fine (10:52:40); requested database engineering (10:53:00); declined pod restart (10:55:40); Marco identified idle sessions from reporting-job and said not to raise the pool (10:57:30); Tomas ended the idle sessions (10:59:00); signals recovered (10:59:40 to 11:04:00); status update (11:06:00); waited; resolved 11:19:30 ("stable for 15 min, closing out").
- INC0010002: acknowledged (14:05:20); noted climbing connections (14:06:10); ruled out deploy (14:08:20) and reporting-job (14:09:30); declared SEV2 (14:10:00); status update (14:10:15); ruled out load (14:11:00), fraud-scoring (14:12:40) and recon-batch (14:13:10); observed open connections growing linearly with idle 30+ min (14:14:00); recorded connection leak (14:17:30); runbook options of raising max_connections or failover discussed (14:18:30); failover held (14:19:15); Dana said bounce the payments-api pool, not ledger-db-2 (14:21:15); pool restarted (14:23:20); recovery 14:24:30 to 14:28:00; resolved 14:28:10.
- INC0010003: acknowledged (02:03:30); checked error rate (02:04:25), deploys (02:05:10), storage latency (02:06:05), fraud-scoring (02:06:50) and reporting-job (02:07:15); matched jump to recon-batch start (02:08:10); Lena directed to leave it unless still firing after 20 minutes (02:08:40); noted in ticket (02:09:00); held; cause recorded (02:12:20); connections dropped 02:14:00, pool 71% at 02:16:00; recon-batch finished (02:17:00); resolved 02:18:30. No action taken, no incident declared.
- INC0010004: acknowledged (16:20:40); checked deploys, none (16:21:55); connection open rate flat (16:22:15); declared SEV1 (16:24:00); Jun took IC (16:24:35); ruled out reporting_job (16:25:10) and fraud-scoring (16:25:45); rejected pool restart (16:26:10), pool bump (16:26:55) and killing queries (16:29:40); failover held pending treasury-ops (16:31:10); request sent (16:31:45); status update (16:38); storage provider ticket (16:49:00); dba requested (16:50:00); waited, pinged again (17:12:00); approval (17:32:15); failover started (17:33:30), done (17:34:20); recovery (17:37:30 to 17:41:00); resolved 17:41:10.
Where they diverge: after ruling out deploys and other jobs, INC0010001 found idle sessions via database engineering and ended them; INC0010002 found a leak and restarted the pool; INC0010003 matched the scheduled batch and took no action; INC0010004 faced slow storage, held failover for approval and failed over. Within the circumstances recorded: the pool restart was acceptable in INC0010002 but was declined in INC0010001 ("they'd just reconnect into the same full db") and INC0010004 ("reconnect into the same slow queries").
Most common: no single full sequence was shared. The most common elements were acknowledging, ruling out a deploy or other jobs, and declaring a severity (INC0010001, INC0010002, INC0010004); deploy checked in all four (INC0010001, INC0010002, INC0010003, INC0010004).

## Decisions and why
Recurring:
- Rule out a deploy: INC0010001 "last payments-api deploy was 6 days ago. so not that" (chat, 10:46:30); INC0010002 "last deployed 6 days ago" (chat, 14:08:20); INC0010003 no deploys in last 12h per deploy log (chat, 02:05:10); INC0010004 "nothing shipped to payments-api in days" (chat, 16:21:55).
- Rule out fraud-scoring: INC0010001 "fraud-scoring volume is normal, ruling it out" (chat, 10:50:30); INC0010002 "fraud-scoring doesn't talk to ledger-db-2" (chat, 14:12:40); INC0010003 "connections flat, not it" (chat, 02:06:50); INC0010004 volume normal (Mei, chat, 16:25:45).
- Rule out recon-batch or reporting-job: INC0010001 "that only runs at 02:00, not it" (chat, 10:51:50); INC0010002 "idle, last run finished 13:10" and "not scheduled until 02:00"; INC0010004 reporting_job idle, last run finished 15:40 (chat, 16:25:10), recon-batch not until 02:00 (chat, 16:29:10). In INC0010003 reporting-job was quiet (chat, 02:07:15) but recon-batch was accepted as the cause.
- Not restart payments-api pods or pool: INC0010001 (Ravi, chat, 10:55:40); INC0010004 (Ravi, chat, 16:26:10). Restarted in INC0010002 on Dana's guidance (chat, 14:21:15).
- Not raise or bump the pool: INC0010001 Marco "Last time that tipped the database over" (chat, 10:57:30); INC0010004 Mei "wouldn't help, db is the bottleneck not the pool" (chat, 16:26:55). INC0010002 raising max_connections not performed, no reason beyond Mei's "neither feels great at 97%" (chat, 14:18:30).
- Hold or avoid failover: INC0010002 "failover would drop in-flight writes too, i'd avoid that" (chat, 14:19:15); INC0010004 Priya "No failover until treasury ops says so" (chat, 16:31:10), approval respected, failover only at 17:33:30 after approval 17:32:15.
- Declare severity: reasons not in the summaries for INC0010001, INC0010002 and INC0010004.
Single:
- INC0010001: end idle reporting-job sessions (Marco decided, Tomas carried out; no approval or wait recorded); wait before closing "we'll watch it for a while" (chat, 11:06:00); follow up with reporting owners next day (reason not in the summaries).
- INC0010002: do not restart ledger-db-2 (Dana, chat, 14:21:15); "i'll watch it for a bit" (chat, 14:28:10).
- INC0010003: monitor only (Lena, "It's the 2am recon batch. Leave it unless it's still firing after 20 minutes.", chat, 02:08:40); record cause as batch (Mei, "recording it against the batch", chat, 02:12:20). Close code "No resolution provided": reason not in the summaries. The 20-minute condition was not reached; the alert cleared at 02:16.
- INC0010004: not killing long queries (Mei, "they'd retry straight back in", chat, 16:29:40); open storage provider ticket and add dba (Ravi, reasons not in the summaries); Jun takes IC (reason not in the summaries); call recovered "error rate under 0.5%" (Jun, 17:41:10).
No approval or wait was recorded in INC0010001, INC0010002 or INC0010003 other than the 20-minute revisit condition in INC0010003. No incident went ahead without a recorded approval.

## What is needed
- All four: PagerDuty, Slack channel, ServiceNow ticket, ITSI KPIs (db_connections_pct, pool_in_use_pct, error_rate_pct) and pool-monitor.
- INC0010001: Marco "reading the session list on payments-db" (chat, 10:53:10); the command or console used by Tomas to end sessions is not in the summaries. No access or approvals mentioned. No written procedure.
- INC0010002: pool restart tool or command not stated; how open connections were observed not tied to a tool. Written procedure: Mei "runbook says raise max_connections or fail over the db. neither feels great at 97%" (chat, 14:18:30); runbook not named; the team did not follow it.
- INC0010003: the deploy log (chat, 02:05:10); dashboards or commands for other checks not in the summaries. No procedure referred to.
- INC0010004: treasury-ops approval for failover; consoles or commands for checks and failover not named; access not in the summaries; no runbook referred to. A storage provider ticket was opened.

## Causes as stated
- INC0010001: Marco, "Cause: idle sessions from reporting-job" (ticket work note, 10:57:30). Why the job left idle sessions is not in the summaries; caused_by empty.
- INC0010002: Ravi, "payments-api connection leak. Connections grow linearly, many idle 30+ min." (ticket; paging, 14:17:30); Dana, "that looks like the app side" (chat, 14:16:10). Problem PRB0040002.
- INC0010003: Lena, "It's the 2am recon batch" (chat, 02:08:40); Mei recorded "batch job load" (ticket and chat, 02:12:20).
- INC0010004: no explicit root cause. Jun: "due to a degraded payments-db primary" (ticket, 16:38). PRB0040004: "Storage latency degradation on payments-db primary; ticket open with storage provider". Underlying cause of latency not stated.

## How they end
- INC0010001: idle reporting-job sessions ended (ticket, 10:59:00); fix. Episode 10:35:00 to last event 11:04:00; ticket opened 10:42:10, resolved 11:19:30 by Ravi, closed 2026-06-06 11:19:30 by system; close code "Workaround provided". Open: follow-up with reporting owners; problem PRB0040001 linked (11:20:00). Lesson: Marco's "Don't raise the pool" (chat, 10:57:30).
- INC0010002: payments-api pool restarted 14:23:20; ledger-db-2 not restarted; fix. Episode 13:50:00 to 14:28:00; ticket opened 14:05:01, resolved 14:28:10 by Ravi, closed 2026-06-14 14:28:10 by system; close code "Workaround provided". PRB0040002 linked 14:28:40. The leak itself left open (inferred from the close code and problem record). No follow-ups or lessons recorded.
- INC0010003: cleared without action; recon-batch finished. Start 02:01:00, end 02:18:30; ticket resolved by Lena 02:18:30, closed 2026-06-21 02:18:30 by system; close code "No resolution provided". No linked problem or change records. Follow-ups or lessons not in the records.
- INC0010004: failover to standby completed 17:34:20; fix. Episode first event 16:19:00, last 17:41:00; ticket opened 16:20:10, resolved 17:41:10; closed 2026-06-27 17:41:10 by system; close code "Workaround provided". PRB0040004 linked 17:41:40. Open: storage provider ticket. No other follow-ups recorded.

## Open questions
- INC0010001, INC0010002, INC0010004: why was SEV2 or SEV1 declared at those moments (10:47:00, 14:10:00, 16:24) and what rule decided between them?
- INC0010003: why was no incident declared while a PagerDuty incident and channel existed, and who is Lena and what authority did she have? Why was the close code "No resolution provided"?
- INC0010002: what exactly was done to restart the pool, and what is the runbook Mei cited? Why was Ravi's "opened this channel" said when the integration created it? How were others requested to join?
- INC0010001: how were sessions ended, and what happened "last time" when the pool was raised? Why does reporting-job leave idle sessions?
- INC0010004: why did latency degrade, who at treasury-ops approved, why did the approval take until 17:32:15, and why was Jun made IC? What commands were used for the failover?
- Which tools or dashboards were used for the deploy, load, latency and session checks in all four?
- Why was a pool restart right in INC0010002 but wrong in INC0010001 and INC0010004, beyond the circumstances noted?

## Anything else for the writer
- INC0010001: ticket description First event 10:42:00 vs episode first event 10:35:00; pool-monitor said payments-db 94% where the KPI showed 96%; the work note puts Tomas's session ending at 10:59:00 though his chat shows only "ok on it" at 10:58:20.
- INC0010002: Dana's guidance posted twice (chat, 14:21:15); close notes say recovery at 14:28 while connections were normal at 14:24:30 and error rate at 14:26:00; the episode description says above 90% but the critical threshold fired on was 95%.
- INC0010003: Lena's 02:08:40 message posted twice; ticket says alert fired at 02:03 while KPI events were 02:01:00 and 02:01:10; ticket priority 3 - Moderate vs monitoring severity high; the 20-minute revisit (about 02:29, inference) was never reached.
- INC0010004: error rate 6.4% in monitoring vs 8% in chat and ticket; "reporting-job" vs "reporting_job"; ticket note says failover started and completed 17:34 while chat shows start 17:33:30; approval time is only in chat. Dana's message "confirm storage latency" came with no further analysis.