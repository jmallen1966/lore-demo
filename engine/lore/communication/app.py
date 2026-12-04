"""FastAPI app: exposes the engine and serves the built interface on the same port."""
from __future__ import annotations

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .. import config
from ..engine import gateway, model_route
from ..observability import telemetry
from ..storage import get_store

app = FastAPI(title="Lore demo (synthetic data)")
telemetry.setup()
telemetry.instrument_app(app)


def is_local_host(host: str) -> bool:
    return host in ("127.0.0.1", "localhost", "::1")


def require_passcode(x_demo_passcode: str | None = Header(default=None)) -> None:
    """Endpoints that start model calls or delete output need the passcode when exposed."""
    host = config.env("HOST", "127.0.0.1")
    if is_local_host(host):
        return
    if x_demo_passcode != config.env("DEMO_PASSCODE"):
        raise HTTPException(401, "Passcode required.")


@app.exception_handler(gateway.CapReached)
def _cap(request: Request, exc: gateway.CapReached):
    return JSONResponse({"error": "cap_reached", "detail": str(exc) + " No further model calls will be made."},
                        status_code=429)


# ------------------------------------------------------------------ status

@app.get("/api/status")
def status() -> dict:
    return {
        "synthetic": True,
        "model": config.model(),
        "model_route": model_route.name(),
        "telemetry": telemetry.where(),
        "store": get_store().name,
        "usage": gateway.cap_status(),
        "passcode_required": not is_local_host(config.env("HOST", "127.0.0.1")),
    }


from . import routes_lake  # noqa: E402,F401  (the data lake explorer)
from . import routes_ingest  # noqa: E402,F401  (the ingest panel)
from . import routes_catalogue  # noqa: E402,F401  (the incident-type catalogue)
from . import routes_summarize  # noqa: E402,F401  (summaries and the brief)
from . import routes_runbook  # noqa: E402,F401  (the virtual runbook, from the group's brief)
from . import routes_traces  # noqa: E402,F401  (the Traces tab: Lore's own traces)
from . import routes_interview  # noqa: E402,F401  (the Ask the experts tab)
from . import routes_merge  # noqa: E402,F401  (the merge queue: incidents into runbooks)
from . import routes_estate  # noqa: E402,F401  (the Estate tab: sources, what needs a person, what changed)
from . import routes_learn  # noqa: E402,F401  (the Learn tab: an incident placed on the estate, with a person)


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
