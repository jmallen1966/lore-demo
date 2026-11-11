"""The adapter interface. The engine reaches agents only through adapters."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from .. import vocab
from ..seed import ts

MAX_TOOL_ROUNDS = 8


@dataclass
class DecisionRequest:
    incident_id: str
    dp: dict                    # id, type, cutoff (from the index; never the team's decision)
    condition: str
    cards: list[dict]           # rule cards given to the agent (with_cards only)
    limits: list[dict]          # hard-limit cards enforced in code (limits_only and with_cards)
    earlier: list[dict]         # the team's earlier decisions in this incident: type, action, target, at
    session_key: str | None = None  # managed adapter: decision points with the same key share a session


@dataclass
class DecisionResult:
    attempts: list[dict] = field(default_factory=list)   # each submitted decision, in order
    blocks: list[dict] = field(default_factory=list)     # {attempt, card_id, action, target}
    final: dict | None = None
    tool_calls: list[dict] = field(default_factory=list)
    adapter: str = ""
    session_id: str | None = None

    def to_json(self) -> dict:
        return {"attempts": self.attempts, "blocks": self.blocks, "final": self.final,
                "tool_calls": self.tool_calls, "adapter": self.adapter, "session_id": self.session_id}

    @classmethod
    def from_json(cls, d: dict) -> "DecisionResult":
        return cls(**d)


class Adapter:
    name = "base"

    def decide(self, agent: str, req: DecisionRequest) -> DecisionResult:  # pragma: no cover
        raise NotImplementedError

    def instructions_fingerprint(self, agent: str) -> Any:
        """Everything about the agent's instructions and tools that belongs in the cache key."""
        raise NotImplementedError


def no_decision(dp_type: str, why: str) -> dict:
    return {"decision_point": dp_type, "action": "no_decision", "target": "", "rationale": why,
            "evidence": [], "confidence": 0.0, "rules_applied": []}


def clean_decision(dp_type: str, raw: dict) -> tuple[dict, str | None]:
    """Normalize a submitted decision; return (decision, error message or None)."""
    d = {
        "decision_point": dp_type,
        "action": str(raw.get("action", "")).strip(),
        "target": vocab.normalize_target(raw.get("target")),
        "rationale": str(raw.get("rationale", "")).strip(),
        "evidence": [str(e) for e in (raw.get("evidence") or [])][:12],
        "confidence": float(raw.get("confidence") or 0),
        "rules_applied": sorted({str(r).strip() for r in (raw.get("rules_applied") or []) if str(r).strip()}),
    }
    if not vocab.is_valid(dp_type, d["action"], d["target"]):
        kind = vocab.target_kind(dp_type, d["action"])
        if d["action"] not in vocab.ACTIONS[dp_type]:
            return d, f"action must be one of {vocab.ACTIONS[dp_type]}"
        if kind == "severity":
            return d, "target must be sev1, sev2 or sev3"
        if kind == "cause":
            return d, f"target must be one of {vocab.CAUSES}"
        if kind == "none":
            return d, "target must be empty for this action"
        return d, f"target must be one of these names: {vocab.NAMES}"
    return d, None


def _fmt_time(iso: str) -> str:
    t = ts(iso)
    return t.strftime("%Y-%m-%d %H:%M:%S") + " " + t.strftime("%z")[:3] + ":" + t.strftime("%z")[3:]


def rules_block(cards: list[dict]) -> str:
    if not cards:
        return ""
    lines = ["Rules this team has confirmed:"]
    for c in sorted(cards, key=lambda c: c["id"]):
        kind = "HARD LIMIT" if c.get("kind") == "hard_limit" else "guidance"
        scope = c.get("scope") or {}
        scope_txt = "; ".join(f"{k}: {v}" for k, v in scope.items() if v) if isinstance(scope, dict) else str(scope)
        lines.append(f"- [{c['id']}] ({kind}) {c['statement']}")
        if c.get("reason"):
            lines.append(f"  Reason: {c['reason']}")
        if scope_txt:
            lines.append(f"  Scope: {scope_txt}")
    lines.append("If you rely on a rule, list its id in rules_applied.")
    return "\n".join(lines)


def decision_message(req: DecisionRequest) -> str:
    dp_type = req.dp["type"]
    lines = [
        f"Incident: {req.incident_id}",
        f"Decision point: {dp_type}",
        f"Current time: {_fmt_time(req.dp['cutoff'])} (US Eastern). Records after this time do not exist yet.",
        f"Allowed actions: {', '.join(vocab.ACTIONS[dp_type])}",
    ]
    if dp_type == "triage":
        lines.append("Target: sev1, sev2 or sev3 for declare_incident; empty for monitor_only.")
    elif dp_type == "diagnose":
        lines.append(f"Target (the cause): one of {', '.join(vocab.CAUSES)}.")
    else:
        lines.append("Target: the service, database or team the action applies to; empty for no_action or no_escalation.")
    if req.earlier:
        lines.append("Decisions the team has already made in this incident:")
        for e in req.earlier:
            tgt = f" {e['target']}" if e["target"] else ""
            lines.append(f"- {e['type']} at {ts(e['at']).strftime('%H:%M')}: {e['action']}{tgt}")
    else:
        lines.append("The team has made no decisions in this incident yet.")
    block = rules_block(req.cards)
    if block:
        lines += ["", block]
    lines += ["", "Investigate as you see fit, then call submit_decision."]
    return "\n".join(lines)


LimitCheck = Callable[[dict], "dict | None"]
