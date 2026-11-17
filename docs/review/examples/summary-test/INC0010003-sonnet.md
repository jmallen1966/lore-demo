## Records
Incident INC0010003 (ServiceNow ticket); PagerDuty incident QM54332 (number 4803); ITSI episode 23e82e56-7365-5e2f-bd8a-20b3c510ef07. Four record kinds are present: monitoring episode, ticket, paging record, chat channel #inc-4803-payments-api-connection-pool-saturated. All use UTC-04:00 offsets. Monitoring: 2026-06-18T02:01:00 to 2026-06-21T02:18:30 (last event 02:16:00; activity runs to the 06-21 close) (monitoring). Ticket: 2026-06-18T02:03:10 to 2026-06-21T02:18:30 (ticket). Paging: 2026-06-18T02:03:25 to 02:18:30 (paging). Chat: 2026-06-18T02:03:28 to 02:18:32 (chat).

## How it started
First signal: ITSI KPI threshold on payments-db, db_connections_pct ("Database connections (% of max_connections)") at 91% against threshold 90, severity high (monitoring, 02:01:00). Then ITSI KPI on payments-api, pool_in_use_pct ("Connection pool in use") at 92%, threshold 90, high (monitoring, 02:01:10). The episode was created by aggregation policy "payments-api service health" at 02:01:00 (monitoring). pool-monitor then raised "payments-api connection pool saturated" (monitoring, 02:03:00). The Splunk Add-on for ServiceNow created INC0010003 at 02:03:10 (monitoring; ticket). The ticket triggered PagerDuty incident #4803 on payments-sre at 02:03:25 via the ServiceNow integration (ticket, 02:03:25; paging, 02:03:25). Ravi (payments-sre primary on-call) was notified by push and SMS at 02:03:27 (paging). The ticket description gives "First event: 2026-06-18T02:03:00-04:00" while the first KPI events are at 02:01. Earlier signal in the notes: connections jumped from 45% to 91% at 02:01 (chat, 02:07:50).

## Who and what was affected
Degraded: payments-api connection pool (92% in use) and payments-db connections (91% of max_connections) (monitoring, 02:01:10; ticket). Ticket CI is payments-db, category Database (ticket). Error rate on payments-api was 0.1% with "volume is tiny right now" (chat, 02:04:25); still 0.1% at 02:10:15 (chat). No user or customer impact is stated in the records. Change over time: pool "still around 90%" (chat, 02:11:30); db connections dropped from 02:14 (monitoring, 02:14:00 at 74%; chat, 02:14:10); pool at 84% and falling (chat, 02:15:30); pool 71% (monitoring, 02:16:00).

## Severity and communication
Monitoring severity high (monitoring). Ticket priority "3 - Moderate" (ticket, 02:03:10); PagerDuty priority P3, urgency low (paging). No change to severity or priority is recorded. Ravi's note: "Decision per Lena: monitor only, no incident declared; revisit if still firing after 20 min." (ticket, 02:09:00). No stakeholder updates are in the records; the ticket comments are empty (ticket). Lena's closing message in the channel: "thanks both, closing out" (chat, 02:18:30).

## Who responded
Ravi: paged by push and SMS at 02:03:27 (paging); acknowledged 02:03:30 (paging; ticket); joined the channel 02:03:29 (chat); assigned_to Ravi at 02:03:30 (paging; ticket). Mei: joined 02:04:49 (chat); no page to Mei is recorded; role not stated. Lena: joined 02:07:34 (chat) saying "just got on, catching up" (chat, 02:07:35); no page to Lena is recorded; role not stated; she gave the monitor-only direction, resolved the PagerDuty incident and the ticket (chat; ticket; paging, 02:18:30). Nobody was recorded as requested or added by someone else. Automation: ITSI created the episode; the add-on created the ticket; the ServiceNow integration triggered PagerDuty; PagerDuty notified Ravi; the Slack integration created the channel at 02:03:28 (paging); the PagerDuty integration set the ticket assignee and state to In Progress at 02:03:30 (ticket). Only Ravi is recorded as primary on-call.

## Timing, conditions and context
Thursday 2026-06-18 (inference: calendar date), starting 02:01 local (UTC-04:00), which is the middle of the night; the records do not label it in or out of normal hours, though Lena called it "the 2am recon batch" (chat, 02:08:40). Ticket assigned to Ravi in group payments-sre; no reassignment recorded (ticket). No handoffs, shift changes or waits on other teams or vendors are recorded. Recent changes: no deploys in the last 12h per the deploy log (chat, 02:05:10; ticket, 02:04:25). recon-batch started at 02:00:05 (chat, 02:08:10). Related or concurrent incidents: not in the records.

## What happened, in order
- 02:01:00 ITSI: payments-db db_connections_pct 91% (threshold 90); episode created (monitoring).
- 02:01:10 ITSI: payments-api pool_in_use_pct 92% (monitoring).
- 02:03:00 pool-monitor: saturation event (monitoring).
- 02:03:10 add-on created INC0010003; 02:03:25 PagerDuty #4803 triggered; 02:03:27 Ravi notified; 02:03:28 channel created (ticket; paging).
- 02:03:29 Ravi joined; 02:03:30 Ravi "ack, looking"; ticket moved to In Progress (chat; ticket).
- 02:03:55 Ravi noted pool 92%, db 91% of max, "a big jump" (chat).
- 02:04:25 Ravi checked error rate: 0.1%, volume tiny (chat; ticket).
- 02:04:50 Mei joined and asked about deploys; 02:05:10 Ravi: no deploys in last 12h per deploy log (chat).
- 02:05:35 Mei checked storage latency; 02:06:05 normal, no replication errors (chat).
- 02:06:25 Ravi suggested fraud-scoring; 02:06:50 Mei: connections flat, not it (chat; ticket).
- 02:07:15 Ravi: reporting-job quiet, ruled out (chat).
- 02:07:34 Lena joined, catching up (chat).
- 02:07:50 Ravi: connections jumped from 45% to 91% at 02:01; 02:08:10 Mei: matches recon-batch start at 02:00:05; 02:08:25 Ravi: it is running big read and write queries on payments-db (chat).
- 02:08:40 Lena: "It's the 2am recon batch. Leave it unless it's still firing after 20 minutes." (posted twice, chat).
- 02:09:00 Ravi: "ok, noted"; decision noted in ticket (chat; ticket).
- 02:10:15 Mei: error rate still 0.1% (chat). 02:11:30 Ravi: pool still around 90%, holding (chat).
- 02:12:20 Mei: "recording it against the batch"; ticket note "Cause recorded: batch job load." (chat; ticket).
- 02:14:00 payments-db connections 74% (normal; threshold 80) (monitoring); 02:14:10 Ravi: connections starting to drop (chat).
- 02:15:30 Mei: pool at 84% and falling (chat).
- 02:16:00 payments-api pool 71% (normal) (monitoring).
- 02:17:00 Ravi: recon-batch finished; back near baseline (chat; ticket).
- 02:18:30 Lena resolved PagerDuty and the ticket; close_code set (paging; ticket); 02:18:32 chat shows resolution.
- 2026-06-21 02:18:30 system moved the ticket Resolved to Closed (ticket).

## Decisions and why
Monitor only, take no action, no incident declared; revisit if still firing after 20 min: decided by Lena (Ravi's note says "Decision per Lena"). Reason in her words: "It's the 2am recon batch. Leave it unless it's still firing after 20 minutes." No approval or wait was required beyond the 20-minute revisit condition (chat, 02:08:40; ticket, 02:09:00). Record cause as batch job load: Mei; reason: "recording it against the batch" (chat, 02:12:20). Resolve at 02:18:30: Lena, "thanks both, closing out" (chat). Close code "No resolution provided": reason not in the records. Choice of checks (deploys, storage latency, fraud-scoring, reporting-job): Mei asked "is the db itself struggling?" (chat, 02:05:35); Ravi: "maybe fraud-scoring is hogging connections?" (chat, 02:06:25); no reason recorded for the reporting-job check.

## What was needed
Tools named: the deploy log (chat, 02:05:10); PagerDuty (acknowledgement); Slack channel; ServiceNow. The specific dashboards, commands or queries for checking error rate, storage latency, replication, fraud-scoring and reporting-job connections are not in the records. No access, permission or approval requirements are recorded. No written procedure or runbook was referred to.

## Cause as stated
Mei recorded "batch job load" (ticket, 02:12:20; chat, 02:12:20 "recording it against the batch"). Lena had said earlier "It's the 2am recon batch" (chat, 02:08:40). Ticket close notes: "Cause recorded as batch job load." (ticket, 2026-06-21).

## How it ended
No action was taken; the team monitored (ticket close notes). The db connections returned to normal at 02:14:00 (74%, threshold 80) and the pool at 02:16:00 (71%) (monitoring). recon-batch finished (chat, 02:17:00). Start 2026-06-18T02:01:00-04:00 (first event); end 2026-06-18T02:18:30-04:00 (resolved) (monitoring; ticket). Ticket resolved by Lena 02:18:30, closed 2026-06-21T02:18:30 by system. Close code "No resolution provided"; close notes: "Alert fired at 02:03 for payments-api connection pool at 92% and payments-db connections at 91% of max_connections, rising from about 45% at 02:01 when recon-batch started at 02:00:05. Error rate stayed at 0.1% and no deploys had gone out in the previous 12 hours; storage latency, replication, fraud-scoring and reporting-job were checked and ruled out. The team monitored and took no action; connections declined from 02:14, the alert cleared at 02:16 and recon-batch completed, with connections back near baseline. Cause recorded as batch job load." No linked problem or change records (problem_id and caused_by empty). Follow-ups or "next time" remarks: not in the records.

## Anything else notable
- Close notes say "rising from about 45% at 02:01 when recon-batch started at 02:00:05"; the chat says the jump to 91% was at 02:01 and the batch started 02:00:05. The monitoring record shows the first threshold event at 02:01:00.
- The ticket says the alert fired at 02:03 while the monitoring record shows KPI events at 02:01:00 and 02:01:10; the ticket's first event is 02:03:00 (the pool-monitor event).
- Lena's 02:08:40 message appears twice in the chat record.
- The 20-minute revisit point (about 02:29 from the decision time, inference) was not reached because the alert cleared at 02:16.
- Ticket priority is 3 - Moderate while the monitoring severity is high.
- The "no incident declared" wording coexists with an open PagerDuty incident and incident channel; the records do not explain this.
- The ticket's Resolved transition is shown by Lena in the ticket activity but by "ServiceNow sync" in the monitoring activity.
- Chat: Lena's resolution at 02:18:30 follows Ravi's 02:17:00 note; the recon-batch finish time is only given as 02:17:00 report, not an exact finish time.