## The group
All four incidents are payments-api connection pool and database connection saturation: payments-api pool_in_use_pct and db_connections_pct crossing thresholds, raised by pool-monitor and ITSI under aggregation policy "payments-api service health".

The incidents covered are:
- INC0010001 (PagerDuty #4801)
- INC0010002 (PagerDuty #4802)
- INC0010003 (PagerDuty #4803)
- INC0010004 (PagerDuty #4804)

Time span: the earliest record is 2026-06-03 10:35:00 (INC0010001, monitoring). The latest is the system closure on 2026-06-27 17:41:10 (INC0010004, ticket). All records use -04:00 offsets.

Records: all four incidents have four kinds of record: monitoring episode (ITSI), ticket (ServiceNow), paging record (PagerDuty) and chat channel (Slack).
- INC0010001: #inc-4801-payments-api-connection-pool-saturated
- INC0010002: #inc-4802-ledger-db-2-connections-above-90
- INC0010003: #inc-4803-payments-api-connection-pool-saturated
- INC0010004: #inc-4804-payments-db-connections-above-90

## How these incidents start
Three distinct starts are recorded.

**Gradual rise in database connections, with an earlier lower-severity event before the critical alert (INC0010001, INC0010002).**
- INC0010001: payments-db db_connections_pct 84%, threshold 80, medium, created the episode (monitoring, 10:35:00). It reached 96%, threshold 95, critical (monitoring, 10:40:00). Then payments-api pool_in_use_pct 96%, threshold 95, critical, and the pool-monitor event "payments-api connection pool saturated: payments-api pool 96% in use; payments-db connections 94% of max_connections" (monitoring, 10:42:00). error_rate_pct 1.2%, threshold 1, medium (monitoring, 10:42:30).
- INC0010002: ledger-db-2 db_connections_pct 80%, threshold 80, medium, created the episode (monitoring, 13:50). At 14:05 three events fired (monitoring, 14:05):
  - ledger-db-2 97% critical (at or above 95%)
  - payments-api pool_in_use_pct 91% high (at or above 90%)
  - pool-monitor "ledger-db-2 connections above 90%: ledger-db-2 connections 97% of max_connections; payments-api pool 91% in use" (critical)
- INC0010002 continued: error_rate_pct 2.1%, high, at or above 2% (monitoring, 14:07). No page or ticket was created off the 13:50 event (INC0010002 summary). Ravi said connections had "been climbing for a while, not a spike" (INC0010002, chat, 14:06:10).

**Sudden jump in connections (INC0010003).**
- payments-db db_connections_pct 91%, threshold 90, high (monitoring, 02:01:00), then pool_in_use_pct 92%, threshold 90, high (monitoring, 02:01:10). pool-monitor raised "payments-api connection pool saturated" (monitoring, 02:03:00).
- Ravi: connections jumped from 45% to 91% at 02:01 (chat, 02:07:50).

**Storage latency first, then connections (INC0010004).**
- payments-db storage_latency_ms 46 ms, medium, at or above 20ms, created the episode (monitoring, 16:19:00).
- db_connections_pct 95%, critical, threshold 95, and pool-monitor "payments-db connections above 90%: payments-db connections 95% of max_connections; payments-api pool 97% in use; payment error rate 6.4%" (monitoring, 16:20).
- pool_in_use_pct 97% and error_rate_pct 6.4%, critical, threshold 5 (monitoring, 16:20:30).
- Latency rose to 121 ms, high, threshold 100 (16:22) and 183 ms, critical, threshold 180 (16:25) (monitoring). Ravi: latency "was 2ms at 16:17" (chat, 16:27).

**Path to the team, the same in all four.** The Splunk Add-on for ServiceNow created the ticket. The ticket triggered PagerDuty on payments-sre via the ServiceNow integration. PagerDuty notified Ravi by push and SMS, and the Slack integration created the channel.
- INC0010001: 10:42:10 / 10:42:25 / 10:42:27 / 10:42:28 (ticket; paging)
- INC0010002: 14:05:01 / 14:05:10 / 14:05:12 / 14:05:13 (ticket; paging)
- INC0010003: 02:03:10 / 02:03:25 / 02:03:27 / 02:03:28 (ticket; paging)
- INC0010004: 16:20:10 / 16:20:25 / 16:20:27 / 16:20:28 (ticket; paging)

## Who and what is affected
**Payment errors with customer-facing reports (INC0010001).**
- Error rate 1.2% (monitoring, 10:42:30).
- Ravi: timeouts getting a connection from the pool (chat, 10:43:30).
- Dana: merchants reporting failed checkouts, "a few dozen tickets so far" (chat, 10:48:30).
- Traffic flat, not a load spike (Priya, chat, 10:45:20).
- Db disk latency 2-3 ms, replication clean (Tomas, chat, 10:52:40).

**Payment errors, no customer impact recorded (INC0010002).**
- ledger-db-2 97% of max_connections and pool 91% (monitoring, 14:05).
- Error rate 2.1% (monitoring, 14:07), "creeping up" (Ravi, chat, 14:07:30).
- Request rate flat (Tomas, chat, 14:11:00).
- Write rate around 400 commits/s (Ravi, chat, 14:20:10).
- Which customers were affected is not in the records.

**No impact on errors (INC0010003).**
- Error rate 0.1%, "volume is tiny right now" (chat, 02:04:25), still 0.1% (chat, 02:10:15).
- No user or customer impact stated. Ticket CI payments-db, category Database (ticket).

**Heavy payment failures from a degraded database primary (INC0010004).**
- Error rate 6.4% (monitoring, 16:20:30); 8% per Ravi (chat, 16:21:10).
- Jun: "Payments are failing at about 8% due to a degraded payments-db primary" (ticket and paging, 16:38).
- Latency about 190ms (Tom, chat, 16:45:30).
- Who specifically was affected is not stated beyond "payments".

**Recovery as recorded.**
- INC0010001: connections 71% (monitoring, 10:59:40); pool 70% (chat, 11:00:30); under 50% (chat, 11:02:10); error rate 0.1% and pool 38% (monitoring, 11:04:00).
- INC0010002: connections 61% (14:24:30); error rate 0.6% (14:26:00); pool 22% (14:28:00) (monitoring).
- INC0010003: connections 74% (02:14:00); pool 71% (02:16:00) (monitoring).
- INC0010004: error rate 2.1% and pool 61% (17:38); error rate 0.3% (17:41) (monitoring).

## Severity and communication
**Created at P3, raised to SEV2 / 2 - High by Ravi (INC0010001, INC0010002).**
- INC0010001: ticket priority 3 - Moderate (ticket, 10:42:10). Raised at 10:47:00 (ticket; paging "priority changed to P2").
- INC0010002: ticket priority 3 - Moderate (ticket, 14:05:01). Raised at 14:10:00 (ticket; paging "Priority changed to P2").
- No reason is recorded in either incident.

**Created at P3, raised to SEV1 / 1 - Critical by Ravi (INC0010004).** Raised at 16:24:00 (ticket; paging). No reason recorded.

**Left at P3, no incident declared (INC0010003).**
- Ticket priority "3 - Moderate"; PagerDuty P3, urgency low (ticket; paging). No change recorded.
- Ravi's note: "Decision per Lena: monitor only, no incident declared; revisit if still firing after 20 min." (ticket, 02:09:00).
- Monitoring severity was high (monitoring).

**Patterns of updates.**
- Two status updates by Ravi in INC0010001:
  - 10:48:30: "Payments-api connection pool saturated; payment errors at 1.2% and merchants report failed checkouts. Investigating the database connection load; causes being ruled out."
  - 11:06:00: "Idle database sessions from reporting-job were ended. Connection pool and error rate are back to normal. Monitoring before closing the incident." (ticket comment and paging)
- Two status updates by Ravi in INC0010002:
  - 14:10:15: "SEV2 declared. ledger-db-2 connections at 97% of max and payment error rate at 2.1%. Investigating the cause; notes kept in the timeline."
  - 14:28:10: "Recovered. payments-api connection pool restarted; ledger-db-2 connections and payment error rate back to normal. Monitoring for a bit." (paging; ticket comment)
- Two status updates by Jun, the IC, in INC0010004:
  - 16:38: "Payments are failing at about 8% due to a degraded payments-db primary. Failover is on hold pending treasury-ops approval; errors are steady, no worse."
  - 17:41:10: "Payments recovered after failover to the standby. Error rate is below 0.5%. Storage provider ticket remains open." (ticket; paging)
- No status updates in INC0010003: ticket comments are empty (ticket). The only closing message was Lena's "thanks both, closing out" (chat, 02:18:30).
- Recipients of the updates are not stated in INC0010001, INC0010002 or INC0010004.

## Who responds
**Paged.** In all four, only Ravi (payments-sre primary on-call) is recorded as paged, by push and SMS.

| Incident | Joined chat | Acknowledged | Citation |
|---|---|---|---|
| INC0010001 | 10:42:39 | 10:43:00 | paging; chat |
| INC0010002 | 14:05:24 | 14:05:20 | paging; chat |
| INC0010003 | 02:03:29 | 02:03:30 | paging; chat |
| INC0010004 | 16:20:39 | 16:20:40 | paging; chat |

In each incident the ticket was assigned to Ravi at acknowledgement via the PagerDuty integration.

**Specialist on-call requested by Ravi (INC0010001, INC0010004).**
- INC0010001: "database engineering on-call added"; Marco (database engineering) accepted (paging, 10:53:00) and joined chat at 10:53:09.
- INC0010004: "dba on-call added" (paging, 16:50:00); Dana (dba) accepted (paging; ticket, 16:53:20) and joined chat at 16:53:19.

**No one requested or added beyond Ravi (INC0010002, INC0010003).**
- INC0010002: Mei 14:06:49, Tomas 14:07:54, Dana 14:12:04 and Priya 14:12:39 joined (chat). The records do not show how they were requested. Dana is referenced as giving guidance (chat, 14:21:15; ticket, 14:23:20).
- INC0010003: Mei joined 02:04:49 and Lena 02:07:34, saying "just got on, catching up" (chat, 02:07:35). No page to either is recorded. Lena gave the monitor-only direction and resolved the incident (chat; ticket; paging, 02:18:30).

**Other joiners, roles not stated.**
- INC0010001: Priya 10:44:09, Dana 10:48:29 (relayed merchant tickets), Tomas 10:52:39 (chat).
- INC0010004: Mei 16:21:29, Tom 16:23:19, Priya 16:31:09 (chat).

**Incident commander.** Only INC0010004 records one: Jun joined at 16:24:34 and said "taking IC" (chat, 16:24:35). Jun resolved the ticket. No IC is recorded in INC0010001, INC0010002 or INC0010003.

**Resolver.**
- Ravi: INC0010001 (11:19:30), INC0010002 (14:28:10)
- Lena: INC0010003 (02:18:30)
- Jun: INC0010004 (17:41:10)

## Timing, conditions and context
**Time of day.**
- Daytime:
  - INC0010001: 10:35 to 11:19 on 2026-06-03; day of week not stated.
  - INC0010002: 13:50 to 14:28 on 2026-06-11; day of week not stated.
  - INC0010004: 16:19 to 17:41 on 2026-06-24; the summary infers Wednesday from the date.
- Night: INC0010003, 02:01 to 02:18:30 on 2026-06-18; the summary infers Thursday and calls it the middle of the night. Lena called it "the 2am recon batch" (chat, 02:08:40).
- No summary states whether its incident was in or outside normal hours.

**Business window.** Only INC0010004: Priya, "We're inside the settlement window" (chat, 16:31:10).

**Handoffs and ownership.**
- No handoffs, shift changes or reassignments are recorded in INC0010001, INC0010002 or INC0010003.
- In INC0010004 there was no ticket reassignment from Ravi, but Jun became IC at 16:24:35 and resolved the ticket.

**Waits on others.**
- INC0010004 only:
  - treasury-ops approval for failover: request sent by 16:31:45; Mei "waiting on their reply" (chat, 16:33:20); Mei "still no word from treasury-ops, pinged again" (chat, 17:12:00); approval at 17:32:15 (chat).
  - A storage provider ticket was opened at 16:49 with no provider response recorded.
- None are recorded in INC0010001, INC0010002 or INC0010003.

**Recent changes.**
- INC0010001: last payments-api deploy 6 days ago (chat; ticket, 10:46:30).
- INC0010002: payments-api last deployed 6 days ago (chat, 14:08:20).
- INC0010003: no deploys in the last 12h per the deploy log (chat, 02:05:10); recon-batch started at 02:00:05 (chat, 02:08:10).
- INC0010004: "nothing shipped to payments-api in days" (chat, 21:55 entry at 16:21:55).

**Earlier events and history.**
- INC0010001: Marco, "Last time that tipped the database over", about raising the pool (chat, 10:57:30). Details are not in the records.
- INC0010002: Dana, ledger-db-2 "has been the primary since the April migration and the catalog was never fixed" (chat, 14:21:15).
- INC0010002: reporting-job last run finished 13:10 (chat, 14:09:30).

**Concurrent incidents.** None are mentioned in any of the four summaries.

## What happened, in order
**Shared opening (all four incidents).** Monitoring events led to an Add-on ticket, a PagerDuty trigger on payments-sre, Ravi notified by push and SMS, and a Slack channel. Ravi acknowledged and was assigned, then a recent deploy was checked and ruled out:
- INC0010001 (chat, 10:46:30)
- INC0010002 (chat, 14:08:20)
- INC0010003 (chat, 02:05:10)
- INC0010004 (chat, 16:21:55)

After this point each incident followed its own sequence.

**INC0010001.**
1. Deploy ruled out (10:46:30).
2. SEV2 declared (10:47:00); status update (10:48:30).
3. fraud-scoring ruled out (10:50:30).
4. recon-batch ruled out, "only runs at 02:00" (10:51:50).
5. Db disk latency and replication fine (Tomas, 10:52:40).
6. Database engineering on-call added (10:53:00); Marco read the session list on payments-db (10:53:10).
7. Restarting payments-api pods proposed by Priya (10:55:00) and declined by Ravi (10:55:40).
8. Marco identified idle sessions from reporting-job and said not to raise the pool (10:57:30).
9. Tomas ended the idle reporting-job sessions (10:59:00).
10. Recovery (10:59:40 to 11:04:00); status update (11:06:00).
11. Watched until "stable for 15 min"; resolved (11:19:30).

**INC0010002.**
1. Release ruled out (14:08:20).
2. reporting-job ruled out, "idle, last run finished 13:10" (14:09:30).
3. SEV2 declared (14:10:00); status update (14:10:15).
4. Load ruled out (14:11:00).
5. fraud-scoring ruled out, it "calls payments-db" (14:12:40).
6. recon-batch ruled out, "not scheduled until 02:00" (14:13:10).
7. Ravi: open connections grow in a straight line, many idle 30+ min (14:14:00).
8. Cause recorded as a connection leak (14:17:30).
9. Mei cited the runbook options, raise max_connections or fail over (14:18:30). Failover held by Tomas (14:19:15).
10. Dana: don't restart ledger-db-2, bounce the pool (14:21:15).
11. Ravi restarted the payments-api pool (14:23:20).
12. Recovery (14:24:30 to 14:28:00); resolved (14:28:10).

**INC0010003.**
1. Error rate checked, 0.1% (02:04:25).
2. Deploys ruled out (02:05:10).
3. Storage latency normal, no replication errors (02:06:05).
4. fraud-scoring connections flat, ruled out (02:06:50).
5. reporting-job quiet, ruled out (02:07:15).
6. Jump matched to recon-batch start at 02:00:05 (02:07:50 to 02:08:25).
7. Lena: leave it unless still firing after 20 minutes (02:08:40). Monitor only, with no action and no severity change.
8. Cause recorded as batch job load (02:12:20).
9. Signals cleared (02:14:00 to 02:16:00); recon-batch finished (02:17:00).
10. Resolved (02:18:30).

**INC0010004.**
1. Deploy ruled out (16:21:55); connection open rate flat (16:22:15).
2. SEV1 declared (16:24:00); Jun took IC (16:24:35).
3. reporting_job idle, last run 15:40 (16:25:10); fraud-scoring ruled out (16:25:45).
4. Pool restart (16:26:10) and pool size bump (16:26:55) rejected.
5. Latency over 180ms, cpu fine (16:27:25).
6. recon-batch ruled out (16:29:10); killing long queries rejected (16:29:40).
7. Failover held pending treasury-ops (16:31:10 to 16:31:45); status update (16:38).
8. Storage provider ticket opened (16:49:00); dba on-call added (16:50:00).
9. Dana: standby in sync, lag under 1s (16:55:00).
10. Waited and re-pinged treasury-ops (17:12:00); approval (17:32:15).
11. Failover (17:33:30 to 17:34:20).
12. Recovery (17:37:30 to 17:41:00); resolved at under 0.5% (17:41:10).

**Where they diverge.**
- The first divergence is the severity decision:
  - Raised to SEV2: INC0010001, INC0010002.
  - Raised to SEV1: INC0010004, with a high error rate (monitoring, 16:20:30).
  - Left at P3 with monitor only: INC0010003, with error rate 0.1% at night during recon-batch.
- The second divergence is what the checks pointed to:
  - Idle sessions from reporting-job (INC0010001)
  - An app-side leak (INC0010002)
  - Scheduled batch load (INC0010003)
  - Storage latency on the primary (INC0010004)
- The third divergence is the action taken:
  - Ending sessions on the database (INC0010001)
  - Restarting the payments-api pool (INC0010002)
  - No action (INC0010003)
  - Failover after an approval wait (INC0010004)
- Pool or pod restart: declined in INC0010001 (10:55:40) and INC0010004 (16:26:10), but performed in INC0010002 (14:23:20).
- Failover: held in INC0010002 (14:19:15) and INC0010004 (16:31:45); performed only in INC0010004 after approval.

**Most common.** Only the shared opening, through ruling out the deploy, was followed by all four incidents (INC0010001, INC0010002, INC0010003, INC0010004). No later sequence was followed by more than one incident.

## Decisions and why
**Recurring decisions.**
- Rule out a deploy (INC0010001, INC0010002, INC0010003, INC0010004):
  - "last payments-api deploy was 6 days ago. so not that" (INC0010001, chat, 10:46:30)
  - "last deployed 6 days ago" (INC0010002, chat, 14:08:20)
  - no deploys in last 12h per deploy log (INC0010003, chat, 02:05:10)
  - "nothing shipped to payments-api in days" (INC0010004, chat, 16:21:55)
- Rule out fraud-scoring (INC0010001, INC0010002, INC0010003, INC0010004):
  - "fraud-scoring volume is normal, ruling it out" (INC0010001, chat, 10:50:30)
  - fraud-scoring calls payments-db, not ledger-db-2 (INC0010002, chat, 14:12:40)
  - connections flat, not it (INC0010003, chat, 02:06:50)
  - fraud-scoring volume normal (INC0010004, chat, 16:25:45)
- Rule out recon-batch on its 02:00 schedule (INC0010001, INC0010002, INC0010004):
  - "that only runs at 02:00, not it" (INC0010001, chat, 10:51:50)
  - "not scheduled until 02:00" (INC0010002, ticket, 14:13:10)
  - recon-batch not until 02:00 (INC0010004, chat, 16:29:10)
  - In INC0010003, recon-batch was instead named as the cause (chat, 02:08:40).
- Rule out reporting-job (INC0010002, INC0010003, INC0010004):
  - "idle, last run finished 13:10" (INC0010002, ticket)
  - reporting-job quiet (INC0010003, chat, 02:07:15)
  - reporting_job idle, last run finished 15:40 (INC0010004, chat, 16:25:10)
  - In INC0010001, reporting-job was instead named as the cause (ticket, 10:57:30).
- Raise severity (INC0010001 SEV2, INC0010002 SEV2, INC0010004 SEV1). No reason recorded in any of the three.
- Do not restart the pool or pods (INC0010001, INC0010004):
  - "they'd just reconnect into the same full db. holding off" (INC0010001, Ravi, chat, 10:55:40)
  - "restarting the payments-api pool would just reconnect into the same slow queries" (INC0010004, Ravi, chat, 16:26:10)
- Do not raise or bump the pool (INC0010001, INC0010004):
  - "Last time that tipped the database over" (INC0010001, Marco, chat, 10:57:30)
  - "wouldn't help, db is the bottleneck not the pool" (INC0010004, Mei, chat, 16:26:55)
- Hold failover (INC0010002, INC0010004):
  - "Failover held: would drop in-flight writes. Avoid at 97%." (INC0010002, Tomas, ticket, 14:19:15)
  - "We're inside the settlement window. No failover until treasury ops says so. A failover now can strand in-flight settlements." (INC0010004, Priya, chat, 16:31:10); Ravi "holding off on any failover" (chat, 16:31:45)
- Watch before closing:
  - INC0010001: "we'll watch it for a while" (Ravi, chat, 11:06:00), then closed when "stable for 15 min" (chat, 11:19:30).
  - INC0010002: "i'll watch it for a bit" (Ravi, chat, 14:28:10). This was said at the same time as resolution.

**Decisions seen once.**
- INC0010001: end the reporting job's idle sessions. Marco decided and Tomas carried it out; cause "idle sessions from reporting-job" (ticket, 10:57:30).
- INC0010001: follow up with reporting owners the next day (Marco, chat, 11:12:00). No reason recorded.
- INC0010001: request database engineering on-call (Ravi, paging, 10:53:00). No reason recorded.
- INC0010002: restart the payments-api pool and not ledger-db-2. Dana: "Don't restart ledger-db-2. It's been the primary since the April migration and the catalog was never fixed. Bounce the payments-api pool instead." (chat, 14:21:15). Carried out by Ravi (ticket, 14:23:20).
- INC0010002: do not follow the runbook's options. Mei: "neither feels great at 97%" (chat, 14:18:30). Raising max_connections was not performed, with no other reason recorded.
- INC0010003: monitor only. Lena: "It's the 2am recon batch. Leave it unless it's still firing after 20 minutes." (chat, 02:08:40); "Decision per Lena" (ticket, 02:09:00).
- INC0010003: record cause as batch job load (Mei, "recording it against the batch", chat, 02:12:20).
- INC0010003: close code "No resolution provided". No reason recorded.
- INC0010004: Jun takes IC (chat, 16:24:35). No reason recorded.
- INC0010004: not killing long queries. Mei: "they're all just slow, they'd retry straight back in" (chat, 16:29:40).
- INC0010004: open a storage provider ticket (Ravi, 16:49) and add dba on-call (Ravi, 16:50). No reasons recorded.
- INC0010004: fail over after approval (Ravi, 17:33:30).
- INC0010004: call recovered at "error rate under 0.5%" (Jun, 17:41:10).

**Approvals and waits.**
- INC0010004: treasury-ops approval for failover was respected; failover started at 17:33:30, after approval at 17:32:15 (chat).
- INC0010003: a 20-minute revisit condition was set (chat, 02:08:40). It was not reached because the alert cleared at 02:16 (INC0010003 summary).
- No incident is recorded as going ahead without a required approval.
- No approval or wait is recorded in INC0010001 or INC0010002.

## What is needed
**Used in all four.**
- ITSI KPIs (db_connections_pct, pool_in_use_pct, error_rate_pct; storage_latency_ms in INC0010004) and pool-monitor
- PagerDuty: acknowledge, priority change, status updates, resolve; responder requests in INC0010001 and INC0010004
- ServiceNow ticket
- Slack channel

**Named in one incident each.**
- INC0010001: Marco "reading the session list on payments-db" (chat, 10:53:10).
- INC0010003: "deploy log" (chat, 02:05:10).
- INC0010004: treasury-ops approval for failover (chat, 16:31:10 to 17:32:15).

**Not named.**
- The commands or consoles for the actions: ending sessions (INC0010001), restarting the pool (INC0010002) and failover (INC0010004).
- The tools behind the checks, in all four incidents.
- Access or permissions: not in the summaries for any incident.

**Written procedure.**
- Only INC0010002 refers to one. Mei: "runbook says raise max_connections or fail over the db. neither feels great at 97%" (chat, 14:18:30). The runbook is not named, and the team did not follow it (INC0010002 summary).
- No written procedure or runbook was referred to in INC0010001, INC0010003 or INC0010004.

## Causes as stated
- INC0010001: idle sessions from reporting-job.
  - Marco: "Cause: idle sessions from reporting-job" (ticket work note, 10:57:30).
  - The close notes say idle sessions left by reporting-job were ended.
  - The caused_by field is empty. Why the job left idle sessions is not in the records.
- INC0010002: connection leak in payments-api.
  - Ravi: "payments-api connection leak. Connections grow linearly, many idle 30+ min." (ticket; paging, 14:17:30).
  - Dana: "that looks like the app side" (chat, 14:16:10).
  - PRB0040002: "Connection leak in payments-api causing ledger-db-2 connection growth". The caused_by field is empty.
- INC0010003: batch job load from recon-batch.
  - Lena: "It's the 2am recon batch" (chat, 02:08:40).
  - Mei recorded "batch job load" (ticket, 02:12:20).
  - Close notes: "Cause recorded as batch job load."
- INC0010004: no explicit root cause.
  - Jun: "due to a degraded payments-db primary" (ticket, 16:38).
  - PRB0040004: "Storage latency degradation on payments-db primary; ticket open with storage provider".
  - The caused_by field is empty, and the underlying cause of the latency is not stated.

## How they end
**Fixed by an action, close code "Workaround provided" (INC0010001, INC0010002, INC0010004).**
- INC0010001: idle reporting-job sessions ended on payments-db (ticket, 10:59:00).
- INC0010002: payments-api connection pool restarted, ledger-db-2 not restarted (ticket; paging, 14:23:20).
- INC0010004: failover to the standby completed (chat, 17:34:20).

**Cleared without action, close code "No resolution provided" (INC0010003).** "The team monitored and took no action" (close notes).

**Start and end times as given.**

| Incident | Episode first event | Ticket opened | Resolved | Episode last event | Ticket closed by system |
|---|---|---|---|---|---|
| INC0010001 | 10:35:00 | 10:42:10 | 11:19:30 (Ravi; ticket and PagerDuty) | 11:04:00 | 2026-06-06 11:19:30 |
| INC0010002 | 13:50:00 | 14:05:01 | 14:28:10 (Ravi) | 14:28:00 | 2026-06-14 14:28:10 |
| INC0010003 | 2026-06-18T02:01:00-04:00 | 02:03:10 | 2026-06-18T02:18:30-04:00 (Lena) | 02:16:00 | 2026-06-21T02:18:30 |
| INC0010004 | 16:19:00 | 16:20:10 | 17:41:10 (Jun; ticket and paging) | 17:41:00 | 2026-06-27 17:41:10 |

All four tickets were closed by the system three days after resolution.

**Problem records.**
- INC0010001: PRB0040001, linked at 11:20:00.
- INC0010002: PRB0040002, linked at 14:28:40.
- INC0010004: PRB0040004, set at 17:41:40.
- INC0010003: none; problem_id and caused_by are empty.
- No change records are linked in any of the four.

**Left open.**
- INC0010001: follow-up with reporting owners. PRB0040001: "Follow up with reporting owners on reporting-job leaving idle sessions on payments-db".
- INC0010002: the leak itself (summary's inference from close code and problem record).
- INC0010003: nothing recorded.
- INC0010004: storage provider ticket.

**Follow-ups and lessons.**
- INC0010001: Marco will follow up with reporting owners (chat, 11:12:00). Marco's "Don't raise the pool" warning (chat, 10:57:30).
- INC0010002, INC0010003, INC0010004: no follow-ups or "next time" remarks recorded.

## Open questions
**Severity and declaring an incident.**
- What made Ravi choose SEV2 in INC0010001 (10:47:00) and INC0010002 (14:10:00) and SEV1 in INC0010004 (16:24:00)? No reasons are recorded.
- In INC0010003, why was "no incident declared" while a PagerDuty incident and channel were open? Was a P3, low-urgency page the expected outcome for a recon-batch alert?

**Who joins and why.**
- Who is Lena (INC0010003)? How was she notified, and on what authority did she decide monitor-only and resolve?
- How were Mei, Tomas, Dana and Priya brought into INC0010002 without a recorded page? What are the roles of Priya, Dana and Tomas (INC0010001), Mei, Tomas and Priya (INC0010002), Mei (INC0010003) and Mei, Tom and Priya (INC0010004)?
- What led Ravi to request database engineering (INC0010001, 10:53:00) and dba on-call (INC0010004, 16:50:00), but no one in INC0010002?
- Why was an IC named only in INC0010004?

**Choosing the action.**
- Restarting the pool was rejected in INC0010001 and INC0010004 but done in INC0010002. What tells responders when a pool restart helps, for example idle leaked connections versus a full or slow database?
- Which runbook did Mei cite in INC0010002? Should its "raise max_connections or fail over the db" options be revised, given both were avoided?
- What exactly is wrong with ledger-db-2's catalog since the April migration (INC0010002, 14:21:15)?
- What was the earlier event when raising the pool "tipped the database over" (INC0010001, 10:57:30)?
- Where does the 20-minute rule for recon-batch come from (INC0010003, 02:08:40)?
- Is there a standing rule on failover during the settlement window, and what are the window's hours (INC0010004, 16:31:10)? Who at treasury-ops approves, and how is the request sent?

**Tools and commands.**
- What tools and commands were used for:
  - reading sessions and ending them (INC0010001)
  - observing idle connections and restarting the pool (INC0010002)
  - checking error rate, storage, fraud-scoring and reporting-job (INC0010003)
  - checking latency, standby lag and performing the failover (INC0010004)

**Closure and aftermath.**
- Why was INC0010003 closed with "No resolution provided"?
- Should the 13:50 medium event in INC0010002, or the 10:35 one in INC0010001, have paged?
- What happened with the storage provider ticket (INC0010004) and the follow-ups in PRB0040001 and PRB0040002?

**Conflicting accounts.**
- Which peak error rate is right in INC0010004: 6.4% (monitoring) or 8% (chat/ticket)?
- When did Tomas end the sessions in INC0010001? The ticket says 10:59:00; chat has only "ok on it" at 10:58:20.

## Anything else for the writer
**Chat bot priority.** The chat bot showed Priority: P3 at trigger in INC0010001 (10:42:28), INC0010002 (14:05:13) and INC0010004 (16:20:28). In each, the priority was raised later.

**First-event times.**
- INC0010001: ticket first event 10:42:00 versus monitoring 10:35:00.
- INC0010003: ticket says first event 02:03:00 and the alert fired at 02:03, versus KPI events at 02:01:00 and 02:01:10.

**Monitoring wording.**
- INC0010001: the pool-monitor event says payments-db 94% while the KPI showed 96% (10:40:00).
- INC0010002: the episode description says "above 90%" while the critical threshold was 95%.

**Duplicate chat messages.** Dana's 14:21:15 message (INC0010002) and Lena's 02:08:40 message (INC0010003) each appear twice.

**Recorded times and labels.**
- INC0010002: Ravi said he "opened this channel" (14:06:10), but the Slack integration created it at 14:05:13.
- INC0010002: close notes say recovery at 14:28, while connections were normal at 14:24:30 and error rate at 14:26:00.
- INC0010003: the Resolved transition is attributed to Lena in the ticket and to "ServiceNow sync" in monitoring. The recon-batch finish is only given as Ravi's 02:17:00 report.
- INC0010004: "reporting-job" in the close notes versus "reporting_job" in chat.
- INC0010004: the ticket note says failover "started, completed 17:34" while chat shows the start at 17:33:30.
- INC0010004: the approval time appears only in chat.

**Customer communication.** No customer-facing communication is recorded in any of the four incidents.