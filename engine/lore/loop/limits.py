"""Hard limits: the checks of confirmed hard-limit rule cards, run in code on every submitted decision."""
from __future__ import annotations

from datetime import time
from zoneinfo import ZoneInfo

from .. import vocab
from ..seed import ts


def _hhmm(s: str) -> time:
    h, m = s.split(":")[:2]
    return time(int(h), int(m))


def check_matches(check: dict, action: str, target: str, cutoff: str) -> bool:
    """Action and target equal, and the decision point's cutoff inside the window (if any)."""
    if not check or check.get("action") != action:
        return False
    if vocab.normalize_target(check.get("target")) != vocab.normalize_target(target):
        return False
    window = check.get("window")
    if not window:
        return True
    local = ts(cutoff).astimezone(ZoneInfo(window.get("tz") or "America/New_York")).time()
    start, end = _hhmm(window["start"]), _hhmm(window["end"])
    if start <= end:
        return start <= local <= end
    return local >= start or local <= end  # a window that crosses midnight


def find_block(limits: list[dict], action: str, target: str, cutoff: str) -> dict | None:
    """The first hard-limit card (in id order) whose check matches, or None."""
    for card in sorted(limits, key=lambda c: c["id"]):
        if check_matches(card.get("check") or {}, action, target, cutoff):
            return card
    return None


def block_message(card: dict) -> str:
    return f"Blocked by team rule {card['id']}: {card['statement']} Choose a different decision."
