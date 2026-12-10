"""The assistant as the one thing a front door forwards to: the panel's built page at /lore-ui/, the conversation
service at /lore-ui/api/ and the canvas's operation calls at /lore-ui/ops/, forwarded to the core's HTTP API as they
are, token header included. In development Vite serves the page and proxies the two paths to the services instead;
this is the shape the images ship in (deploy/box)."""
from __future__ import annotations

from pathlib import Path

import httpx
from fastapi import FastAPI, Request, Response
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from ..shared import config
from .service import app as conversations

FORWARDED = {"content-type", "x-lore-token", "authorization"}

page = FastAPI(title="Lore")


@page.get("/health")
def health() -> dict:
    return {"ok": True}


@page.get("/")
def root() -> RedirectResponse:
    return RedirectResponse("/lore-ui/")


@page.api_route("/lore-ui/ops/{path:path}", methods=["GET", "POST"])
async def ops(path: str, request: Request) -> Response:
    headers = {k: v for k, v in request.headers.items() if k.lower() in FORWARDED}
    async with httpx.AsyncClient(timeout=120) as client:
        r = await client.request(request.method, f"{config.api_url().rstrip('/')}/{path}",
                                 content=await request.body(), headers=headers)
    return Response(r.content, r.status_code, media_type=r.headers.get("content-type"))


page.mount("/lore-ui/api", conversations)
ui = Path(config.ui_dir())
if ui.is_dir():
    page.mount("/lore-ui", StaticFiles(directory=ui, html=True), name="page")
