"""The dispatcher (architecture.md, section 5.4): the single path every operation runs through.

Verify the context, authorize (deny by default), validate, enforce the risk tier, execute, audit. If the audit
record cannot be written, the operation fails. Denied and invalid attempts are audited too.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from pydantic import ValidationError

from ...shared.context import RequestContext
from ...shared.errors import (AuditFailed, InvalidContext, InvalidInput, LoreError, NotAuthorized, OperationFailed,
                              TierNotSupported, UnknownOperation)
from ..ports.audit import AuditRecord, AuditSink
from ..registry import Registry
from . import actions
from .pending import PendingAction, PendingActions, ids_in


class Dispatcher:
    def __init__(self, registry: Registry, audit: AuditSink, pending: PendingActions | None = None):
        """A dispatcher given pending actions offers the three panel operations that decide them (actions.py),
        registered here once; without them a confirm-tier operation is refused as not wired."""
        self.registry = registry
        self.audit = audit
        self.pending = pending
        if pending is not None:
            for op in actions.operations(self):
                if registry.get(op.name) is None:
                    registry.register(op)

    def run(self, ctx: RequestContext, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        op = self.registry.get(name)
        if op is None:
            self._audit(ctx, name, "unknown", "")
            raise UnknownOperation(f"no operation named {name}")
        targets = _target_ids(arguments)
        # 1. verify the context
        if not ctx.user_id or not ctx.roles or not ctx.client_id:
            self._audit(ctx, name, "invalid_context", op.audit_event, targets)
            raise InvalidContext("the request context is incomplete")
        # 2. authorize, deny by default
        if not op.allowed_roles & set(ctx.roles):
            self._audit(ctx, name, "denied", op.audit_event, targets)
            raise NotAuthorized(f"{name} is not available to your role")
        if op.exposure == "panel" and ctx.calling_agent:
            self._audit(ctx, name, "denied", op.audit_event, targets)
            raise NotAuthorized(f"{name} is only available to a person in the web panel")
        # 3. validate
        try:
            inp = op.input_model.model_validate(arguments)
        except ValidationError as e:
            fields = sorted({str(err["loc"][0]) for err in e.errors() if err.get("loc")})
            self._audit(ctx, name, "invalid", op.audit_event, targets, {"problems": len(e.errors())})
            raise InvalidInput(f"{name}: invalid input" + (f" in {', '.join(fields)}" if fields else "")) from None
        targets = _target_ids(inp.model_dump())    # from here on, the ids as validated
        # 4. enforce the risk tier: confirm writes a pending action and returns its preview; the person commits it
        if op.risk_tier == "confirm" and self.pending is not None:
            action = self._guarded(ctx, name, op, targets, lambda: self.pending.create(ctx, op, inp))
            self._audit(ctx, name, "proposed", op.audit_event, targets, {"action_id": action.id})
            return {"pending_action": action.id, "operation": name, "title": action.title, "preview": action.preview,
                    "expires_at": action.expires_at}
        if op.risk_tier != "direct":
            self._audit(ctx, name, "tier_not_supported", op.audit_event, targets)
            raise TierNotSupported(f"{name} is {op.risk_tier} tier; " + (
                "pending actions are not wired" if op.risk_tier == "confirm" else "the review tier is not built yet"))
        # 5. execute
        out = self._guarded(ctx, name, op, targets, lambda: op.handler(ctx, inp))
        # 6. audit
        self._audit(ctx, name, "ok", op.audit_event, targets)
        return out.model_dump()

    def commit(self, ctx: RequestContext, action: PendingAction) -> dict[str, Any]:
        """Runs a pending action's operation as the person committing it, on the same path, audited as committed.
        Called by review_approve_action once the action's rules have been checked."""
        op = self.registry.get(action.operation)
        if op is None:
            raise UnknownOperation(f"no operation named {action.operation}")
        targets = _target_ids(action.arguments)
        # the committer is authorized again now, not only when they asked: roles can change in fifteen minutes
        if not op.allowed_roles & set(ctx.roles) or (op.exposure == "panel" and ctx.calling_agent):
            self._audit(ctx, action.operation, "denied", op.audit_event, targets, {"action_id": action.id})
            raise NotAuthorized(f"{action.operation} is not available to your role")
        if action.version != op.version:
            self._audit(ctx, action.operation, "invalid", op.audit_event, targets, {"action_id": action.id})
            raise InvalidInput(f"{action.operation} changed since this action was proposed; ask for it again")
        inp = op.input_model.model_validate(action.arguments)
        out = self._guarded(ctx, action.operation, op, targets, lambda: op.handler(ctx, inp))
        self._audit(ctx, action.operation, "committed", op.audit_event, targets, {"action_id": action.id})
        return out.model_dump()

    def _guarded(self, ctx: RequestContext, name: str, op, targets: tuple[str, ...], work):
        try:
            return work()
        except LoreError:
            self._audit(ctx, name, "failed", op.audit_event, targets)
            raise
        except Exception as e:
            self._audit(ctx, name, "failed", op.audit_event, targets, {"error": type(e).__name__})
            raise OperationFailed(f"{name} failed: {type(e).__name__}") from e

    def _audit(self, ctx: RequestContext, name: str, outcome: str, event: str, targets: tuple[str, ...] = (),
               detail: dict | None = None) -> None:
        record = AuditRecord(time=datetime.now(timezone.utc).isoformat(), user_id=ctx.user_id,
                             calling_agent=ctx.calling_agent, channel=ctx.channel, operation=name, outcome=outcome,
                             target_ids=targets, trace_id=ctx.trace_id, event=event, detail=detail or {})
        try:
            self.audit.append(record)
        except Exception as e:
            raise AuditFailed(f"audit record for {name} could not be written: {type(e).__name__}") from e


ID_CHARS = 128      # an id is short; anything longer is not one and is cut before it reaches the audit log
ID_COUNT = 50       # and a call names a few, not thousands


def _target_ids(arguments: dict[str, Any]) -> tuple[str, ...]:
    """The ids the arguments name, cut to ID_CHARS each and ID_COUNT in all, so a record written before validation
    (unknown, denied, invalid) cannot carry a payload. Only ids are recorded, never other values."""
    return tuple(x[:ID_CHARS] for x in ids_in(arguments)[:ID_COUNT])
