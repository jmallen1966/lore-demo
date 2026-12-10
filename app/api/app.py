"""One route: run a registered operation by name, through the dispatcher. The UI's views call it with the
reference the assistant handed back (operation and arguments), so every canvas read is authorised and audited as
the signed-in user's own call."""
from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Header
from fastapi.middleware.cors import CORSMiddleware

from app.shared import config
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from ..shared.errors import LoreError
from ..wiring import context_for, dispatcher, registry

STATUS = {"invalid_context": 401, "not_authorized": 403, "unknown_operation": 404, "invalid_input": 400,
          "tier_not_supported": 409}

app = FastAPI(title="Lore API")
app.add_middleware(CORSMiddleware, allow_origins=config.cors_origins(), allow_methods=["POST", "GET"],
                   allow_headers=["Content-Type", "X-Lore-Token"])      # the desktop window calls from its own origin


class RunOperation(BaseModel):
    arguments: dict[str, Any] = {}


def token_from(authorization: str | None, x_lore_token: str) -> str:
    """Authorization: Bearer for API clients; X-Lore-Token for the panel, whose Authorization header belongs to
    the front door's sign-in."""
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return x_lore_token.strip()


@app.get("/health")
def health() -> dict:
    return {"ok": True, "operations": len(registry)}


@app.post("/operations/{name}")
def run_operation(name: str, body: RunOperation, authorization: str | None = Header(default=None),
                  x_lore_token: str = Header(default="")):
    ctx = context_for(token_from(authorization, x_lore_token), channel="web")
    try:
        return dispatcher.run(ctx, name, body.arguments)
    except LoreError as e:
        return JSONResponse(status_code=STATUS.get(e.code, 500), content={"error": e.code, "message": str(e)})
