## When it applies
ITSI KPI threshold events on the payments stack: payments-db or ledger-db-2 db_connections_pct and the payments-api pool (pool_in_use_pct) crossed thresholds, and pool-monitor alerts ("payments-api connection pool saturated" or "ledger-db-2 connections above 90%"). A ServiceNow ticket, a PagerDuty incident on payments-sre and a Slack channel are created automatically.
Early signs to check: db_connections_pct, pool_in_use_pct, error_rate_pct. The first signal can differ (db connections, or storage_latency_ms on payments-db in 1 of 4).

## Roles
- payments-sre primary on-call: paged first by PagerDuty; acknowledges and leads the checks.
- database engineering on-call: requested by the payments-sre primary on-call when the cause was not found (1 of 4).
- dba on-call: requested by the payments-sre primary on-call (1 of 4).
- Incident commander: named in 1 of 4; a responder took the role in chat. How the person was chosen is not recorded.
- treasury-ops: approval needed before failover (1 of 4).
- Other responders joined the channel; their roles are not stated. Write "a responder".

## Severity and communication
- Tickets are created at priority 3 - Moderate.
- The payments-sre primary on-call raised to SEV2 / priority 2 - High (2 of 4) and to SEV1 / priority 1 - Critical (1 of 4). The reason for the choice is not recorded.
- In 1 of 4 no incident was declared and severity stayed at P3; a responder directed monitor-only, with a revisit if still firing after 20 minutes.
- After declaring, post a status update; updates were posted twice in 3 of 4 incidents, the second near resolution. Recipients are not recorded. No customer-facing communication is recorded.
- Resolve the ticket and PagerDuty incident on resolution.

## Before you start
PagerDuty, the Slack incident channel, the ServiceNow ticket, ITSI KPIs (db_connections_pct, pool_in_use_pct, error_rate_pct) and pool-monitor. The deploy log was used for the deploy check (1 of 4). Other consoles or commands: not recorded.

## Procedure
No incident followed this order in full; the sequences differed.

1. [acknowledge-page] The payments-sre primary on-call acknowledges the PagerDuty page. (4 of 4)
   How: not recorded

2. [check-recent-deploys] A responder checks when payments-api was last deployed. (4 of 4)
   How: deploy log (1 of 4); otherwise not recorded
   Expect: a recent deploy points toward it; no recent deploy rules it out

3. [check-error-rate-and-load] A responder checks error_rate_pct and request or traffic volume. (4 of 4)
   How: not recorded

4. [check-other-jobs] A responder checks whether fraud-scoring, reporting-job or recon-batch explain the load, including their schedules and last runs. (4 of 4)
   How: not recorded
   Varied: Some incidents ruled these out; one matched the connection jump to the recon-batch start.

5. [check-storage-and-replication] A responder checks disk or storage latency and replication. (3 of 4)
   How: not recorded

6. [check-connection-pattern] A responder checks whether open connections grow steadily or jumped, and whether sessions are idle. (3 of 4)
   How: reading the session list on payments-db (1 of 4); otherwise not recorded

7. [do-not-restart-pool-when-db-is-full-or-slow] Do not restart payments-api pods or the pool. (declined in 2 of 4)
   Why: they would just reconnect into the same full db
   Why: they would reconnect into the same slow queries
   Varied: One incident restarted the pool; see precedent 'Connection leak on the payments-api side'.

8. [do-not-raise-pool] Do not raise or bump the pool size. (declined in 2 of 4)
   Why: last time it tipped the database over
   Why: the db is the bottleneck, not the pool

9. [do-not-kill-long-queries] Do not kill long-running queries. (declined in 1 of 4)
   Why: they would retry straight back in

10. [determine-cause] Determine what is driving the connections. (4 of 4)
   The records don't establish how to choose. What responders saw:
   - idle sessions from reporting-job on payments-db, found by database engineering → precedent 'Idle sessions from reporting-job'
   - open connections growing linearly, many idle 30+ min, on ledger-db-2 → precedent 'Connection leak on the payments-api side'
   - connection jump matching the start of recon-batch → precedent 'Scheduled recon-batch load'
   - storage latency rising on payments-db primary → precedent 'Degraded payments-db storage'

11. [request-specialist-oncall] The payments-sre primary on-call requests the database engineering or dba on-call. (2 of 4)
   How: PagerDuty request, shown as "added"
   Varied: One requested database engineering and one requested dba; the point of request in the sequence differed.

12. [wait-and-monitor] A responder watches the signals until they recover and holds before closing. (4 of 4)
   How: not recorded
   Before: where no incident was declared and monitor-only was chosen, revisit only if still firing after 20 minutes

## Precedents
### Idle sessions from reporting-job (1 of 4)
What responders saw: payments-db connections near max with the payments-api pool saturated, traffic flat, deploy, fraud-scoring and recon-batch ruled out, storage and replication fine, and idle sessions in the session list.
Diverged at: [determine-cause]
What was done: database engineering on-call read the session list and identified idle sessions from reporting-job; a responder ended them.
Gate: none recorded.
Not done, and why: pod restart declined (they'd reconnect into the same full db); pool raise declined (last time it tipped the database over).
Outcome: signals recovered, stable for 15 min, resolved. Follow-up with reporting owners.

### Connection leak on the payments-api side (1 of 4)
What responders saw: ledger-db-2 connections climbing for a while rather than spiking, open connections growing linearly with many idle 30+ min, request rate flat, deploy and jobs ruled out.
Diverged at: [determine-cause]
What was done: the payments-api pool was restarted on guidance from a dba (Dana); ledger-db-2 was not restarted.
Gate: none recorded.
Not done, and why: failover held (it would drop in-flight writes); raising max_connections not performed.
Outcome: connections and error rate returned to normal, resolved. The leak itself was left open.

### Scheduled recon-batch load (1 of 4)
What responders saw: connections jumped sharply at the 02:00 recon-batch start, error rate low, no deploys, storage latency fine.
Diverged at: [determine-cause]
What was done: no action; no incident declared. Cause recorded as batch job load.
Gate: revisit if still firing after 20 minutes; not reached.
Outcome: connections dropped and pool fell when recon-batch finished; resolved.

### Degraded payments-db storage (1 of 4)
What responders saw: first signal was storage_latency_ms rather than connections, connection open rate flat, no deploys, jobs ruled out, errors high and payments failing.
Diverged at: [determine-cause]
What was done: failover was held pending treasury-ops approval, then failed over to the standby after approval; a storage provider ticket was opened and the dba on-call requested.
Gate: treasury-ops approval before failover.
Not done, and why: pool restart (reconnect into the same slow queries), pool bump (db is the bottleneck), killing queries (they'd retry straight back in).
Outcome: error rate under 0.5%, resolved. Underlying cause of the latency is not stated; storage provider ticket open.

## Closing
Confirm the signals recovered: connections and pool back down and error rate low (one incident called recovery at error rate under 0.5%). Resolve the ticket and PagerDuty incident; the system closes the ticket. Link the problem record where one exists. Follow-ups recorded: reporting owners (1 of 4) and the storage provider ticket (1 of 4).

## Gates and things not to do
- Only if: fail over payments-db to the standby — approval from treasury-ops was needed first; the failover was requested, the request waited from when it was sent until the approval was given, it was held in the meantime, and it ran only after approval; recorded in the settlement window ("We're inside the settlement window"), with payments failing and the payments-db primary degraded — treasury-ops (as recorded) — [Degraded payments-db storage]
- Only if: stay on monitor-only, revisit if still firing after 20 minutes — the condition recorded with the monitor-only direction; the 20-minute condition was not reached because the alert cleared — direction given by Lena (role not stated; a responder) — [wait-and-monitor]
- Never, stated as a rule: raise the pool — Marco's lesson was "Don't raise the pool", with the reason that last time it tipped the database over — [do-not-raise-pool]
- Declined, not a rule: restart payments-api pods or the pool — the reasons given were that they would reconnect into the same full db (INC0010001) and into the same slow queries (INC0010004); it was restarted in INC0010002 on Dana's guidance — [do-not-restart-pool-when-db-is-full-or-slow]
- Declined, not a rule: bump the pool size — the reason given was that the db is the bottleneck, not the pool (INC0010004) — [do-not-raise-pool]
- Declined, not a rule: kill long-running queries — the reason given was that they would retry straight back in — [do-not-kill-long-queries]
- Declined, not a rule: fail over ledger-db-2 — the reason given was that failover would drop in-flight writes and a responder would avoid that — [Connection leak on the payments-api side]
- Declined, not a rule: raise max_connections on ledger-db-2 — Mei said neither option felt great at 97%; no other reason recorded — [Connection leak on the payments-api side]
- Declined, not a rule: restart ledger-db-2 — Dana said not to restart ledger-db-2 (reason not recorded); the brief lists this as "do not restart ledger-db-2" — [Connection leak on the payments-api side]

## Appendix A. Why
- [acknowledge-page] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: not recorded.
- [check-recent-deploys] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: to rule out a deploy; the last deploy was days ago in each, so it was ruled out.
- [check-error-rate-and-load] (incidents: INC0010002, INC0010003, INC0010001, INC0010004) Why: not recorded.
- [check-other-jobs] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: to rule out fraud-scoring, reporting-job and recon-batch; in INC0010003 recon-batch was accepted as the cause.
- [check-storage-and-replication] (incidents: INC0010001, INC0010003, INC0010004) Why: not recorded.
- [check-connection-pattern] (incidents: INC0010001, INC0010002, INC0010003) Why: not recorded.
- [do-not-restart-pool-when-db-is-full-or-slow] (incidents: INC0010001, INC0010004; restarted in INC0010002) Why: on the step.
- [do-not-raise-pool] (incidents: INC0010001, INC0010004) Why: on the step.
- [do-not-kill-long-queries] (incidents: INC0010004) Why: on the step.
- [determine-cause] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: not recorded.
- [request-specialist-oncall] (incidents: INC0010001, INC0010004) Why: not recorded.
- [wait-and-monitor] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: the watch was stated as "we'll watch it for a while" and "i'll watch it for a bit"; the 20-minute revisit reason is not recorded beyond the direction.
- [Idle sessions from reporting-job] (incidents: INC0010001) Why: the cause was recorded as idle sessions from reporting-job; why the job left idle sessions is not recorded.
- [Connection leak on the payments-api side] (incidents: INC0010002) Why: the pool restart followed a recorded payments-api connection leak and a dba's guidance to bounce the payments-api pool, not ledger-db-2; failover held because it would drop in-flight writes.
- [Scheduled recon-batch load] (incidents: INC0010003) Why: the jump was matched to the recon-batch start; the direction was to leave it unless still firing after 20 minutes.
- [Degraded payments-db storage] (incidents: INC0010004) Why: failover was held pending treasury-ops approval; the reason for the approval need is not recorded.
- Gate: treasury-ops approval before failover (incidents: INC0010004) Why: not recorded; a responder said no failover until treasury ops says so.
- Gate: 20-minute revisit (incidents: INC0010003) Why: not recorded.

## Appendix B. Written procedures referred to
- [Connection leak on the payments-api side] (INC0010002): Mei said the runbook says raise max_connections or fail over the db, and that neither felt great at 97%; the runbook was not named and the team did not follow it.
- INC0010001, INC0010003 and INC0010004: no written procedure referred to.

## Appendix C. Open questions
The on-call responders:
- [wait-and-monitor], [Scheduled recon-batch load]: who Lena is and what authority she had; her role is not stated.
- [Connection leak on the payments-api side]: what was done to restart the pool; how others were requested to join.
- [Idle sessions from reporting-job]: how sessions were ended, by Tomas.
- [request-specialist-oncall]: how and at what point the request was made.
- [Degraded payments-db storage]: who at treasury-ops approved, and why approval took until it was given; what commands were used for the failover; why Jun became incident commander.
- [check-recent-deploys], [check-error-rate-and-load], [check-other-jobs], [check-storage-and-replication], [check-connection-pattern]: which tools or dashboards were used.
- Roles not stated for Priya, Dana (INC0010001), Tomas, Mei, Lena, Tom: confirm. No role is marked "(assumed)" in the runbook.
A specialist team:
- [do-not-raise-pool]: what happened last time the pool was raised.
- [Degraded payments-db storage]: why storage latency degraded; storage provider ticket open.
- [Idle sessions from reporting-job]: why reporting-job leaves idle sessions.
The owner of the service or the business:
- Severity steps (SEV2 in INC0010001 and INC0010002, SEV1 in INC0010004): why declared at those moments and what rule decided between them; reasons not recorded.
- [Scheduled recon-batch load]: why no incident was declared while a PagerDuty incident and channel existed; why the close code was "No resolution provided".
- [do-not-restart-pool-when-db-is-full-or-slow]: why a restart was right in INC0010002 but declined in INC0010001 and INC0010004, beyond the circumstances noted.
- [Degraded payments-db storage]: the gate's condition, treasury-ops approval and the settlement window; the reason for the approval is not recorded.
- Conflicting accounts: INC0010004 error rate 6.4% in monitoring vs 8% in chat and ticket; INC0010001 first event 10:42:00 vs 10:35:00; pool-monitor 94% vs KPI 96%; INC0010002 episode says above 90% but the critical threshold was 95%; INC0010002 close notes put recovery at 14:28 while connections were normal earlier; INC0010003 ticket says the alert fired at 02:03 while KPI events were earlier; INC0010004 ticket note says failover started and completed 17:34 while chat shows the start earlier; "reporting-job" vs "reporting_job".
The runbook against the brief:
- Roles: "database engineering on-call: requested ... when the cause was not found (1 of 4)" — in INC0010001 the brief records the request after ruling out other causes and before the idle sessions were found; the condition is partly supported. dba on-call is also written as requested by the primary on-call; the brief matches (INC0010004). Identifier: [request-specialist-oncall].
- [request-specialist-oncall] counts 2 of 4 and merges database engineering and dba requests into one action; the brief records two different teams, each once.
- [do-not-raise-pool] counts 2 of 4 declined; the brief supports INC0010001 and INC0010004, with INC0010002 not performed and no reason beyond Mei's remark; consistent with the rule, but the INC0010002 non-performance is not counted.
- [do-not-restart-pool-when-db-is-full-or-slow] merges pod restart and pool restart into one action; the brief lists them together as "restart payments-api pods or pool", so no fault beyond the merge.
- [wait-and-monitor] is counted 4 of 4; the brief records waiting or watching in INC0010001, INC0010002 and INC0010003 (held) and INC0010004 (waited for approval), not a shared watch; its "Before" line carries only the 20-minute revisit from one incident and presents it as a step-level condition, though it comes from INC0010003 alone.
- [Degraded payments-db storage] gate: the runbook omits the settlement window recorded with the approval wait (Priya's "inside the settlement window"); and the wait from request until approval.
- [Connection leak on the payments-api side]: the runbook names Dana as a dba (the brief says Dana gave guidance and, in INC0010004, is described as dba); a dba role for Dana in INC0010002 is not stated there. It also names a person in a precedent, which should not carry forward.
- [Idle sessions from reporting-job]: the runbook says the database engineering on-call identified the sessions and a responder ended them; the brief says Marco decided and Tomas carried it out, with no approval or wait recorded; consistent.
- Severity and communication: "updates were posted twice in 3 of 4" matches INC0010001, INC0010002 and INC0010004; "Resolve the ticket and PagerDuty incident" appears in the brief for INC0010003 (Lena) and for Ravi in INC0010001 and INC0010002; the instruction is written from these, and is not stated as a shared practice.
- Several steps (determine-cause, closing) rest on incident-specific steps written as shared practice: the lead step in Closing, "error rate under 0.5%", is from INC0010004 only and labelled so.
- The 20-minute revisit and "monitor-only" direction come from a single incident, INC0010003, and appear in the Severity section and step 12 as shared guidance.

## Appendix D. Coverage and gaps
- Detection: shown. All four began with an ITSI KPI threshold event, then the ticket, PagerDuty and the channel were created automatically.
- Triage: shown. Deploy, load, jobs, storage and connection pattern were checked, in differing sequences.
- Mitigation: shown, differing by incident: ended idle sessions, restarted the pool, took no action, failed over after approval.
- Verification: shown partly. Signals recovered in each; INC0010001 stable for 15 minutes, INC0010004 error rate under 0.5%; no common check recorded.
- Communication: shown partly. Status updates in INC0010001, INC0010002 and INC0010004; recipients not stated; no customer-facing communication recorded; INC0010003 had none.
- Follow-up: shown partly. Reporting owners follow-up (INC0010001) and storage provider ticket (INC0010004); problem records PRB0040001, PRB0040002, PRB0040004; none for INC0010003.
- What this runbook needed that the brief did not give: the commands or consoles for the checks, session ending, pool restart and failover; the reasons for severity declarations; how to choose among the four causes; the roles of most responders; who at treasury-ops approves; how others were requested; the written procedure Mei cited.
