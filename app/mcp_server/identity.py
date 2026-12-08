"""Who is calling: the bearer token on the HTTP request, verified by the IdentityProvider port. The context is
built from nothing else."""
from __future__ import annotations

from ..shared.context import RequestContext
from ..wiring import context_for


def context_from(ctx) -> RequestContext:
    request = getattr(ctx, "request", None)
    header = request.headers.get("authorization", "") if request is not None else ""
    token = header[7:].strip() if header.lower().startswith("bearer ") else ""
    return context_for(token, channel="mcp", calling_agent="assistant")
