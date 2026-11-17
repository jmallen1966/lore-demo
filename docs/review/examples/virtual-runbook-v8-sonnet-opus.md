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
- Only if: fail over payments-db to the standby — inside the settlement window; failover held until treasury-ops approved; the wait ran from the request to treasury-ops until the approval, with a second ping during it — treasury-ops (who within treasury-ops approved is not recorded) — [Degraded payments-db storage]
- Only if: leave the load without action (monitor only, no incident declared) — connection jump matched to the recon-batch start; revisit only if still firing after 20 minutes (not reached; the alert cleared first) — directed by a responder whose role the brief does not state — [wait-and-monitor]
- Never, stated as a rule: raise the payments-api pool — the database engineering on-call gave the reason that last time raising it tipped the database over; recorded as the lesson of INC0010001 (in INC0010004 a responder also declined a pool bump, giving the reason that it would not help because the db was the bottleneck, not the pool) — [do-not-raise-pool]
- Never, stated as a rule: restart ledger-db-2 — reason not recorded; a responder gave the guidance to bounce the payments-api pool and not ledger-db-2 — [Connection leak on the payments-api side]
- Declined, not a rule: restart payments-api pods — the payments-sre primary on-call gave the reason that they would just reconnect into the same full db (INC0010001) — [do-not-restart-pool-when-db-is-full-or-slow]
- Declined, not a rule: restart the payments-api pool — the payments-sre primary on-call gave the reason that it would reconnect into the same slow queries (INC0010004) — [do-not-restart-pool-when-db-is-full-or-slow]
- Declined, not a rule: kill long-running queries — a responder gave the reason that they would retry straight back in — [do-not-kill-long-queries]
- Declined, not a rule: fail over the db (ledger-db-2 incident) — the reason given was that failover would drop in-flight writes too — [Connection leak on the payments-api side]
- Declined, not a rule: raise max_connections — a responder said that neither this nor failover felt right with connections at 97% — [Connection leak on the payments-api side]

## Appendix A. Why
- [acknowledge-page] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: not recorded.
- [check-recent-deploys] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: not recorded.
- [check-error-rate-and-load] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: not recorded.
- [check-other-jobs] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: not recorded.
- [check-storage-and-replication] (incidents: INC0010001, INC0010003, INC0010004) Why: not recorded.
- [check-connection-pattern] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: not recorded.
- [do-not-restart-pool-when-db-is-full-or-slow] (incidents: INC0010001, INC0010004; restarted in INC0010002) Why: on the step.
- [do-not-raise-pool] (incidents: INC0010001, INC0010004) Why: on the step.
- [do-not-kill-long-queries] (incidents: INC0010004) Why: on the step.
- [determine-cause] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: not recorded.
- [request-specialist-oncall] (incidents: INC0010001, INC0010004) Why: not recorded.
- [wait-and-monitor] (incidents: INC0010001, INC0010002, INC0010003, INC0010004) Why: for the monitor-only hold in INC0010003, a responder gave the reason that it was the recon batch; for watching before closing in INC0010001 and INC0010002, not recorded.
- [wait-and-monitor] gate on monitor-only (incidents: INC0010003) Why: a responder gave the reason that the load was the recon batch; why 20 minutes was chosen is not recorded.
- [Idle sessions from reporting-job] (incidents: INC0010001) Why: declines on the precedent; ending the sessions followed the cause recorded by the database engineering on-call as idle sessions from reporting-job; the follow-up with reporting owners: not recorded.
- [Connection leak on the payments-api side] (incidents: INC0010002) Why: failover decline on the precedent; restarting the payments-api pool and not restarting ledger-db-2: not recorded beyond a responder saying the pattern looked like the app side.
- [Scheduled recon-batch load] (incidents: INC0010003) Why: a responder gave the reason that it was the recon batch; the close code: not recorded.
- [Degraded payments-db storage] (incidents: INC0010004) Why: declines on the precedent; failover itself: not recorded beyond the degraded payments-db primary; storage provider ticket and dba request: not recorded.
- [Degraded payments-db storage] gate on failover (incidents: INC0010004) Why: a responder gave the reason that they were inside the settlement window, with failover not to go ahead until treasury-ops said so.

## Appendix B. Written procedures referred to
- INC0010002: a responder said the runbook gave two options, raise max_connections or fail over the db, and that neither felt right with connections at 97%. The runbook is not named, and the team did not follow it. Concerns [determine-cause] and [Connection leak on the payments-api side].
- INC0010001, INC0010003, INC0010004: none referred to. The deploy log was used in INC0010003 for [check-recent-deploys]; it is a record, not a procedure.

## Appendix C. Open questions
### The on-call responders (payments-sre)
- What tools, dashboards or commands were used for each check: [acknowledge-page], [check-recent-deploys] (beyond the deploy log), [check-error-rate-and-load], [check-other-jobs], [check-storage-and-replication], [check-connection-pattern], [wait-and-monitor].
- Why SEV2 or SEV1 was declared in INC0010001, INC0010002 and INC0010004, and what decided between them (Severity and communication).
- Why the database engineering or dba on-call was requested, and at what point ([request-specialist-oncall]).
- How the payments-api pool was restarted in INC0010002, and how the reporting-job sessions were ended in INC0010001 ([Connection leak on the payments-api side], [Idle sessions from reporting-job]).
- Whether the PagerDuty incident was resolved in INC0010001, INC0010002 and INC0010004 (Severity and communication, Closing).
- How long to watch before closing, and on what signal ([wait-and-monitor], Closing).
- Who received the status updates (Severity and communication).
- How others were requested to join in INC0010002 and INC0010003 (Roles).
- What signs tell the four precedents apart at [determine-cause]; the runbook states the records do not establish how to choose.
- Why a pool restart was right in INC0010002 but declined in INC0010001 and INC0010004, beyond the circumstances noted ([do-not-restart-pool-when-db-is-full-or-slow], [Connection leak on the payments-api side]).
- How the incident commander in INC0010004 was chosen and why (Roles).
- Roles to confirm: no role in the runbook is marked "(assumed)". The roles of responders other than the payments-sre primary on-call, the database engineering on-call, the dba on-call (INC0010004) and the incident commander (INC0010004) are not stated, including the responder who gave the guidance in INC0010002 ([Connection leak on the payments-api side]) and the responder who directed monitor-only in INC0010003 ([Scheduled recon-batch load], [wait-and-monitor]).
### A specialist team (database engineering, dba)
- What happened the last time the pool was raised ([do-not-raise-pool]).
- Why ledger-db-2 was not to be restarted ([Connection leak on the payments-api side]).
- Whether failover drops in-flight writes in general or only in INC0010002 ([Connection leak on the payments-api side]).
- Why storage latency degraded on the payments-db primary, and what the follow-up with the storage provider was ([Degraded payments-db storage]).
- What the runbook cited in INC0010002 is ([determine-cause]).
- What the dba on-call found after asking to confirm storage latency in INC0010004 ([Degraded payments-db storage]).
- How the failover was carried out ([Degraded payments-db storage]).
### The owner of the service or the business (payments, treasury-ops, reporting owners)
- What the settlement window is, when it applies, and whether treasury-ops approval is needed outside it ([Degraded payments-db storage]).
- Who at treasury-ops approves, and why the approval took as long as it did ([Degraded payments-db storage]).
- What authority the responder who directed monitor-only and no incident in INC0010003 had, and why the close code was "No resolution provided" ([Scheduled recon-batch load], [wait-and-monitor]).
- Why reporting-job leaves idle sessions, and what came of the follow-up with reporting owners ([Idle sessions from reporting-job]).
- Whether the leak in INC0010002 was fixed ([Connection leak on the payments-api side]).
- Which users or customers were affected in INC0010002, INC0010003 and INC0010004 (When it applies).
### Accounts that conflict
- INC0010001: the ticket description and the episode give different first-event times; pool-monitor gave payments-db at 94% where the KPI showed 96%; the work note puts the ending of sessions earlier than the chat shows it being done ([Idle sessions from reporting-job]).
- INC0010002: the guidance was posted twice; the close notes put recovery later than connections and error rate returned to normal; the episode description says above 90% while the critical threshold fired on was 95%; the payments-sre primary on-call said they opened the channel while the integration created it ([Connection leak on the payments-api side]).
- INC0010003: the directing message was posted twice; the ticket gives a later alert time than the KPI events; the ticket priority 3 - Moderate differs from monitoring severity high ([Scheduled recon-batch load]).
- INC0010004: error rate 6.4% in monitoring against 8% in chat and ticket; reporting-job is also written reporting_job; the ticket note gives a different failover start from the chat; the approval time appears only in chat ([Degraded payments-db storage]).
### The runbook against the brief
- [check-error-rate-and-load]: merges two checks. Error rate is shown in all four; a request or traffic volume check is shown in INC0010001, INC0010002 and INC0010003 only (INC0010004 records connection open rate and fraud-scoring volume instead), so 4 of 4 for the combined check is not supported.
- [check-storage-and-replication]: merges two checks. Storage or disk latency is shown in 3 of 4; replication is shown only in INC0010001.
- [check-connection-pattern]: the brief shows a connection pattern or session check in all four (session list in INC0010001, linear growth with idle sessions in INC0010002, the jump in INC0010003, flat connection open rate in INC0010004); the runbook gives 3 of 4.
- [do-not-restart-pool-when-db-is-full-or-slow]: merges a pod restart declined in INC0010001 with a pool restart declined in INC0010004.
- [request-specialist-oncall] and Roles: the condition "when the cause was not found" for the database engineering on-call is not recorded.
- [wait-and-monitor]: holding before closing is shown in INC0010001 and INC0010003; in INC0010002 a watch was stated at resolution; in INC0010004 no hold before closing is recorded. 4 of 4 is not supported for the hold.
- Roles (treasury-ops) and the Gate line of [Degraded payments-db storage]: missing the settlement window recorded with the approval, and the wait from the request until the approval.
- [Connection leak on the payments-api side]: names a person and gives the dba role to the responder who guided the restart; the brief does not state that responder's role in INC0010002.
- [Scheduled recon-batch load]: "storage latency fine"; the brief records that storage latency was checked but not the result.
- Severity and communication, Closing: resolving the PagerDuty incident is recorded only in INC0010003.

## Appendix D. Coverage and gaps
- Detection: shown. All four started with an ITSI KPI threshold event, the ticket, PagerDuty page on payments-sre and channel were created automatically. Partly: in INC0010002 the first signal preceded the page with nothing recorded happening in between.
- Triage: shown partly. The checks and their results are shown; the tools, dashboards and commands are not, and the reasons for severity choices are not recorded.
- Mitigation: shown partly. The actions taken (ending sessions, restarting the pool, failover, no action) and declines are shown; the commands and consoles are not.
- Verification: shown partly. Recovery of signals is shown in all four; a recovery criterion is recorded only in INC0010001 (stable for 15 min) and INC0010004 (error rate under 0.5%).
- Communication: shown partly. Two status updates are shown in INC0010001, INC0010002 and INC0010004 and none in INC0010003; recipients are not stated; no customer-facing communication is recorded, so whether none was sent or the records do not show cannot be told.
- Follow-up: shown partly. Problem records were linked in INC0010001, INC0010002 and INC0010004; follow-ups are recorded in INC0010001 (reporting owners) and INC0010004 (storage provider ticket); a lesson is recorded only in INC0010001; INC0010002 records none and INC0010003 follow-ups are not in the records.
- What this runbook needed that the brief did not give: the tools and commands for every check and action; signs to choose between precedents at [determine-cause]; the rule for SEV1 against SEV2; when to request the database engineering or dba on-call; how the pool restart, session ending and failover are done; the settlement window and the treasury-ops approver; status update recipients; how long to watch before closing; the authority for not declaring an incident; close code choice; why the declines in one incident did not apply in another.
