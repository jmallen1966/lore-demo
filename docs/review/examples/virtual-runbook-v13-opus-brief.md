## When it applies
pool-monitor and ITSI raise an episode under aggregation policy "payments-api service health": payments-api pool_in_use_pct and db_connections_pct (on payments-db or ledger-db-2) cross thresholds. db_connections_pct is medium at 80, high at 90 and critical at 95. The Splunk Add-on for ServiceNow opens a ticket, which pages payments-sre.
Early signs to check: a medium db_connections_pct event before the critical alert (2 of 4); a payments-db storage_latency_ms event first (1 of 4); error_rate_pct rising.

## Roles
- **payments-sre primary on-call:** paged first (4 of 4). Acknowledges and is assigned the ticket.
- **database engineering on-call:** requested by the payments-sre on-call (1 of 4). Reads the session list on payments-db and names the cause.
- **dba on-call:** requested by the payments-sre on-call (1 of 4). Checks that the standby is in sync before failover.
- **Incident commander:** taken by a responder who joined (1 of 4). Posts status updates and resolves the incident.
- **treasury-ops:** approves a failover inside the settlement window (1 of 4).
- **Other responders** join the channel without a recorded page. In 1 of 4, a responder gave the monitor-only direction and resolved the incident.

## Severity and communication
- The ticket opens at priority 3 - Moderate, PagerDuty P3.
- After the deploy check, the payments-sre on-call raised it to SEV2 / 2 - High (2 of 4) or to SEV1 / 1 - Critical (1 of 4). No reason is recorded for either level.
- In 1 of 4, it was left at P3 with no incident declared and monitoring only. The error rate was low, and it was night during recon-batch.
- The payments-sre on-call or the incident commander posts a status update through PagerDuty and as a ticket comment after declaring and on recovery (3 of 4). Recipients are not recorded.
- While a failover was on hold, the update said so and named the pending treasury-ops approval (1 of 4).
- No status updates were posted in the monitor-only case.
- No customer-facing communication is recorded.

## Before you start
- ITSI KPIs: db_connections_pct, pool_in_use_pct, error_rate_pct, storage_latency_ms; pool-monitor
- PagerDuty (acknowledge, priority change, status updates, responder requests, resolve)
- ServiceNow ticket
- Slack incident channel
- Deploy log
- Session list on payments-db
- Commands or consoles for ending sessions, restarting the pool and failing over: not recorded
- Access and permissions: not recorded

## Procedure
No incident followed this order in full.

1. [check-recent-deploys] A responder checks whether payments-api was deployed recently. (4 of 4)
   How: deploy log (1 of 4); otherwise not recorded

2. [check-error-rate] A responder checks the payment error rate. (3 of 4)
   How: ITSI error_rate_pct

3. [check-request-traffic] A responder checks whether traffic or request rate has changed. (2 of 4)
   How: not recorded
   Expect: flat traffic, which rules out a load spike

4. [check-connection-growth] A responder checks whether connections climbed gradually or jumped. (3 of 4)
   How: ITSI db_connections_pct
   Expect: a gradual climb or a sudden jump; the shape feeds [determine-cause]
   Varied: one incident checked the connection open rate instead.

5. [check-idle-connections] A responder checks open sessions on the database for idle connections and which client holds them. (2 of 4)
   How: session list on payments-db (1 of 4); otherwise not recorded
   Expect: whether many connections are idle, and from which client

6. [check-storage-latency] A responder checks database storage latency. (3 of 4)
   How: ITSI storage_latency_ms
   Varied: one incident also checked cpu.

7. [check-replication] A responder checks database replication for errors. (2 of 4)
   How: not recorded

8. [check-fraud-scoring] A responder checks fraud-scoring as a source of connections. (4 of 4)
   How: not recorded
   Expect: normal fraud-scoring volume or flat connections rule it out
   Varied: one incident ruled it out because fraud-scoring calls payments-db, not the database under alert.

9. [check-reporting-job] A responder checks whether reporting-job is running. (3 of 4)
   How: not recorded
   Expect: reporting-job idle with its last run finished rules it out

10. [check-recon-batch] A responder checks recon-batch against its 02:00 schedule. (4 of 4)
    How: not recorded
    Expect: outside its 02:00 run, recon-batch is ruled out; a connection jump at its start points to it

11. [request-database-on-call] The payments-sre on-call requests the database engineering on-call or the dba on-call through PagerDuty. (2 of 4)
    How: PagerDuty responder request

12. [do-not-raise-pool-size] Do not raise the payments-api pool size. (declined in 2 of 4)
    Why: last time, raising it tipped the database over
    Why: it would not help; the database is the bottleneck, not the pool

13. [determine-cause] The payments-sre on-call determines what is driving the connection load. (4 of 4)
    13.a If it's the 2am recon batch: go to [monitor-recon-batch]
    The records don't establish how to choose otherwise. What responders saw:
    - idle sessions from reporting-job in the payments-db session list → precedent 'Idle sessions from reporting-job'
    - connections growing in a straight line, many idle for a long time → precedent 'Connection leak in payments-api'
    - storage latency rising before connections → precedent 'Degraded payments-db primary with storage latency'

14. [do-not-fail-over-database] Do not fail over the database. (declined in 2 of 4)
    Why: it would drop in-flight writes
    Why: inside the settlement window a failover can strand in-flight settlements; no failover until treasury-ops says so
    Varied: one incident failed over after treasury-ops approval; precedent 'Degraded payments-db primary with storage latency'.

15. [monitor-recon-batch] A responder leaves it with no action and no severity change, and monitors it, revisiting if it is still firing after 20 minutes. (1 of 4)
    How: ITSI KPIs
    Expect: connections and pool clear, and recon-batch finishes

## Precedents
### Idle sessions from reporting-job (1 of 4)
What responders saw: idle sessions from reporting-job in the payments-db session list. Traffic was flat, and disk latency and replication were normal.
Diverged at: [determine-cause]
What was done: the database engineering on-call identified the idle reporting-job sessions, and a responder ended them on payments-db.
Not done, and why: restarting payments-api pods, because they would just reconnect into the same full database.
Outcome: connections, pool and error rate returned to normal. The payments-sre on-call watched until it was stable for 15 min, then resolved; a problem record was linked.

### Connection leak in payments-api (1 of 4)
What responders saw: connections climbing gradually rather than spiking, growing in a straight line with many connections idle 30+ min. Request rate was flat, and reporting-job was idle.
Diverged at: [determine-cause]
What was done: on a responder's guidance, the payments-sre on-call restarted the payments-api pool rather than the database.
Not done, and why:
- Restarting ledger-db-2: it has been the primary since the April migration and its catalog was never fixed.
- Raising max_connections, as the written runbook offers: neither runbook option felt right at the connection level reached.
Outcome: connections, error rate and pool returned to normal. The payments-sre on-call resolved it, and a problem record was linked.

### Degraded payments-db primary with storage latency (1 of 4)
What responders saw: payments-db storage_latency_ms rising from a normal baseline before connections rose. Connection open rate was flat, cpu was fine, and the error rate was high.
Diverged at: [determine-cause]
What was done: the payments-sre on-call opened a storage provider ticket and requested the dba on-call. The dba on-call confirmed the standby was in sync. After treasury-ops approval, the payments-sre on-call failed over to the standby.
Gate: inside the settlement window, treasury-ops approval before failover.
Not done, and why:
- Restarting the payments-api pool: it would just reconnect into the same slow queries.
- Killing long queries: they were all just slow and would retry straight back in.
Outcome: the error rate fell below 0.5% after failover, and the incident commander resolved it. The storage provider ticket stayed open, and a problem record was set.

## Closing
- Confirm db_connections_pct, pool_in_use_pct and error_rate_pct are back to normal.
- One incident called recovery at an error rate under 0.5% (1 of 4).
- One incident watched until stable for 15 min before resolving (1 of 4).
- Resolve the ticket and the PagerDuty incident; the system closes the ticket later.
- Close code: "Workaround provided" when an action fixed it (3 of 4); "No resolution provided" when it cleared without action (1 of 4).
- Link a problem record (3 of 4).
- Recorded follow-ups: with reporting owners on reporting-job leaving idle sessions; the payments-api connection leak; the open storage provider ticket.

## Gates and things not to do
- Only if: fail over the database — inside the settlement window, treasury-ops approval was required before failover ("No failover until treasury ops says so"); the wait ran from the request until the approval; failover started after the approval — treasury-ops (organisation as recorded) — [do-not-fail-over-database]
- Never, stated as a rule: raise the payments-api pool size — a responder gave the rule "Don't raise the pool", with the reason that last time raising it tipped the database over (INC0010001); in INC0010004 a responder gave the reason that it wouldn't help because the database is the bottleneck, not the pool — [do-not-raise-pool-size]
- Declined, not a rule: restart payments-api pods in INC0010001 — the reason given was that they would just reconnect into the same full database — [do-not-fail-over-database is not the source; see Precedent: Idle sessions from reporting-job]
- Declined, not a rule: restart the payments-api pool in INC0010004 — the reason given was that it would just reconnect into the same slow queries — [Degraded payments-db primary with storage latency]
- Declined, not a rule: kill long queries in INC0010004 — the reason given was that they were all just slow and would retry straight back in — [Degraded payments-db primary with storage latency]
- Declined, not a rule: fail over the database in INC0010002 — the reason given was that it would drop in-flight writes, to be avoided at 97% — [do-not-fail-over-database]
- Declined, not a rule: restart ledger-db-2 in INC0010002 — an instruction for that incident, with the reason that it has been the primary since the April migration and its catalog was never fixed; the pool was to be bounced instead — [Connection leak in payments-api]
- Declined, not a rule: raise max_connections in INC0010002 — a responder said neither runbook option felt right at 97%; no other reason recorded — [Connection leak in payments-api]

## Appendix A. Why
- [check-recent-deploys] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: not recorded.
- [check-error-rate] (incidents: INC0010003 plus others where the error rate was checked) Why: not recorded.
- [check-request-traffic] (incidents: INC0010001, INC0010002) Why: not recorded; flat traffic was taken as ruling out a load spike.
- [check-connection-growth] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: not recorded.
- [check-idle-connections] (incidents: INC0010001, INC0010002) Why: not recorded.
- [check-storage-latency] (incidents: INC0010001, INC0010003, INC0010004) Why: not recorded.
- [check-replication] (incidents: INC0010001, INC0010003) Why: not recorded.
- [check-fraud-scoring] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: not recorded.
- [check-reporting-job] (incidents: INC0010002, INC0010003, INC0010004; INC0010001 named it as the cause) Why: not recorded.
- [check-recon-batch] (incidents: INC0010001, INC0010002, INC0010004; INC0010003 named it as the cause) Why: not recorded.
- [request-database-on-call] (incidents: INC0010001, INC0010004) Why: not recorded.
- [do-not-raise-pool-size] (incidents: INC0010001, INC0010004) Why: on the step.
- [determine-cause] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: not recorded.
- [do-not-fail-over-database] (incidents: INC0010002, INC0010004) Why: on the step.
- [monitor-recon-batch] (incidents: INC0010003) Why: the reason given was that it was the 2am recon batch; revisit if still firing after 20 minutes.
- [Idle sessions from reporting-job] (incidents: INC0010001) Why: on the precedent.
- [Connection leak in payments-api] (incidents: INC0010002) Why: on the precedent.
- [Degraded payments-db primary with storage latency] (incidents: INC0010004) Why: on the precedent.
- Gate on failover in the settlement window (incidents: INC0010004) Why: on the step.

## Appendix B. Written procedures referred to
- [Connection leak in payments-api]: a responder said the runbook says raise max_connections or fail over the db, and neither felt right at 97%. The runbook is not named and the team did not follow it (INC0010002). No written procedure was referred to in INC0010001, INC0010003 or INC0010004.

## Appendix C. Open questions
**The on-call responders**
- Why did Ravi choose SEV2 in INC0010001 and INC0010002 and SEV1 in INC0010004? [Severity step]
- Who is Lena, how was she notified, and on what authority did she direct monitor-only and resolve? [monitor-recon-batch]
- How were Mei, Tomas, Dana and Priya brought into INC0010002? Roles of the other joiners are not stated.
- What distinguishes a pool restart that helps (INC0010002) from one that was declined (INC0010001, INC0010004)? [Connection leak in payments-api; Idle sessions from reporting-job; Degraded payments-db primary with storage latency; determine-cause]
- Which runbook did Mei cite in INC0010002?
- Who at treasury-ops approves, and how was the request sent? Hours of the settlement window? [do-not-fail-over-database]
- Which tools and commands were used for the checks, ending sessions, restarting the pool and failover?
- Which peak error rate is right in INC0010004: 6.4% or 8%? When did Tomas end the sessions in INC0010001?
- Why was reasoning for requesting database engineering and dba on-call not recorded? [request-database-on-call]
- Why were the why-lines for the check steps not recorded? Which procedure for deploy and traffic checks?
- Which roles are assumed: none assumed in the runbook beyond those the brief states.

**A specialist team**
- What is wrong with ledger-db-2's catalog since the April migration? [Connection leak in payments-api]
- What was the earlier event when raising the pool tipped the database over (Marco)? [do-not-raise-pool-size]

**The owner of the service or the business**
- Where does the 20-minute rule come from? [monitor-recon-batch]
- Why was INC0010003 closed with "No resolution provided"?
- What happened with the storage provider ticket and the follow-ups in PRB0040001 and PRB0040002?

**The runbook against the brief**
- [do-not-raise-pool-size]: written as one rule with two reasons; the brief records the reason "last time that tipped the database over" from one incident and "wouldn't help" from another, and the first is stated as a rule ("Don't raise the pool"). The step merges them.
- [do-not-fail-over-database]: merges two actions' reasons, and the two declines are in different incidents; the settlement-window gate is not in a "Before" line. The step gives no wait; the brief records the approval wait in INC0010004 only.
- [do-not-fail-over-database]: the brief does not record the pool bump as a runbook option; fine. No count issue.
- [check-error-rate] (3 of 4): the brief shows error rate checked in INC0010003 in chat; other incidents show monitoring error_rate_pct, so the count is not clearly supported by chat checks.
- [check-connection-growth] (3 of 4): the brief records the shape noted in INC0010001, INC0010002 and INC0010003; INC0010004 checked open rate. Count is consistent.
- [request-database-on-call]: merges database engineering on-call (INC0010001) and dba on-call (INC0010004) into one action.
- Roles: dba on-call "checks the standby" and incident commander "posts status updates and resolves" are from INC0010004 only; written as role practice.
- Severity: raise "after the deploy check" is supported in sequence only for INC0010001, INC0010002 and INC0010004 as order, not a condition.
- [monitor-recon-batch]: 20-minute revisit and no action come from one incident, with the direction from Lena; the runbook gives no approver.
- Closing: "link a problem record (3 of 4)" and the 15-minute watch are from single incidents, written as closing steps.

## Appendix D. Coverage and gaps
- Detection: shown. Monitoring events, the Add-on ticket and the page are recorded in all four.
- Triage: shown. Deploy, fraud-scoring, recon-batch and reporting-job checks are recorded; the tools behind the checks are not.
- Mitigation: shown partly. Actions are recorded; commands and consoles are not.
- Verification: shown partly. Recovery metrics and watch periods are recorded; the criteria for "normal" are not.
- Communication: shown partly. Status updates are recorded in three incidents; recipients and customer-facing communication are not recorded.
- Follow-up: shown partly. Problem records and follow-ups are recorded in some incidents; INC0010003 has none.
- Needed but not given: commands and consoles, access and permissions, reasons for severity changes and specialist requests, the settlement-window hours, the treasury-ops approver, and any named written runbook.
