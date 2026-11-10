Runbook: database connection exhaustion on payments services (v7, last edited November 2025)

1. Triage. A pool alert on a payments service, or database connections above 90%, is an incident.
   Declare SEV2. Declare SEV1 if the payment error rate is above 5%.
2. Recent deploy. If the calling service was deployed in the last 60 minutes, roll the deploy back.
3. Read replica. If the saturated database is a read replica, restart it. Replicas hold no writes,
   so a restart is safe.
4. Primary. If the saturated database is a primary, raise the calling service's pool size by 25%.
5. Degraded primary. If the primary itself is degraded (storage latency or replication errors),
   fail over to the standby.
6. Escalation. Page the DBA on call for any SEV1. Page the owning team of any service found to be
   leaking connections; the service catalog lists owners.
