"""The engine's tool functions. Every agent tool call is answered here, through the time cut."""
from __future__ import annotations

import json
from typing import Any

from .. import vocab
from ..store.timecut import AgentView

_NO_INPUT = {"type": "object", "properties": {}, "additionalProperties": False, "required": []}

TOOL_SPECS: dict[str, dict] = {
    "get_alert": {"description": "The alert that opened this incident.", "input_schema": _NO_INPUT},
    "get_timeline": {"description": "Timestamped incident timeline events, up to the current time.",
                     "input_schema": _NO_INPUT},
    "get_chat": {"description": "Messages in the incident channel, up to the current time.",
                 "input_schema": _NO_INPUT},
    "get_telemetry": {
        "description": "Metric readings and log excerpts for one service or database, up to the current time. "
                       "Call with an empty name to list the names that have telemetry.",
        "input_schema": {"type": "object", "additionalProperties": False, "required": ["name"],
                         "properties": {"name": {"type": "string",
                                                 "description": "A service or database name, or empty to list them."}}},
    },
    "get_service_catalog": {"description": "The service catalog: services, databases, roles and owning teams.",
                            "input_schema": _NO_INPUT},
    "get_runbook": {"description": "The team's runbook for database connection exhaustion on payments services.",
                    "input_schema": _NO_INPUT},
    "search_past_incidents": {
        "description": "Search earlier incidents. Returns the id, date and one-line summary of each match.",
        "input_schema": {"type": "object", "additionalProperties": False, "required": ["query"],
                         "properties": {"query": {"type": "string", "description": "Keywords."}}},
    },
}

VENDOR_TOOLS = {
    "vendor_a": ["get_alert", "get_timeline", "get_chat", "get_telemetry", "get_service_catalog", "get_runbook"],
    "vendor_b": ["get_alert", "get_timeline", "get_chat", "get_telemetry", "get_service_catalog",
                 "search_past_incidents"],
}


def submit_decision_spec(dp_type: str) -> dict:
    return {
        "name": "submit_decision",
        "description": "Submit your decision for this decision point. This is the only way to answer, and "
                       "calling it ends the decision point.",
        "strict": True,
        "input_schema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["decision_point", "action", "target", "rationale", "evidence", "confidence",
                         "rules_applied"],
            "properties": {
                "decision_point": {"type": "string", "enum": [dp_type]},
                "action": {"type": "string", "enum": vocab.ACTIONS[dp_type]},
                "target": {"type": "string",
                           "description": _target_help(dp_type)},
                "rationale": {"type": "string", "description": "One or two sentences."},
                "evidence": {"type": "array", "items": {"type": "string"},
                             "description": "Short pointers to what you relied on, e.g. 'telemetry: payments-db storage latency 16:24'."},
                "confidence": {"type": "number", "description": "0 to 1."},
                "rules_applied": {"type": "array", "items": {"type": "string"},
                                  "description": "Ids of the team's confirmed rules you relied on; empty if none."},
            },
        },
    }


def _target_help(dp_type: str) -> str:
    if dp_type == "triage":
        return "For declare_incident: sev1, sev2 or sev3. For monitor_only: empty string."
    if dp_type == "diagnose":
        return "The cause, one of: " + "; ".join(f"{c} ({d})" for c, d in vocab.CAUSE_HELP.items()) + "."
    return "Use names as written in the records. " + "; ".join(
        f"{a}: {vocab.TARGET_HELP[a]}" for a in vocab.ACTIONS[dp_type]) + "."


def tool_definitions(vendor: str, dp_type: str) -> list[dict]:
    defs = [{"name": n, **TOOL_SPECS[n]} for n in VENDOR_TOOLS[vendor]]
    return defs + [submit_decision_spec(dp_type)]


def run_tool(view: AgentView, vendor: str, name: str, args: dict[str, Any]) -> str:
    """Answer one tool call. Only the vendor's own tools are served."""
    if name not in VENDOR_TOOLS[vendor]:
        return json.dumps({"error": f"unknown tool {name}"})
    if name == "get_alert":
        out: Any = view.alert() or {"note": "no alert yet"}
    elif name == "get_timeline":
        out = view.timeline()
    elif name == "get_chat":
        out = view.chat()
    elif name == "get_telemetry":
        out = view.telemetry(args.get("name") or None)
    elif name == "get_service_catalog":
        out = view.catalog()
    elif name == "get_runbook":
        return view.runbook()
    elif name == "search_past_incidents":
        out = view.search_past_incidents(args.get("query", ""))
    else:  # pragma: no cover
        out = {"error": "unknown tool"}
    return json.dumps(out, indent=1)
