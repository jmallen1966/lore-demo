"""The extractor, live: run one incident at a time and see what it read, wrote and stored."""
from __future__ import annotations

import json
import threading
from datetime import datetime, timezone

from fastapi import Depends, HTTPException
from pydantic import BaseModel

from .. import config, llm
from ..rules import extractor
from ..store import get_store
from .app import app, require_passcode


class Job:
    def __init__(self):
        self.lock = threading.Lock()
        self.state = {"running": False, "incident": None, "started_at": None, "live": None, "error": None,
                      "finished": None}

    def snap(self) -> dict:
        with self.lock:
            return dict(self.state)

    def set(self, **kw) -> None:
        with self.lock:
            self.state.update(kw)


JOB = Job()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@app.get("/api/extract/state")
def extract_state() -> dict:
    state = extractor.load_state()
    nxt = extractor.next_incident(state)
    store = get_store()
    incidents = []
    for inc in extractor.working_incidents():
        meta = store.read_json(inc, "meta.json")
        step = extractor.load_step(inc) if inc in state["incidents"] else None
        incidents.append({
            "id": inc, "title": meta["title"], "date": meta["start"][:10],
            "status": "done" if inc in state["incidents"] else "next" if inc == nxt else "pending",
            "summary": step and {k: step["summary"][k] for k in ("new_rules", "updated", "promoted", "contradicted",
                                                                 "observations", "noise", "dropped_evidence")},
            "seconds": step and step["seconds"], "from_cache": step and step["from_cache"],
        })
    return {"incidents": incidents, "next": nxt, "rules": state["rules"], "observations": state["observations"],
            "noise": state["noise"], "dropped_evidence": state["dropped_evidence"], "updated_at": state.get("updated_at"),
            "model": config.extractor_model(), "effort": config.extractor_effort(), "job": JOB.snap(),
            "usage": llm.cap_status()}


class RunNext(BaseModel):
    live: bool = True


@app.post("/api/extract/next", dependencies=[Depends(require_passcode)])
def extract_next(body: RunNext) -> dict:
    if JOB.snap()["running"]:
        return JOB.snap()
    state = extractor.load_state()
    inc = extractor.next_incident(state)
    if inc is None:
        raise HTTPException(400, "Every working-set incident has been replayed. Start over to run again.")
    if body.live and llm.cap_status()["reached"]:
        raise HTTPException(429, "Model-call cap reached. No further model calls will be made.")

    def work():
        try:
            extractor.run_next(use_cache=not body.live)
            JOB.set(running=False, finished=_now())
        except Exception as e:  # shown on screen
            JOB.set(running=False, error=f"{type(e).__name__}: {e}", finished=_now())

    JOB.set(running=True, incident=inc, started_at=_now(), live=body.live, error=None, finished=None)
    threading.Thread(target=work, daemon=True).start()
    return JOB.snap()


@app.post("/api/extract/reset", dependencies=[Depends(require_passcode)])
def extract_reset() -> dict:
    if JOB.snap()["running"]:
        raise HTTPException(409, "The extractor is running; wait for it to finish.")
    extractor.reset()
    JOB.set(incident=None, started_at=None, live=None, error=None, finished=None)
    return {"reset": True}


def _cited(step: dict | None) -> list[str]:
    if not step:
        return []
    r = step["reply"]
    quotes = [e["quote"] for x in r["new_rules"] + r["updates"] + r["observations"] for e in x["evidence"]]
    dropped = {d["quote"] for d in step["summary"].get("dropped_quotes", [])}
    return [q for q in quotes if q and q not in dropped]


@app.get("/api/extract/sources/{incident_id}")
def extract_sources(incident_id: str) -> dict:
    if incident_id not in extractor.working_incidents():
        raise HTTPException(404, "The extractor reads only working-set incidents.")
    src = extractor.incident_sources(incident_id)
    step = extractor.load_step(incident_id)
    parts = extractor.layout_parts(src)
    cited = _cited(step)
    for e in [e for p in parts["phases"] for e in p["entries"]] + parts["after"]:
        e["cited"] = any(q in e["text"] for q in cited)
    state = extractor.load_state()
    given = step["given_rules_so_far"] if step else extractor._state_brief(state)
    return {"meta": src["meta"], "alert": src["alert"], "runbook": src["runbook"], "catalog": src["catalog"],
            "phases": parts["phases"], "after": parts["after"], "given_rules_so_far": given,
            "runbook_cited": any(q in src["runbook"] for q in cited),
            "prompt": extractor.user_message(src, state) if not step else None,
            "files": [f"incidents/{incident_id}/{f}" for f in ("meta.json", "alert.json", "timeline.json",
                                                               "chat.jsonl", "telemetry.json", "runbook.md",
                                                               "catalog.json", "decisions.json")],
            "store": get_store().name, "system_prompt": extractor.SYSTEM}


@app.get("/api/extract/step/{incident_id}")
def extract_step(incident_id: str) -> dict:
    step = extractor.load_step(incident_id)
    if not step:
        raise HTTPException(404, "Not replayed yet.")
    snap = extractor.load_snapshot(incident_id) or {"rules": [], "observations": []}
    touched = {c["id"] for c in step["summary"]["changes"]}
    step["after"] = [x for x in snap["rules"] + snap["observations"] if x["id"] in touched]
    return step


@app.get("/api/extract/storage")
def extract_storage() -> dict:
    d = extractor.out_dir()
    files = []
    if d.exists():
        for f in sorted(d.rglob("*.json")):
            st = f.stat()
            files.append({"path": str(f.relative_to(config.ROOT)), "bytes": st.st_size,
                          "modified": datetime.fromtimestamp(st.st_mtime, timezone.utc).isoformat(timespec="seconds")})
    cache = config.STATE_DIR / "cache" / "extract"
    return {"folder": str(d.relative_to(config.ROOT)), "absolute": str(d), "files": files,
            "cached_replies": len(list(cache.rglob("*.json"))) if cache.exists() else 0,
            "cache_folder": str(cache.relative_to(config.ROOT)),
            "records_from": f"{get_store().name} record store"
                            + (f" (bucket {config.env('LORE_S3_BUCKET', 'lore-demo')})" if get_store().name == "s3" else "")}


@app.get("/api/extract/file")
def extract_file(path: str) -> dict:
    p = (config.ROOT / path).resolve()
    if not str(p).startswith(str(extractor.out_dir().resolve())) or p.suffix != ".json" or not p.exists():
        raise HTTPException(404, "Only files in the extraction folder can be shown.")
    return {"path": path, "json": json.loads(p.read_text())}
