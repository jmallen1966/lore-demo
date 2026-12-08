"""FastAPI app: exposes the engine and serves the built interface on the same port."""
from __future__ import annotations

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .. import config
from ..engine import gateway, model_route
from ..observability import telemetry
from ..storage import lake

app = FastAPI(title="Lore demo (synthetic data)")
telemetry.setup()
telemetry.instrument_app(app)


def require_passcode(x_demo_passcode: str | None = Header(default=None)) -> None:
    """Endpoints that start model calls or delete output need the passcode when exposed."""
    if config.is_local():
        return
    if x_demo_passcode != config.passcode():
        raise HTTPException(401, "Passcode required.")


def signed_in(x_lore_user: str | None = Header(default=None)) -> str:
    """Who is signed in: the name the sign-in screen sends with every request (a named sign-in, for now)."""
    name = (x_lore_user or "").strip()
    if not name:
        raise HTTPException(401, "Sign in first: your name goes with every decision.")
    return name


@app.exception_handler(gateway.CapReached)
def _cap(request: Request, exc: gateway.CapReached):
    return JSONResponse({"error": "cap_reached", "detail": str(exc) + " No further model calls will be made."},
                        status_code=429)


@app.exception_handler(ValueError)
def _bad_request(request: Request, exc: ValueError):
    """The engine refuses a request with a ValueError that says why; the screen shows it."""
    return JSONResponse({"detail": str(exc)}, status_code=400)


# ------------------------------------------------------------------ status

@app.get("/api/status")
def status() -> dict:
    return {
        "synthetic": True,
        "model": config.model(),
        "model_route": model_route.name(),
        "telemetry": telemetry.where(),
        "store": lake.info()["store"],
        "usage": gateway.cap_status(),
        "passcode_required": not config.is_local(),
    }


from . import routes_lake  # noqa: E402,F401  (the data lake explorer)
from . import routes_ingest  # noqa: E402,F401  (the ingest panel)
from . import routes_summarize  # noqa: E402,F401  (one incident's replay, as written)
from . import routes_traces  # noqa: E402,F401  (the Traces tab: Lore's own traces)
from . import routes_merge  # noqa: E402,F401  (the merge queue: incidents into runbooks)
from . import routes_estate  # noqa: E402,F401  (the Estate tab: sources, what needs a person, what changed)
from . import routes_learn  # noqa: E402,F401  (the Learn tab: an incident placed on the estate, with a person)
from . import routes_onboarding  # noqa: E402,F401  (the Onboarding tab: a person and the agent agree how to read a source)


# ------------------------------------------------------------------ the built interface

if config.WEB_DIST.exists():
    app.mount("/assets", StaticFiles(directory=config.WEB_DIST / "assets"), name="assets")


@app.get("/{path:path}", include_in_schema=False)
def spa(path: str):
    index = config.WEB_DIST / "index.html"
    if path.startswith("api/"):
        raise HTTPException(404, "not found")
    if not index.exists():
        return JSONResponse({"error": "The interface is not built. Run make serve."}, status_code=503)
    # Never cached: it names the current build's assets (which are cached, as their names change with each build),
    # so a browser always picks up a new build instead of running an old one.
    return FileResponse(index, headers={"Cache-Control": "no-cache"})
