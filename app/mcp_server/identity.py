"""Who is calling. A fixed development user until the IdentityProvider port and token verification exist;
then this becomes: verify the bearer token, build the context from it."""
from __future__ import annotations

import uuid

from ..shared.context import RequestContext


def current_context() -> RequestContext:
    return RequestContext(user_id="dev", roles=("viewer",), client_id="dev", scope="all", channel="mcp",
                          calling_agent="assistant", trace_id=uuid.uuid4().hex)
