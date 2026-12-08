"""Error types every layer shares. Messages name fields and operations, never values."""
from __future__ import annotations


class LoreError(Exception):
    code = "error"


class InvalidContext(LoreError):
    code = "invalid_context"


class NotAuthorized(LoreError):
    code = "not_authorized"


class UnknownOperation(LoreError):
    code = "unknown_operation"


class InvalidInput(LoreError):
    code = "invalid_input"


class TierNotSupported(LoreError):
    code = "tier_not_supported"


class AuditFailed(LoreError):
    code = "audit_failed"


class OperationFailed(LoreError):
    code = "operation_failed"


class OperationError(LoreError):
    """A named failure of one operation (registry "errors"), with a message the model can act on."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
