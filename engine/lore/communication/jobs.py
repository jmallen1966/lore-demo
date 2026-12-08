"""What the routes share for work that runs on: the model-call cap checked before a job starts, and the job itself run
in the background with its failure kept for the screen. Each route keeps its own record of the job, in the shape its
screen reads."""
from __future__ import annotations

import threading
from typing import Callable

from fastapi import HTTPException

from ..engine import gateway


def require_capacity() -> None:
    """A route dependency: no job starts once the model-call cap is reached."""
    if gateway.cap_status()["reached"]:
        raise HTTPException(429, "Model-call cap reached. No further model calls will be made.")


def start(work: Callable[[], None], then: Callable[[str | None], None]) -> None:
    """Run `work` in the background, then `then(error)`: None when it finished, else `Type: message`. Nothing a
    job raises is lost in the server log alone."""
    def run() -> None:
        try:
            work()
        except Exception as e:  # noqa: BLE001  (shown on screen)
            then(f"{type(e).__name__}: {e}")
            return
        then(None)
    threading.Thread(target=run, daemon=True).start()
