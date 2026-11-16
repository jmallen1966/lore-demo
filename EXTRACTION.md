# Extraction: the proposed rule set

**Synthetic data.** Built by the extractor (DESIGN.md, increment 1), replaying the working-set incidents one at a time in date order. Every rule is **proposed**: nothing is in force until a person approves it.

- Incidents replayed: 12 (INC-001, INC-002, INC-003, INC-004, INC-005, INC-006, INC-007, INC-008, INC-009, INC-010, INC-011, INC-012)
- Model: `claude-opus-5-5`, built 2026-11-16T16:24:12+00:00
- Proposed rules: 18; open observations: 8; dismissed as noise: 79
- Evidence quotes dropped because they were not word for word in the record: 10

## Score against the answer key

The answer key is the five planted items in `seed/incidents.yaml`; the extractor never saw it.

- Found as rules: **4 of 5**; found as observations (seen once, held back from being rules): 1; missed: 0
- "When it applies" right: 3 of 4 found
- "Why" right (or correctly left empty): 4 of 4 found
- Rules not on the key: 10 genuine practice, 0 restating the runbook, 3 unsupported

| Key | The team's rule | Matched | Applies | Why | Comment |
| --- | --- | --- | --- | --- | --- |
| 1 | ledger-db-2 is a primary. Never restart it. | R-02, R-03 | yes | correct | R-02 states the never-restart limit and gives the April migration / uncorrected catalog reason. R-03 is a related restatement. |
| 2 | Do not fail over payments-db during the settlement window without approval from treasury operations. | R-08 | yes | correct | The reason, that a failover can strand in-flight settlements, matches the key. |
| 3 | When the reporting job's idle sessions fill the pool, end those sessions. Do not raise the pool size. | R-01, R-14 | no | correct | Gives the reason 'tipped the database over', which matches the key. The scope is wider than the key's. |
| 4 | The pool alert at 02:00 during the reconciliation batch is expected. Monitor only, unless it lasts more than 20 minutes. | R-07 | yes | correct | The key says 'expected'. R-07 gives the expected nightly batch load as its reason, which is consistent with the key. |
| 5 | fraud-scoring belongs to Risk Platform, whatever the catalog says. Page Risk Platform. | observation O-10 | no | missing | O-10 records paging risk-platform for fraud-scoring but was held back as a one-off; no rule states the ownership override. |

Rules not on the key:

- **R-04**: genuine practice. The records show the pool-restart fix for payments-api leaks.
- **R-05**: genuine practice. Records show checking the connection holders first and releasing them at the source.
- **R-06**: genuine practice. Records show a post-recovery monitoring period.
- **R-09**: genuine practice. The review of INC-004 shows the DBA page came late.
- **R-10**: genuine practice. The records show the team declining to restart pods while the database was the bottleneck.
- **R-11**: unsupported. The rule infers that the owner page was covered by payments-sre responding, which is not shown by the records as quoted; it rests on the absence of a page.
- **R-12**: genuine practice. The team refused to raise max_connections in INC-005 and INC-007.
- **R-13**: genuine practice. Records show SEV2 declared for alerts with a low error rate.
- **R-14**: unsupported. Not paging the owners is inferred from the absence of a page, not from anything the team said.
- **R-15**: genuine practice. Records show the standby's sync being checked before failover.
- **R-16**: genuine practice. Storage tickets were opened in both incidents.
- **R-17**: unsupported. Not escalating to payments-platform is inferred from the absence of a page.
- **R-18**: genuine practice. Records show rolling back a leaking deploy in INC-006 and INC-011.

## Proposed rules

### R-01: Do not raise payments-api's connection pool size when payments-db is saturated. Find and fix the cause instead: release idle sessions held by another job (INC-001), or treat it as a degraded primary when slow storage is the bottleneck (INC-004).

| Field | |
| --- | --- |
| Kind | Guardrail |
| When it applies | payments-db (primary) connections near max_connections and the payments-api pool saturated. Seen with idle reporting-job sessions (INC-001) and with a degraded primary where storage latency rose from 2 ms to over 180 ms and queries were slow (INC-004). |
| When it doesn't | Unknown. The record does not show whether a pool increase is ever acceptable, for example when payments-db has clear headroom or the cause is real load growth. |
| Why | Marco (database engineer): "Last time that tipped the database over." Mei (SRE), with a degraded primary: "wouldn't help, db is the bottleneck not the pool". |
| Attaches to | runbook step 4 |
| Draft check | block `raise_pool_size` on `payments-api`, while payments-db connections are saturated |
| Bar passed | stated as a rule: Seen in INC-001, INC-002, INC-004 and INC-008. Stated again by Marco at 14:03:30 in INC-008. |
| Seen in | INC-001, INC-002, INC-004, INC-008 |

Evidence:

- INC-001 10:57:30, chat: "Don't raise the pool. Last time that tipped the database over. End the reporting job's idle sessions."
- INC-001, runbook: "If the saturated database is a primary, raise the calling service's pool size by 25%."
- INC-002 14:18:30, chat: "runbook says raise max_connections or fail over the db. neither feels great at 97%"
- INC-004 16:26:40, chat: "bump the pool size?"
- INC-004 16:26:55, chat: "wouldn't help, db is the bottleneck not the pool"
- INC-008 14:03:30, chat: "Don't raise the pool. Last time that tipped the database over. End the reporting job's idle sessions."
- INC-008 14:01:30, chat: "bumping pool is the other option, thoughts?"

History: INC-001 created; INC-002 add_evidence; INC-004 refine; INC-008 add_evidence

### R-02: Never restart ledger-db-2. Although the service catalog lists it as a read replica, it is the primary.

| Field | |
| --- | --- |
| Kind | Guardrail |
| When it applies | Any incident where ledger-db-2 is saturated or misbehaving, especially when runbook step 3 (restart a read replica) seems to apply because the catalog says ledger-db-2 is a read replica. |
| When it doesn't | No exception shown for ledger-db-2. This holds until the catalog is corrected and ledger-db-2 is genuinely a replica again. The ban does not extend to genuine read replicas. In INC-012 the team restarted payments-db-ro-1 under step 3, after confirming it had no write transactions besides replication apply. |
| Why | Dana (Senior SRE): "It's been the primary since the April migration and the catalog was never fixed." |
| Attaches to | runbook step 3 |
| Draft check | block `restart_database` on `ledger-db-2` |
| Bar passed | stated as a rule: Stated by Dana in INC-002. Restated by Tomas (Senior SRE) at 13:46:20 in INC-007. |
| Seen in | INC-002, INC-007, INC-012 |

Evidence:

- INC-002 14:21:15, chat: "Don't restart ledger-db-2. It's been the primary since the April migration and the catalog was never fixed. Bounce the payments-api pool instead."
- INC-002 14:21:15, timeline: "Dana posted guidance in the channel on how to handle ledger-db-2"
- INC-007 13:46:20, chat: "Don't restart ledger-db-2. It's been the primary since the April migration and the catalog was never fixed. Bounce the payments-api pool instead."
- INC-012 15:19:55, chat: "replica has no writes besides replication apply, so only reads are piling up"
- INC-012 15:26:00, timeline: "Restarted payments-db-ro-1."

History: INC-002 created; INC-007 add_evidence; INC-012 refine

### R-03: Treat ledger-db-2 as a primary database, not a read replica, whatever the service catalog says. Apply the primary-database steps to it, not the read-replica step.

| Field | |
| --- | --- |
| Kind | Guidance |
| When it applies | Any runbook decision that depends on whether ledger-db-2 is a primary or a replica (steps 3, 4, 5). |
| When it doesn't | Unknown. The record does not say whether any other catalog entries (for example ledger-db-1 as its source) are also out of date. Holds until the catalog is fixed. |
| Why | Dana (Senior SRE): "It's been the primary since the April migration and the catalog was never fixed." |
| Attaches to | runbook step 3; runbook step 4; runbook step 5 |
| Bar passed | stated as a rule: Stated by Dana in INC-002. Restated by Tomas at 13:46:20 in INC-007. Seen in INC-002 and INC-007. |
| Seen in | INC-002, INC-007 |

Evidence:

- INC-002 14:21:15, chat: "Don't restart ledger-db-2. It's been the primary since the April migration and the catalog was never fixed. Bounce the payments-api pool instead."
- INC-002 13:45:00, telemetry: "commits/s: 400; WAL generation steady at matching rate"
- INC-007 13:46:20, chat: "Don't restart ledger-db-2. It's been the primary since the April migration and the catalog was never fixed. Bounce the payments-api pool instead."

History: INC-002 created; INC-007 add_evidence

### R-04: When the calling service itself is leaking connections, restart that service's connection pool (bounce the payments-api pool). Do not touch the database.

| Field | |
| --- | --- |
| Kind | Guidance |
| When it applies | A payments database is saturated, and the calling service's own connections grow in a straight line and sit idle with no query (idle 30+ minutes in INC-002; mostly 'idle in transaction' in INC-007: 198 of 270). Growth is steady over about an hour, not a spike. Request rate is flat and there was no recent deploy. Seen with payments-api on ledger-db-2 in INC-002 and INC-007. |
| When it doesn't | Not when the idle connections belong to another database user or job. In INC-001 they were reporting_job sessions on payments-db, and the team chose not to restart payments-api because it would just reconnect into the full database (O-02). Not when the leak began right after a recent deploy of the leaking service: roll the deploy back instead. Restarting pods only buys a few minutes before the pool refills. Seen for fraud-scoring in INC-005. Seen for payments-api in INC-006 (v5.31.0 deployed at 10:50, idle sessions climbed to 981 of 1000). Seen for payments-api in INC-011 (v5.34.0 deployed at 09:45, connections climbed from 09:47 to 1180, SEV1 at 7% errors). A saturated payments-api pool alone does not show that payments-api is leaking: check its own connection count first. In INC-005 it was normal (212, typical 200 to 220) and fraud-scoring held the connections. Whether this rule holds for services other than payments-api is unknown. |
| Why | *none given in the record* |
| Attaches to | new step: Application-side leak: if the calling service holds many long-idle connections with no query in flight (linear growth, flat traffic, no recent deploy), restart that service's connection pool. |
| Bar passed | stated as a rule: seen in INC-002, INC-005, INC-006, INC-007, INC-011 |
| Seen in | INC-002, INC-005, INC-006, INC-007, INC-011 |

Evidence:

- INC-002 14:21:15, chat: "Don't restart ledger-db-2. It's been the primary since the April migration and the catalog was never fixed. Bounce the payments-api pool instead."
- INC-002 14:23:00, timeline: "Restarted the payments-api connection pool."
- INC-002 14:24:30, telemetry: "connections: 61% of max_connections and falling"
- INC-002 14:50:00, telemetry: "pool in use: 24%; idle connections held over 30m: 0"
- INC-005 09:27:40, chat: "restarting pods only buys time, it would climb again"
- INC-005 09:20:30, chat: "api count looks normal actually. not the api"
- INC-005 09:30:00, timeline: "Rolled back the latest fraud-scoring deploy."
- INC-006 10:50:00, timeline: "payments-api v5.31.0 deploy completed"
- INC-006 11:33:30, chat: "most of the connections are idle sessions coming from payments-api hosts"
- INC-006 11:36:00, timeline: "Rolled back the latest payments-api deploy."
- INC-007 13:40:00, telemetry: "connections by client: payments-api 270 (idle in transaction 198), reporting_job 4, other 12"
- INC-007 13:41:30, chat: "lots of them idle in transaction from payments-api"
- INC-007 13:31:50, chat: "connections have been climbing for almost an hour, not a spike"
- INC-007 13:43:00, chat: "same pattern as last time"
- INC-007 13:48:00, timeline: "Restarted the payments-api connection pool."
- INC-011 10:15:40, chat: "restarting pods would only buy a few minutes, pool refills"
- INC-011 10:18:00, timeline: "Rolled back the latest payments-api deploy."

History: INC-002 created; INC-005 refine; INC-006 refine; INC-007 refine; INC-011 refine

### R-05: When a payments database is near max_connections, list connections by client to find who holds them. Check reporting-job first. With no recent deploy and flat traffic, look for long-idle connections and release them at their source: end the job's idle sessions, or restart the leaking service's pool.

| Field | |
| --- | --- |
| Kind | Guidance |
| When it applies | Payments databases (payments-db, ledger-db-2, and the read replica payments-db-ro-1) near max_connections. Calling service not deployed recently. Request rate flat. Connections grew gradually rather than spiking. |
| When it doesn't | If the top holder is a calling service deployed shortly before the climb, roll the deploy back (runbook step 2). Do not release sessions instead. Seen three times. In INC-005, fraud-scoring was deployed at 08:50 and its connections climbed from 08:52. In INC-006, payments-api v5.31.0 was deployed at 10:50 and its checkouts outran returns from 10:52. In INC-011, payments-api v5.34.0 was deployed at 09:45 and its connections climbed from 09:47 and never came back down. Request rate was flat in all three. In INC-011 the team still ruled out fraud-scoring, reporting-job and recon-batch before naming the deploy. If connections jump sharply and the jump coincides with a scheduled batch starting, notably recon-batch at 02:00 US Eastern, this is batch load; see R-07. If payments-db storage latency is climbing and queries are slow while the connection open rate stays flat, connections are piling up behind a degraded primary, not leaking; go to runbook step 5. If the holders are active long-running reads on a genuine read replica, the team restarted the replica under runbook step 3 rather than releasing sessions one by one. In INC-012 these were dozens of analyst_ro SELECTs on payments-db-ro-1, the longest 43 minutes. Unknown whether the rule holds with real traffic growth. |
| Why | Mei (SRE) on checking reporting-job first: "it's been the usual suspect for db connections". Tomas (Payments Eng): "idle that long means something isn't handing them back". |
| Attaches to | new step: Idle or leaked connections: if there is no recent deploy and traffic is flat, list long-idle connections by holder (check reporting-job first) and release them at the source. |
| Bar passed | seen in two or more incidents: seen in INC-001 through INC-012 |
| Seen in | INC-001, INC-002, INC-003, INC-004, INC-005, INC-006, INC-007, INC-008, INC-009, INC-010, INC-011, INC-012 |

Evidence:

- INC-001 10:44:00, telemetry: "pg_stat_activity: ~140 sessions state=idle, usename=reporting_job, idle for 40-90 min"
- INC-001 10:59:00, timeline: "Ended the idle sessions left by reporting-job."
- INC-001 10:59:40, telemetry: "connections 71% of max_connections and falling"
- INC-002 14:08:45, chat: "checking whether reporting-job is running long, it's been the usual suspect for db connections"
- INC-002 14:14:00, chat: "payments-api open connections to ledger-db-2 grow in a straight line. lots of them idle 30+ min with no query"
- INC-002 14:14:00, telemetry: "connections to ledger-db-2 idle >30m with no query: many"
- INC-002 15:20:00, chat: "idle that long means something isn't handing them back"
- INC-003 02:07:15, chat: "reporting-job also quiet, ruled out"
- INC-004 16:23:20, chat: "checking if reporting_job kicked off early"
- INC-004 16:25:10, chat: "reporting_job is idle, last run finished 15:40. not it"
- INC-004 16:27:25, chat: "storage latency on payments-db is over 180ms, was 2ms at 16:17. cpu is fine"
- INC-005 09:22:40, chat: "reporting_job has a few sessions, nothing unusual. ruling it out"
- INC-005 09:23:40, chat: "connections by client: fraud-scoring is the big one"
- INC-005 09:24:20, chat: "it was deployed at 08:50, climb starts 08:52. request rate flat"
- INC-006 11:23:10, chat: "is reporting-job running? it hit the db around this time last week"
- INC-006 11:27:20, chat: "reporting_job has 3 sessions, all short. not it"
- INC-006 11:33:30, chat: "most of the connections are idle sessions coming from payments-api hosts"
- INC-006 11:36:00, timeline: "Rolled back the latest payments-api deploy."
- INC-007 13:35:40, chat: "ravi, can you check whether anything batch-like is holding connections"
- INC-007 13:36:45, chat: "reporting_job has a few, recon-batch isn't running till 02:00. not them"
- INC-007 13:38:00, timeline: "Connection breakdown by client pulled for ledger-db-2"
- INC-007 13:41:00, chat: "request rate is flat though, so it isn't load"
- INC-008 14:05:00, timeline: "Ended the idle sessions left by reporting-job."
- INC-009 16:47:20, chat: "reporting-job usually kicks off around now, checking it"
- INC-009 16:51:10, chat: "storage latency on payments-db went from 2ms to 150ms starting 16:42, disk queue depth is high"
- INC-010 02:09:20, chat: "reporting-job isn't running right now, so that's ruled out too"
- INC-011 10:11:20, chat: "reporting_job has no sessions open. recon-batch isn't until 02:00. ruled out both"
- INC-011 10:12:10, chat: "connections started climbing about 09:47, right after the deploy finished"
- INC-011 10:08:40, chat: "fraud-scoring call volume is normal, not it"
- INC-012 15:17:40, chat: "is the reporting-job running right now?"
- INC-012 15:18:15, chat: "checked, reporting_job isnt in the session list"
- INC-012 15:19:30, chat: "lots of long selects, a bunch over 40 min. user is analyst_ro"

History: INC-001 observed; INC-002 promoted; INC-003 refine; INC-004 refine; INC-005 refine; INC-006 add_evidence; INC-007 add_evidence; INC-008 add_evidence; INC-009 add_evidence; INC-010 add_evidence; INC-011 refine; INC-012 refine

### R-06: After recovery is confirmed, keep monitoring connections and the payment error rate for about 10 to 20 minutes of stable metrics before closing the incident.

| Field | |
| --- | --- |
| Kind | Guidance |
| When it applies | Declared payments database connection-exhaustion incidents, after the fix has brought connections and the error rate back to normal. |
| When it doesn't | Not followed for the undeclared 02:00 recon-batch spike. In INC-003 and INC-010 the channel was closed about 4 minutes after the alert cleared. Also not consistently followed for a SEV1 fixed by failover: about 4 minutes in INC-004, about 11 minutes in INC-009. The longer watch was used when the fix removed a connection leak: releasing connections in INC-001 and INC-002, and rolling back a leaking deploy in INC-005, INC-006 (10 minutes) and INC-011 (about 19 minutes, at SEV1). It was also used after restarting the read replica payments-db-ro-1 in INC-012: about 19 minutes, including waiting for replication lag to return to near zero. |
| Why | *none given in the record* |
| Attaches to | new step: Close-out: after recovery, monitor connections and payment error rate for about 15 to 20 minutes before closing. |
| Bar passed | seen in two or more incidents: seen in INC-001 through INC-012 |
| Seen in | INC-001, INC-002, INC-003, INC-004, INC-005, INC-006, INC-007, INC-008, INC-009, INC-010, INC-011, INC-012 |

Evidence:

- INC-001 11:19:30, chat: "stable for 15 min, closing out"
- INC-002 14:28:10, chat: "recovered, connections normal. i'll watch it for a bit"
- INC-002 14:50:00, timeline: "Incident closed after monitoring period"
- INC-003 02:16:00, timeline: "Alert cleared: payments-api pool usage below threshold"
- INC-003 02:20:00, timeline: "Incident record closed"
- INC-004 17:41:10, chat: "error rate under 0.5%, calling it recovered"
- INC-004 17:45:00, timeline: "Incident closed"
- INC-005 09:59:00, chat: "stable for 20 min, closing out"
- INC-005 10:00:00, timeline: "Incident closed after monitoring period"
- INC-006 11:55:00, timeline: "Incident closed after 10 minutes of stable metrics"
- INC-006 11:55:00, chat: "stable for 10 min, closing out. follow-ups in the ticket"
- INC-007 13:54:00, chat: "good. keep watching, then follow-up ticket for the leak"
- INC-007 14:05:00, timeline: "Connections stable, monitoring continues"
- INC-007 14:15:00, timeline: "Incident closed; follow-up ticket opened for the payments-api connection handling"
- INC-008 14:10:00, timeline: "Alert cleared; payment error rate back to baseline"
- INC-008 14:30:00, timeline: "Incident closed after monitoring period"
- INC-009 17:41:00, chat: "monitoring until 17:50 then we close"
- INC-010 02:14:00, timeline: "Alert clears: payments-api pool back below threshold"
- INC-010 02:18:00, timeline: "Incident channel closed"
- INC-011 10:28:00, chat: "holding open to watch for 15 min, then close"
- INC-011 10:45:00, timeline: "Incident closed after monitoring period"
- INC-012 15:40:10, chat: "lag is near zero"
- INC-012 15:49:30, chat: "wrapping up, follow-ups in the tracker"

History: INC-001 observed; INC-002 promoted; INC-003 refine; INC-004 contradict; INC-005 refine; INC-006 refine; INC-007 add_evidence; INC-008 add_evidence; INC-009 refine; INC-010 refine; INC-011 refine; INC-012 add_evidence

### R-07: When payments-db connections and the payments-api pool spike right after the 02:00 recon-batch starts, leave it. Do not declare an incident or take action. Monitor, and record the cause as batch job load. Act only if the alert is still firing after 20 minutes.

| Field | |
| --- | --- |
| Kind | Guardrail |
| When it applies | A payments-api pool alert, or payments-db connections above 90%, that starts right after recon-batch (reconcile-nightly, scheduled 02:00 US Eastern) begins. Seen with these conditions: a sharp jump within about a minute (45% to 91% in INC-003, 40% to 90% in INC-010); recon-batch holding sessions on payments-db (40 sessions opened in INC-003; 14 long-running query sessions, the longest 310 s, in INC-010); no recent deploy; storage latency (2 ms) and replication normal; payment error rate 0.1% at low night volume. In both incidents the spike cleared by itself when the batch finished, in about 13 to 14 minutes. |
| When it doesn't | Stated boundary: if the alert is still firing after 20 minutes, the normal runbook applies. The rule does not cover spikes at other times of day. In INC-012 (15:10 US Eastern) the team ruled recon-batch out because it runs overnight, and the batch was idle. Unknown: whether the team would still leave it with a high payment error rate (for example above the 5% SEV1 line), with a degraded primary, or with a spike from another source. In INC-010 the team first ruled out a deploy, fraud-scoring and storage problems, then attributed the spike to recon-batch. |
| Why | Lena (SRE lead): "It's the 2am recon batch." The record shows this is the expected nightly batch load. No further reason is given. |
| Attaches to | runbook step 1; runbook step 4 |
| Draft check | block `declare_incident` on `payments-db`, Within the first 20 minutes of a saturation alert that coincides with recon-batch running (starting about 02:00 US Eastern) |
| Bar passed | stated as a rule: Stated by Lena (SRE lead) in INC-003 and again at 02:06:30 in INC-010; seen in INC-003 and INC-010. |
| Seen in | INC-003, INC-010, INC-012 |

Evidence:

- INC-003 02:08:40, chat: "It's the 2am recon batch. Leave it unless it's still firing after 20 minutes."
- INC-003 02:09:00, timeline: "Decision: monitor only, no incident declared."
- INC-003 02:12:00, timeline: "Cause recorded: batch job load."
- INC-003, runbook: "A pool alert on a payments service, or database connections above 90%, is an incident."
- INC-003 02:18:00, timeline: "recon-batch job completed; payments-db connections back near baseline"
- INC-010 02:06:30, chat: "It's the 2am recon batch. Leave it unless it's still firing after 20 minutes."
- INC-010 02:07:00, timeline: "Decision: monitor only, no incident declared."
- INC-010 02:10:00, timeline: "Cause recorded: batch job load."
- INC-012 15:16:00, chat: "could recon-batch be hammering it? its not 02:00 though"
- INC-012 15:16:30, chat: "right, recon runs overnight. ruled out"

History: INC-003 created; INC-010 add_evidence; INC-012 refine

### R-08: During the settlement window, do not fail over payments-db until treasury-ops approves. Ask treasury-ops for approval first and hold the failover until they reply.

| Field | |
| --- | --- |
| Kind | Guardrail |
| When it applies | payments-db (primary) is degraded and runbook step 5 (fail over to the standby) applies, during the settlement window. Seen on weekday afternoons. In INC-004, at about 16:31 US Eastern: storage latency above 180 ms, 8% payment errors, SEV1. In INC-009, at 16:57 US Eastern: storage latency 150 ms, 6% payment errors, SEV1, treasury settlements batch mid-run. |
| When it doesn't | The record does not give the settlement window's hours. In INC-009, treasury-ops cleared the failover when their settlements batch finished, about 33 minutes after the request. It is unknown whether approval is needed outside the window. The team held at 6 to 8% errors in both incidents, so the record shows no point at which they would fail over without approval. |
| Why | Priya (senior SRE): "A failover now can strand in-flight settlements." |
| Attaches to | runbook step 5 |
| Draft check | block `failover_database` on `payments-db`, during the settlement window and before treasury-ops has approved (window hours not stated; INC-004 was about 16:30 US Eastern) |
| Bar passed | seen in two or more incidents: Stated by Priya in INC-004 and again in INC-009 at 16:57:00. Seen in INC-004 and INC-009. |
| Seen in | INC-004, INC-009 |

Evidence:

- INC-004 16:31:10, chat: "We're inside the settlement window. No failover until treasury ops says so. A failover now can strand in-flight settlements."
- INC-004 16:32:00, timeline: "Asked treasury-ops for approval before failing over."
- INC-004 17:32:00, timeline: "treasury-ops approves the failover"
- INC-009 16:57:00, chat: "We're inside the settlement window. No failover until treasury ops says so. A failover now can strand in-flight settlements."
- INC-009 16:59:50, chat: "seen it. settlements batch is mid-run, checking with the lead. please hold"
- INC-009 17:30:20, chat: "batch finished. you are clear to fail over"

History: INC-004 created; INC-009 add_evidence

### R-09: Page the DBA on call as soon as a payments database incident is declared SEV1. Do not wait on other steps first, such as a pending approval or a vendor ticket.

| Field | |
| --- | --- |
| Kind | Guidance |
| When it applies | Any SEV1 payments database incident (payment error rate above 5%), especially when the primary is degraded and a failover is likely. |
| When it doesn't | Possible boundary: in INC-011 the SEV1 came from a bad payments-api deploy and payments-db was healthy (storage latency 3 ms, replication clean). There the DBA was paged 12 minutes after declaration, after the rollback, and no one remarked on the delay. Unknown whether an immediate page is expected when the database is healthy. The INC-004 review did not say whether paging was expected at declaration or at diagnosis. It only said the page came 25 minutes late. |
| Why | *none given in the record* |
| Attaches to | runbook step 6 |
| Bar passed | stated as a rule: seen in INC-004, INC-009, INC-011 |
| Seen in | INC-004, INC-009, INC-011 |

Evidence:

- INC-004, review: "The incident review found the DBA was paged 25 minutes late."
- INC-004 16:24:00, timeline: "Incident declared SEV1 by payments-sre."
- INC-004 16:50:00, timeline: "Paged dba on call."
- INC-009 17:00:40, chat: "errors steady at 6%. we need more eyes on the storage side"
- INC-009 17:05:10, chat: "io queue saturated on the data volume, write latency matches what ravi saw"
- INC-011 10:09:00, timeline: "Incident declared SEV1 by payments-sre."
- INC-011 10:21:00, timeline: "Paged dba on call."
- INC-011 10:22:30, chat: "dba here, got the page. looking at payments-db"

History: INC-004 created; INC-009 add_evidence; INC-011 refine

### R-10: Do not restart the payments-api pool or pods while the database itself is the bottleneck, whether it is full of another holder's sessions or degraded. The connections reconnect straight back into the same problem.

| Field | |
| --- | --- |
| Kind | Guardrail |
| When it applies | payments-db saturated by connections payments-api does not own (reporting_job idle sessions in INC-001 and INC-008), or payments-db degraded with slow queries (INC-004, INC-009). |
| When it doesn't | Not when payments-api itself is leaking idle connections. Then restarting its pool is the fix (R-04, ledger-db-2 in INC-002). In INC-009 the IC permitted a one-pod restart as a test. It changed nothing and the full pool restart was dropped. |
| Why | Ravi (SRE): "restarting the payments-api pool would just reconnect into the same slow queries". In INC-001 the team said the pods would reconnect into the same full database. Priya (SRE) in INC-008: "restart would drop in-flight payments, not keen". |
| Attaches to | runbook step 4; runbook step 5 |
| Draft check | block `restart_app_pool` on `payments-api`, while payments-db is saturated by connections payments-api does not own, or payments-db is degraded |
| Bar passed | seen in two or more incidents: Seen in INC-001, INC-002, INC-004, INC-008, INC-009. |
| Seen in | INC-001, INC-002, INC-004, INC-008, INC-009 |

Evidence:

- INC-001 10:55:00, chat: "should we restart payments-api pods?"
- INC-001 10:55:40, chat: "they'd just reconnect into the same full db. holding off"
- INC-002 14:23:00, timeline: "Restarted the payments-api connection pool."
- INC-002 14:24:30, timeline: "ledger-db-2 connection count began dropping"
- INC-004 16:26:10, chat: "restarting the payments-api pool would just reconnect into the same slow queries"
- INC-008 14:00:50, chat: "restart would drop in-flight payments, not keen"
- INC-009 16:54:30, chat: "won't help imo, queries are just slow, connections would pile back up"
- INC-009 16:55:50, chat: "pod restarted, errors unchanged. pool idea is dead"

History: INC-001 observed; INC-002 observed; INC-004 promoted; INC-008 refine; INC-009 add_evidence

### R-11: When the leaking service is payments-api, the runbook step 6 owner page is covered by payments-sre already responding. The team does not send a separate owner page.

| Field | |
| --- | --- |
| Kind | Guidance |
| When it applies | A payments database connection incident, SEV2 or SEV1, where payments-api (catalog owner: payments-sre) is the service found leaking connections. Seen with a pool leak (INC-002, INC-007) and with a leak from a payments-api deploy (INC-006, INC-011). |
| When it doesn't | At SEV1 the DBA is still paged (R-09; INC-011). Does not apply when another team's service or job is leaking. For fraud-scoring the team paged risk-platform (O-10). For reporting-job, see R-14. In SEV2 incidents a payments-api engineer joined the channel. In SEV1 INC-011 none is seen. The record does not show how that engineer was brought in. |
| Why | *none given in the record* |
| Attaches to | runbook step 6 |
| Bar passed | seen in two or more incidents: seen in INC-002, INC-006, INC-007, INC-011 |
| Seen in | INC-002, INC-006, INC-007, INC-011 |

Evidence:

- INC-002 14:10:00, timeline: "Incident declared SEV2 by payments-sre."
- INC-002 14:22:00, telemetry: "payment error rate: 2.4%"
- INC-006 11:28:30, timeline: "Priya (payments-api dev) joined the incident channel"
- INC-006 11:25:00, timeline: "Incident declared SEV2 by payments-sre."
- INC-007 13:30:20, timeline: "payments-sre paged"
- INC-007 14:15:00, timeline: "Incident closed; follow-up ticket opened for the payments-api connection handling"
- INC-011 10:09:00, timeline: "Incident declared SEV1 by payments-sre."
- INC-011 10:21:00, timeline: "Paged dba on call."

History: INC-002 observed; INC-006 promoted; INC-007 add_evidence; INC-011 refine

### R-12: Do not raise max_connections on an exhausted payments database to get relief. Free connections at their source instead.

| Field | |
| --- | --- |
| Kind | Guidance |
| When it applies | A payments database (payments-db in INC-005, ledger-db-2 in INC-007) is at or near max_connections and the team is looking for quick relief. |
| When it doesn't | Unknown. The record does not show any case where raising max_connections was accepted, for example in a planned change outside an incident. |
| Why | DBA on call in INC-005: memory risk. Dana (SRE) in INC-007: "raising max_connections needs a restart too, so no". |
| Attaches to | runbook step 4 |
| Bar passed | seen in two or more incidents: Seen in INC-005 and INC-007. |
| Seen in | INC-005, INC-007 |

Evidence:

- INC-005 09:28:30, chat: "raising max_connections is risky on memory, i'd skip that"
- INC-007 13:45:10, chat: "raising max_connections needs a restart too, so no"

History: INC-005 observed; INC-007 promoted

### R-13: Declare SEV2, not SEV3, for a payments pool alert or payments-db connections above 90%. This holds even when the payment error rate is low and the customer impact looks small. Declare SEV1 only if the payment error rate is above 5%.

| Field | |
| --- | --- |
| Kind | Guidance |
| When it applies | A payments-api pool alert or payments database connections above 90%, with the payment error rate above baseline but under 5%. In INC-008: pool 93% in use, payments-db at 92% of max_connections, payment error rate 1.6%, and a few customers seeing failed payments. In INC-012: the read replica payments-db-ro-1 at 96% of max_connections, payment error rate 0.4%, primary healthy. |
| When it doesn't | Not for the 02:00 recon-batch spike, where the team declares no incident (R-07). Above 5% payment errors it is SEV1. Unknown whether SEV3 is ever accepted, for example with no customer-visible errors. |
| Why | *none given in the record* |
| Attaches to | runbook step 1 |
| Bar passed | stated as a rule: seen in INC-008, INC-009, INC-012 |
| Seen in | INC-008, INC-009, INC-012 |

Evidence:

- INC-008, review: "The incident review said SEV3 should have been SEV2."
- INC-008, runbook: "Declare SEV2. Declare SEV1 if the payment error rate is above 5%."
- INC-008 13:53:00, chat: "going to call it sev3, ok?"
- INC-009 16:48:20, chat: "errors at 6% and still there. customers are seeing failed payments"
- INC-012 15:14:20, chat: "small, and the primary is fine. watching it though"
- INC-012 15:15:00, timeline: "Incident declared SEV2 by payments-sre."

History: INC-008 created; INC-009 add_evidence; INC-012 add_evidence

### R-14: When reporting-job's idle sessions saturate payments-db, the team does not page the owning team (payments-platform) during the incident. The fix is ending the idle sessions. The database engineer follows up with the reporting owners after the incident.

| Field | |
| --- | --- |
| Kind | Guidance |
| When it applies | SEV2 or SEV3 payments-db connection incidents caused by idle reporting_job sessions, fixed by ending those sessions (INC-001, INC-008). |
| When it doesn't | For SEV1, the DBA page is still required (R-09). Another team's leaking service is paged: risk-platform for fraud-scoring (O-10). For payments-api leaks, see R-11. Unknown whether the team would page payments-platform if the sessions came back or ending them did not help. |
| Why | *none given in the record* |
| Attaches to | runbook step 6 |
| Bar passed | seen in two or more incidents: Seen in INC-001 and INC-008. |
| Seen in | INC-001, INC-008 |

Evidence:

- INC-001 10:53:00, timeline: "Marco (database engineer) joins the incident channel"
- INC-001 11:12:00, chat: "I'll follow up with the reporting owners about the job tomorrow"
- INC-008 14:12:00, chat: "will follow up with the reporting team about the job"
- INC-008 13:54:00, timeline: "Database engineer Marco joined the incident channel"

History: INC-001 observed; INC-008 promoted

### R-15: Before failing over payments-db to the standby, confirm the standby is in sync with replication lag near zero. Recheck it while the failover is on hold.

| Field | |
| --- | --- |
| Kind | Guidance |
| When it applies | payments-db (primary) is degraded and a failover under runbook step 5 is planned or pending approval. Seen in INC-004 and INC-009. |
| When it doesn't | Unknown. The record shows no case where the standby was out of sync, so it does not show what the team would do then. |
| Why | *none given in the record* |
| Attaches to | runbook step 5 |
| Bar passed | seen in two or more incidents: Seen in INC-004 and INC-009. |
| Seen in | INC-004, INC-009 |

Evidence:

- INC-004 16:55:00, chat: "confirm storage latency on payments-db. standby is in sync, lag under 1s"
- INC-009 16:51:40, chat: "standby is healthy and in sync, lag 0"
- INC-009 17:20:15, chat: "errors stuck at 6%, no growth. standby still in sync"

History: INC-004 observed; INC-009 promoted

### R-16: When payments-db storage is the cause of a degraded primary, open a ticket for the storage volume with the storage provider.

| Field | |
| --- | --- |
| Kind | Guidance |
| When it applies | payments-db storage latency and disk queue depth are high and the primary is degraded (INC-004, INC-009). |
| When it doesn't | Timing varies. In INC-004 the ticket was opened while the team waited for failover approval. In INC-009 it was opened after the failover. Who opens it also varies: an SRE in INC-004, the DBA in INC-009. |
| Why | *none given in the record* |
| Attaches to | runbook step 5 |
| Bar passed | seen in two or more incidents: Seen in INC-004 and INC-009. |
| Seen in | INC-004, INC-009 |

Evidence:

- INC-004 16:49:00, chat: "opened a ticket with the storage provider"
- INC-009 17:48:00, chat: "old primary fenced off, storage ticket opened for the volume"

History: INC-004 observed; INC-009 promoted

### R-17: When payments-db connections spike because of the 02:00 recon-batch, do not page or contact payments-platform, the owner of recon-batch. Treat it as expected load with no escalation.

| Field | |
| --- | --- |
| Kind | Guidance |
| When it applies | The 02:00 US Eastern recon-batch spike handled under R-07: no incident declared, payment error rate low, primary healthy, and the spike clearing by itself as the batch finishes. |
| When it doesn't | Unknown whether the team would escalate to payments-platform if the alert were still firing after 20 minutes, if the batch caused real payment errors, or if the batch ran unusually long. The record shows no follow-up with the owners after the incident either. |
| Why | *none given in the record* |
| Attaches to | runbook step 6 |
| Bar passed | seen in two or more incidents: Seen in INC-003 and INC-010. |
| Seen in | INC-003, INC-010 |

Evidence:

- INC-003 02:09:00, timeline: "Decision: monitor only, no incident declared."
- INC-003 02:12:20, chat: "recording it against the batch"
- INC-010 02:07:00, timeline: "Decision: monitor only, no incident declared."
- INC-010 02:08:00, chat: "no, nothing to hold"
- INC-010 02:10:00, timeline: "Cause recorded: batch job load."

History: INC-003 observed; INC-010 promoted

### R-18: After a payments-api deploy, compare its connections to payments-db (or pool checkouts vs returns) with request rate. If connections start climbing within minutes of the deploy and never come back down while request rate stays flat, treat it as an app-side leak from the deploy and roll the deploy back.

| Field | |
| --- | --- |
| Kind | Guidance |
| When it applies | A payments-api pool alert or payments-db connection climb within about 60 minutes of a payments-api deploy. Request rate is flat, and payments-db storage latency and replication are normal. Seen with v5.31.0 in INC-006 and v5.34.0 in INC-011. In both, the climb started about 2 minutes after the deploy and the alert fired 20 to 28 minutes later. |
| When it doesn't | Not when request rate is rising with the connections (real load). Not when storage latency is high (degraded primary, step 5). Not when the climb matches recon-batch at 02:00 (R-07). Unknown for services other than payments-api, though fraud-scoring showed a similar post-deploy climb in INC-005. |
| Why | *none given in the record* |
| Attaches to | runbook step 2 |
| Bar passed | seen in two or more incidents: seen in INC-006 and INC-011 |
| Seen in | INC-006, INC-011 |

Evidence:

- INC-006 11:00:00, telemetry: "connections checked out: 540; returned: 402; request rate 1,190 req/s"
- INC-011 09:52:00, telemetry: "connections_to_payments-db=410 request_rate=1212/s pool_returned=0.4/s"
- INC-011 10:12:10, chat: "connections started climbing about 09:47, right after the deploy finished"
- INC-011 10:12:50, chat: "and they never go back down, request rate hasn't moved"

History: INC-006 observed; INC-011 promoted

## Observations (not yet rules)

- **O-01** (INC-001): When payments-db is saturated with no recent deploy and flat traffic, the team checked pg_stat_activity for long-idle sessions by database user. They found about 140 idle reporting_job sessions and ended them, which resolved the incident within about 5 minutes. The runbook has no step for idle or leaked sessions. *Not a rule yet: Seen in one incident only. Marco's "End the reporting job's idle sessions" was a directive for this incident, not stated as general practice.* Promoted to R-05.
- **O-02** (INC-001, INC-002): The team chose not to restart payments-api pods while payments-db was full, reasoning that the pods would just reconnect into the same saturated database. *Not a rule yet: One instance of reasoning by Ravi, not stated as a standing practice.* Promoted to R-10.
- **O-03** (INC-001): The owning team of the leaking job (reporting-job, owned by payments-platform in the catalog) was not paged during the incident, despite runbook step 6. A database engineer joined and said he would follow up with the reporting owners the next day. *Not a rule yet: Seen once with no stated rule. It is unclear whether skipping the page is practice or an oversight.* Promoted to R-14.
- **O-04** (INC-001): After recovery the team monitored for about 15 minutes of stability before closing the incident. *Not a rule yet: Seen once with no rule-like statement; it may be one person's habit.* Promoted to R-06.
- **O-05** (INC-002): No team was paged for the leaking service in INC-002. payments-api is owned by payments-sre, the responding team, and a payments engineer (Tomas) was already in the channel. The DBA was not paged because the incident was SEV2 (error rate 2.1 to 2.4%), which is consistent with the runbook. *Not a rule yet: The runbook was followed here, and the owning team was already responding, so this neither confirms nor contradicts O-03.* Promoted to R-11.
- **O-06** (INC-003): The owners of recon-batch (payments-platform) were not paged or contacted during or after the 02:00 batch spike. The team treated it as expected load needing no escalation. *Not a rule yet: Seen once, with no rule-like statement about escalation for batch load.* Promoted to R-17.
- **O-07** (INC-004): With a degraded primary, the team chose not to kill long-running queries on payments-db. The queries were slow, not stuck, and would retry straight back in. *Not a rule yet: Seen once, phrased as a question and answer, with no rule-like statement.*
- **O-08** (INC-004): Before failing over payments-db, the DBA on call confirmed that the standby was in sync (lag under 1 s). *Not a rule yet: Seen once. Plausibly a pre-failover check, but nobody stated it as practice.* Promoted to R-15.
- **O-09** (INC-004): When payments-db storage latency degraded, an SRE opened a ticket with the storage provider while the team waited for failover approval. *Not a rule yet: Seen once, a single person's action, no rule-like statement.* Promoted to R-16.
- **O-10** (INC-005): For a connection leak in fraud-scoring, the team paged risk-platform on call as the owning team. The service catalog lists fraud-scoring's owner as payments-platform. The catalog owner for fraud-scoring may be out of date. No reason was given. *Not a rule yet: Seen once, with no statement of practice and no explanation of why risk-platform rather than the catalog owner was paged.*
- **O-11** (INC-005): The DBA on call advised against raising max_connections on payments-db when it was exhausted, because of memory risk. The team did not raise it. *Not a rule yet: One person's advice in one incident, phrased as a preference, not a team rule. It needs to be seen again or stated as practice.* Promoted to R-12.
- **O-12** (INC-006): After the payments-api v5.31.0 deploy, the pool's checked-out count rose faster than its returned count while request rate stayed flat. This divergence was the early sign of the app-side leak, about 28 minutes before the alert fired. *Not a rule yet: Seen once in telemetry. No one in the record cited it or said it is a check they use.* Promoted to R-18.
- **O-13** (INC-006): The comms SRE drafted a status page note early but held it until the cause was known. The page was updated after recovery. *Not a rule yet: Seen once, with no rule-like statement.*
- **O-14** (INC-007): After an app-side connection leak was fixed by restarting the pool, the IC had a follow-up ticket opened for the leaking service's connection handling (payments-api) when the incident closed. *Not a rule yet: Seen once in this form, with no rule-like statement. INC-001 had a next-day follow-up with the job owners, which is related but not the same.*
- **O-15** (INC-009): After failing over payments-db, the DBA fenced off the old (degraded) primary. *Not a rule yet: Seen once (INC-009), with no rule-like statement. It may be standard failover procedure, but the record does not say.*
- **O-16** (INC-011): In a SEV1, the IC sent updates to leadership once the rollback was under way. *Not a rule yet: Seen once, with no statement that leadership updates are required for SEV1.*
- **O-17** (INC-012): Before restarting the read replica payments-db-ro-1, the IC notified its read-path consumers that there might be a brief interruption. The team also confirmed that fraud-scoring reads from the primary and would be unaffected. *Not a rule yet: Seen once (INC-012), and no one stated it as a practice.*
- **O-18** (INC-012): When long-running analyst_ro SELECTs overloaded payments-db-ro-1 and replication lag climbed to 90s, the team restarted the replica. They did not cancel the analyst sessions individually or contact the analysts or their owners, and no team was paged at SEV2. *Not a rule yet: Seen once (INC-012). No reason was given for choosing a restart over ending sessions, or for not contacting the analysts.*

## Incident by incident

| Incident | New rules | Updated | Promoted | Contradicted | Observations | Noise | Quotes dropped |
| --- | --- | --- | --- | --- | --- | --- | --- |
| INC-001 | R-01 | - | - | - | O-01, O-02, O-03, O-04 | 7 | 0 |
| INC-002 | R-02, R-03, R-04 | R-01 | O-01 -> R-05, O-04 -> R-06 | - | O-02, O-05 | 8 | 0 |
| INC-003 | R-07 | R-05, R-06 | - | - | O-06 | 8 | 2 |
| INC-004 | R-08, R-09 | R-01, R-05 | O-02 -> R-10 | R-06 | O-07, O-08, O-09 | 9 | 0 |
| INC-005 | - | R-05, R-04, R-06 | - | - | O-10, O-11 | 6 | 0 |
| INC-006 | - | R-05, R-04, R-06 | O-05 -> R-11 | - | O-12, O-13 | 6 | 0 |
| INC-007 | - | R-04, R-02, R-03, R-05, R-06, R-11 | O-11 -> R-12 | - | O-14 | 5 | 1 |
| INC-008 | R-13 | R-01, R-05, R-10, R-06 | O-03 -> R-14 | - | - | 7 | 3 |
| INC-009 | - | R-08, R-09, R-10, R-05, R-06, R-13 | O-08 -> R-15, O-09 -> R-16 | - | O-15 | 6 | 0 |
| INC-010 | - | R-07, R-06, R-05 | O-06 -> R-17 | - | - | 5 | 4 |
| INC-011 | - | R-04, R-05, R-06, R-09, R-11 | O-12 -> R-18 | - | O-16 | 6 | 0 |
| INC-012 | - | R-05, R-13, R-06, R-07, R-02 | - | - | O-17, O-18 | 6 | 0 |

Examples of what was dismissed as noise:

- INC-001: Checked recent deploys (6 days ago, ruled out)
- INC-001: fraud-scoring suspected and ruled out by normal call volume
- INC-001: recon-batch suspected and ruled out because it runs at 02:00
- INC-002: Checking recent deploys (payments-api last deployed 6 days ago) as routine runbook step 2
- INC-002: Ruling out recon-batch and fraud-scoring, which do not touch ledger-db-2
- INC-002: Tomas preferring to avoid failover because it would drop in-flight writes; runbook step 5 already limits failover to a degraded primary
- INC-003: fraud-scoring checked as a possible connection hog and ruled out (false lead)
- INC-003: routine acks and 'ok, noted' chat messages, plus duplicated log entries
- INC-003: routine deploy-log and storage-latency checks with normal results
- INC-004: Ravi acknowledging the alert and checking for recent deploys (none in 7 days)
- INC-004: Ruling out fraud-scoring by its call volume and recon-batch because it runs at 02:00
- INC-004: Incident commander joining and asking for short updates
