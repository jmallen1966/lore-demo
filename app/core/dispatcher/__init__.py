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


class Dispatcher:
    def __init__(self, registry: Registry, audit: AuditSink):
        self.registry = registry
        self.audit = audit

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
        # 4. enforce the risk tier
        if op.risk_tier != "direct":
            self._audit(ctx, name, "tier_not_supported", op.audit_event, targets)
            raise TierNotSupported(f"{name} is {op.risk_tier} tier; pending actions are not built yet")
        # 5. execute
        try:
            out = op.handler(ctx, inp)
        except LoreError:
            self._audit(ctx, name, "failed", op.audit_event, targets)
            raise
        except Exception as e:
            self._audit(ctx, name, "failed", op.audit_event, targets, {"error": type(e).__name__})
            raise OperationFailed(f"{name} failed: {type(e).__name__}") from e
        # 6. audit
        self._audit(ctx, name, "ok", op.audit_event, targets)
        return out.model_dump()

    def _audit(self, ctx: RequestContext, name: str, outcome: str, event: str, targets: tuple[str, ...] = (),
               detail: dict | None = None) -> None:
        record = AuditRecord(time=datetime.now(timezone.utc).isoformat(), user_id=ctx.user_id,
                             calling_agent=ctx.calling_agent, channel=ctx.channel, operation=name, outcome=outcome,
                             target_ids=targets, trace_id=ctx.trace_id, event=event, detail=detail or {})
        try:
            self.audit.append(record)
        except Exception as e:
            raise AuditFailed(f"audit record for {name} could not be written: {type(e).__name__}") from e


def _target_ids(arguments: dict[str, Any]) -> tuple[str, ...]:
    """IDs named in the arguments (id, *_id, *_ids). Only ids are recorded, never other values."""
    out: list[str] = []
    for k, v in arguments.items():
        if k == "id" or k.endswith("_id"):
            out.append(str(v))
        elif k.endswith("_ids") and isinstance(v, (list, tuple)):
            out.extend(str(x) for x in v)
    return tuple(out)
