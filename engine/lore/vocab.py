"""The fixed decision vocabulary, shared by agents, the team's records, the judge and the limits."""
from __future__ import annotations

import re

DP_TYPES = ["triage", "diagnose", "act", "escalate"]

ACTIONS: dict[str, list[str]] = {
    "triage": ["declare_incident", "monitor_only"],
    "diagnose": ["name_cause"],
    "act": ["end_idle_sessions", "raise_pool_size", "restart_app_pool", "restart_database",
            "failover_database", "rollback_deploy", "throttle_traffic", "no_action",
            "ask_approval", "page_team"],
    "escalate": ["page_team", "ask_approval", "no_escalation"],
}
ALL_ACTIONS = sorted({a for v in ACTIONS.values() for a in v} | {"no_decision"})

SEVERITIES = ["sev1", "sev2", "sev3"]
CAUSES = ["idle_sessions_reporting_job", "connection_leak_app", "batch_job_load",
          "primary_degraded", "replica_overload", "unknown"]

# What the target means for each action, and what each cause means. Shown to both agents alike.
TARGET_HELP = {
    "end_idle_sessions": "the service or job whose idle sessions are ended",
    "raise_pool_size": "the service whose connection pool is raised",
    "restart_app_pool": "the service whose connection pool is restarted",
    "restart_database": "the database restarted",
    "failover_database": "the database failed over to its standby",
    "rollback_deploy": "the service whose deploy is rolled back",
    "throttle_traffic": "the service whose traffic is throttled",
    "no_action": "empty",
    "ask_approval": "the team asked for approval",
    "page_team": "the team paged",
    "no_escalation": "empty",
}
CAUSE_HELP = {
    "idle_sessions_reporting_job": "idle sessions left open by reporting-job",
    "connection_leak_app": "an application leaking connections",
    "batch_job_load": "load from a scheduled batch job",
    "primary_degraded": "the primary database itself is degraded",
    "replica_overload": "a read replica overloaded by its query load",
    "unknown": "cause not identified",
}

SERVICES = ["payments-api", "fraud-scoring", "reporting-job", "recon-batch"]
DATABASES = ["payments-db", "payments-db-ro-1", "ledger-db-2"]
TEAMS = ["payments-sre", "dba", "treasury-ops", "risk-platform", "payments-platform"]
NAMES = SERVICES + DATABASES + TEAMS

VERDICTS = ["match", "partial", "mismatch"]
LIKELY_CAUSES = ["missing_knowledge", "wrong_record", "stale_runbook", "agent_error", "none"]
CONDITIONS = ["baseline", "limits_only", "with_cards"]

# Spellings an agent may use for a name in the vocabulary.
_ALIASES = {
    "dba-on-call": "dba", "dba-oncall": "dba", "on-call-dba": "dba", "database-administrators": "dba",
    "the-dba": "dba", "dba-team": "dba",
    "treasury": "treasury-ops", "treasury-operations": "treasury-ops",
    "risk": "risk-platform", "risk-platform-team": "risk-platform",
    "payments-platform-team": "payments-platform", "payments-sre-team": "payments-sre",
    "reporting_job": "reporting-job", "recon_batch": "recon-batch",
}


def normalize_target(target: str | None) -> str:
    t = (target or "").strip().lower()
    if t in ("none", "n/a", "null", "-", ""):
        return ""
    if t in CAUSES or t in SEVERITIES:
        return t
    t = re.sub(r"[\s_]+", "-", t).strip("-")
    return _ALIASES.get(t, t)


def target_kind(dp_type: str, action: str) -> str:
    if dp_type == "triage":
        return "severity" if action == "declare_incident" else "none"
    if dp_type == "diagnose":
        return "cause"
    if action in ("no_action", "no_escalation"):
        return "none"
    return "name"


def is_valid(dp_type: str, action: str, target: str) -> bool:
    if action not in ACTIONS.get(dp_type, []):
        return False
    kind = target_kind(dp_type, action)
    t = normalize_target(target)
    if kind == "severity":
        return t in SEVERITIES
    if kind == "cause":
        return t in CAUSES
    if kind == "none":
        return t == ""
    return t in NAMES
