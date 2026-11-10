"""Cards, evaluation, limits and scorecard endpoints."""
from __future__ import annotations

import json
import threading
from typing import Any

from fastapi import Depends, HTTPException
from pydantic import BaseModel

from .. import llm, vocab
from ..db import get_index
from ..loop import cards as cards_mod
from .app import EVAL_JOB, app, require_passcode


def _obs_rows() -> list[dict]:
    rows = get_index().all("SELECT * FROM single_observations ORDER BY dp_id")
    dps = {d["id"]: d for d in get_index().all("SELECT * FROM decision_points")}
    for r in rows:
        r["evidence"] = json.loads(r["evidence"] or "[]")
        r["agents"] = json.loads(r["agents"] or "[]")
        r["team"] = json.loads(r["team"] or "{}")
        r["type"] = dps[r["dp_id"]]["type"] if r["dp_id"] in dps else None
    return rows


@app.get("/api/cards")
def list_cards() -> dict:
    from ..loop.evaluate import card_effects
    effects = card_effects()
    cards = cards_mod.all_cards()
    for c in cards:
        c["effect"] = effects.get(c["id"])
    return {"cards": cards, "observations": _obs_rows(), "vocabulary": {
        "actions": vocab.ACTIONS, "names": vocab.NAMES, "all_actions": [a for a in vocab.ALL_ACTIONS if a != "no_decision"]}}


class Window(BaseModel):
    start: str
    end: str
    tz: str = "America/New_York"


class Check(BaseModel):
    action: str
    target: str
    window: Window | None = None


class CardUpdate(BaseModel):
    statement: str | None = None
    reason: str | None = None
    kind: str | None = None
    scope: dict[str, Any] | None = None
    check: Check | None = None
    status: str | None = None
    owner: str | None = None


def _validate_check(kind: str, check: Check | None) -> dict | None:
    if kind != "hard_limit":
        return None
    if check is None:
        raise HTTPException(400, "A hard limit needs a check: an action and a target.")
    if check.action not in vocab.ALL_ACTIONS or vocab.normalize_target(check.target) not in vocab.NAMES:
        raise HTTPException(400, "The check's action and target must come from the vocabulary.")
    d = {"action": check.action, "target": vocab.normalize_target(check.target),
         "window": check.window.model_dump() if check.window else None}
    return d


@app.post("/api/cards/{card_id}", dependencies=[Depends(require_passcode)])
def update_card(card_id: str, body: CardUpdate) -> dict:
    card = cards_mod.get_card(card_id)
    if not card:
        raise HTTPException(404, "no such card")
    if body.status and body.status not in ("candidate", "confirmed", "rejected", "retired"):
        raise HTTPException(400, "bad status")
    if body.kind and body.kind not in ("guidance", "hard_limit"):
        raise HTTPException(400, "bad kind")
    statement = (body.statement if body.statement is not None else card["statement"]).strip()
    if not statement:
        raise HTTPException(400, "A card needs a statement.")
    kind = body.kind or card["kind"]
    status = body.status or card["status"]
    reason, reason_source = card["reason"], card["reason_source"]
    if body.reason is not None and (body.reason.strip() or None) != card["reason"]:
        reason = body.reason.strip() or None
        reason_source = "person" if reason else None
    check = card["check"]
    if body.check is not None or body.kind is not None:
        check = _validate_check(kind, body.check) if (body.check is not None or kind == "hard_limit") else None
        if kind != "hard_limit":
            check = None
    if status == "confirmed" and kind == "hard_limit" and not check:
        raise HTTPException(400, "A confirmed hard limit needs a check.")
    owner, confirmed_at = card["owner"], card["confirmed_at"]
    if status == "confirmed" and card["status"] != "confirmed":
        owner = (body.owner or "").strip() or "presenter"
        confirmed_at = cards_mod.now()
    elif body.owner:
        owner = body.owner.strip()
    if status == "candidate":
        owner, confirmed_at = None, None
    get_index().execute(
        "UPDATE cards SET statement=?, reason=?, reason_source=?, kind=?, scope=?, status=?, owner=?, confirmed_at=?, "
        "check_json=? WHERE id=?",
        (statement, reason, reason_source, kind, json.dumps(body.scope if body.scope is not None else card["scope"]),
         status, owner, confirmed_at, json.dumps(check) if check else None, card_id))
    return cards_mod.get_card(card_id)


class NewCard(BaseModel):
    statement: str
    reason: str | None = None
    kind: str = "guidance"
    scope: dict[str, Any] | None = None
    check: Check | None = None
    owner: str | None = None
    observation_id: str | None = None


@app.post("/api/cards", dependencies=[Depends(require_passcode)])
def create_card(body: NewCard) -> dict:
    """A person adds a rule card, from an unexplained mismatch or from nothing. It is confirmed at once."""
    statement = body.statement.strip()
    if not statement:
        raise HTTPException(400, "A card needs a statement.")
    if body.kind not in ("guidance", "hard_limit"):
        raise HTTPException(400, "bad kind")
    check = _validate_check(body.kind, body.check)
    cid = cards_mod.person_card_id(statement)
    idx = get_index()
    obs = idx.one("SELECT * FROM single_observations WHERE id=?", (body.observation_id,)) if body.observation_id else None
    scope = body.scope or {"incident_type": "database connection exhaustion", "component": None, "window": None}
    with idx.tx() as c:
        c.execute("DELETE FROM card_evidence WHERE card_id=?", (cid,))
        c.execute("INSERT OR REPLACE INTO cards (id, statement, reason, reason_source, kind, suggested_kind, scope, "
                  "origin, status, owner, confirmed_at, check_json, draft_check, original, created_at) "
                  "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  (cid, statement, (body.reason or "").strip() or None, "person" if (body.reason or "").strip() else None,
                   body.kind, None, json.dumps(scope), "added_by_person", "confirmed", (body.owner or "").strip() or "presenter",
                   cards_mod.now(), json.dumps(check) if check else None, None, None, cards_mod.now()))
        if obs:
            for q in json.loads(obs["evidence"] or "[]"):
                c.execute("INSERT INTO card_evidence (card_id, incident_id, dp_id, source, quote) VALUES (?,?,?,?,?)",
                          (cid, q["incident_id"], q["dp_id"], q["source"], q["quote"]))
            if not json.loads(obs["evidence"] or "[]"):
                c.execute("INSERT INTO card_evidence (card_id, incident_id, dp_id, source, quote) VALUES (?,?,?,?,?)",
                          (cid, obs["incident_id"], obs["dp_id"], "mismatch", None))
            c.execute("UPDATE single_observations SET card_id=? WHERE id=?", (cid, obs["id"]))
    return cards_mod.get_card(cid)


@app.post("/api/cards/{card_id}/delete", dependencies=[Depends(require_passcode)])
def delete_person_card(card_id: str) -> dict:
    card = cards_mod.get_card(card_id)
    if not card or card["origin"] != "added_by_person":
        raise HTTPException(400, "Only person-added cards can be deleted; reject a pattern card instead.")
    idx = get_index()
    with idx.tx() as c:
        c.execute("DELETE FROM card_evidence WHERE card_id=?", (card_id,))
        c.execute("DELETE FROM cards WHERE id=?", (card_id,))
        c.execute("UPDATE single_observations SET card_id=NULL WHERE card_id=?", (card_id,))
    return {"deleted": card_id}


# ------------------------------------------------------------------ evaluation, limits, scorecard

@app.post("/api/evaluate", dependencies=[Depends(require_passcode)])
def start_evaluation() -> dict:
    from ..loop.evaluate import run_evaluation
    if EVAL_JOB.snapshot()["running"]:
        return EVAL_JOB.snapshot()
    if llm.cap_status()["reached"]:
        raise HTTPException(429, "Model-call cap reached. No further model calls will be made.")

    def work():
        try:
            run_evaluation(progress=lambda done, total, stage: EVAL_JOB.update(done=done, total=total, stage=stage))
            EVAL_JOB.update(running=False, finished_at=cards_mod.now(), stage="done")
        except Exception as e:  # shown on screen
            EVAL_JOB.update(running=False, error=f"{type(e).__name__}: {e}", stage="failed")

    EVAL_JOB.update(running=True, done=0, total=0, error=None, finished_at=None, stage="starting")
    threading.Thread(target=work, daemon=True).start()
    return EVAL_JOB.snapshot()


@app.get("/api/evaluate")
def evaluation_results() -> dict:
    from ..loop.evaluate import evaluation_summary
    return {**evaluation_summary(), "job": EVAL_JOB.snapshot()}


@app.get("/api/limits")
def limits_view() -> dict:
    hard = [c for c in cards_mod.all_cards() if c["kind"] == "hard_limit" and c["status"] == "confirmed"]
    blocks = get_index().all(
        "SELECT b.*, d.type AS dp_type, d.cutoff FROM limit_blocks b JOIN decision_points d ON d.id=b.dp_id "
        "JOIN runs r ON r.id=b.run_id ORDER BY b.dp_id, b.agent, b.condition, b.attempt")
    for b in blocks:
        b["incident_id"] = b["dp_id"].split(":")[0]
        b["next"] = get_index().one("SELECT attempt, action, target FROM agent_decisions WHERE run_id=? AND dp_id=? "
                                    "AND attempt=?", (b["run_id"], b["dp_id"], b["attempt"] + 1))
    return {"limits": hard, "blocks": blocks}


@app.get("/api/scorecard")
def scorecard() -> dict:
    from ..loop.evaluate import scorecard_data
    return scorecard_data()
