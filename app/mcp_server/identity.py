"""Who is calling: the bearer token on the HTTP request, verified by the IdentityProvider port. The context is
built from nothing else. No token, or a bad one, gives a context with no user, which the dispatcher refuses
and audits."""
from __future__ import annotations

import uuid

from ..shared import config
from ..shared.context import RequestContext
from ..wiring import identity


def context_from(ctx) -> RequestContext:
    token = ""
    request = getattr(ctx, "request", None)
    header = request.headers.get("authorization", "") if request is not None else ""
    if header.lower().startswith("bearer "):
        token = header[7:].strip()
    who = identity.verify(token) if token else None
    return RequestContext(user_id=who.user_id if who else "", roles=who.roles if who else (),
                          client_id=config.client_id(), scope="all", channel="mcp", calling_agent="assistant",
                          trace_id=uuid.uuid4().hex)
