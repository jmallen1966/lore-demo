"""Cards in the index: pattern cards, rule cards, and the cards in force for a condition."""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone

from ..db import get_index


def _row(r: dict) -> dict:
    c = dict(r)
    for k in ("scope", "check_json", "draft_check", "original"):
        c[k] = json.loads(c[k]) if c.get(k) else None
    c["check"] = c.pop("check_json")
    return c


def all_cards() -> list[dict]:
    idx = get_index()
    cards = [_row(r) for r in idx.all("SELECT * FROM cards ORDER BY id")]
    ev = idx.all("SELECT * FROM card_evidence ORDER BY id")
    for c in cards:
        c["evidence"] = [e for e in ev if e["card_id"] == c["id"]]
        c["incidents"] = sorted({e["incident_id"] for e in c["evidence"]})
    return cards


def get_card(card_id: str) -> dict | None:
    return next((c for c in all_cards() if c["id"] == card_id), None)


def confirmed_cards() -> list[dict]:
    return [c for c in all_cards() if c["status"] == "confirmed"]


def cards_for(condition: str) -> tuple[list[dict], list[dict]]:
    """(rule cards given to the agent, hard limits enforced in code), both in id order."""
    confirmed = confirmed_cards()
    limits = [c for c in confirmed if c["kind"] == "hard_limit" and c.get("check")]
    if condition == "baseline":
        return [], []
    if condition == "limits_only":
        return [], limits
    return confirmed, limits


def card_view(c: dict) -> dict:
    """The parts of a card that reach an agent or a cache key."""
    return {"id": c["id"], "statement": c["statement"], "reason": c.get("reason"), "kind": c["kind"],
            "scope": c.get("scope"), "check": c.get("check") if c["kind"] == "hard_limit" else None}


def person_card_id(statement: str) -> str:
    norm = re.sub(r"\s+", " ", statement.strip().lower())
    return "R-" + hashlib.sha256(norm.encode()).hexdigest()[:6]


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
