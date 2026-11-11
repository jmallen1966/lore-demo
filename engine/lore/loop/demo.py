"""Demo support: apply the presenter's confirmations, reset the demo, and precompute everything."""
from __future__ import annotations

import json
from typing import Callable

import yaml

from .. import config, seed, vocab
from ..db import get_index
from .cards import all_cards, now, person_card_id

DEFAULT_SCOPE = {"incident_type": "database connection exhaustion", "component": None, "window": None}


def load_confirmations() -> dict:
    return yaml.safe_load((config.SEED_DIR / "demo_confirmations.yaml").read_text())


def item_incidents() -> dict[int, set[str]]:
    out: dict[int, set[str]] = {}
    for inc in seed.incidents():
        if inc["split"] != "working":
            continue
        for dp in inc["decision_points"]:
            if dp.get("planted_item"):
                out.setdefault(dp["planted_item"], set()).add(inc["id"])
    return out


def match_cards() -> dict[int, list[dict]]:
    """Pattern cards per planted item, matched by evidence incidents."""
    items = item_incidents()
    out: dict[int, list[dict]] = {i: [] for i in items}
    for c in all_cards():
        if c["origin"] != "from_record":
            continue
        inc = set(c["incidents"])
        for item, want in items.items():
            if inc and inc <= want and len(inc) >= 2:
                out[item].append(c)
    return out


def _set_card(card_id: str, kind: str, check: dict | None, owner: str) -> None:
    get_index().execute("UPDATE cards SET kind=?, check_json=?, status='confirmed', owner=?, confirmed_at=? WHERE id=?",
                        (kind, json.dumps(check) if check else None, owner, now(), card_id))


def add_person_card(statement: str, kind: str, owner: str, observation_dp: str | None,
                    reason: str | None = None, check: dict | None = None) -> str:
    """The same card the Cards screen creates for the same text (same id, scope and fields)."""
    from ..api.routes_cards import Check, NewCard, create_card
    obs = get_index().one("SELECT id FROM single_observations WHERE dp_id=?", (observation_dp,)) if observation_dp else None
    body = NewCard(statement=statement, reason=reason, kind=kind, scope=dict(DEFAULT_SCOPE),
                   check=Check(**check) if check else None, owner=owner,
                   observation_id=obs["id"] if obs else None)
    return create_card(body)["id"]


def plan_confirmations() -> dict:
    """What the confirmations file means for the current cards: which card gets which kind and check."""
    conf = load_confirmations()
    matched = match_cards()
    confirm, add, report, used = [], [], [], set()
    for item, spec in sorted(conf["items"].items()):
        if spec["action"] == "add":
            add.append({"item": item, "statement": spec["statement"], "kind": spec.get("kind", "guidance"),
                        "observation_dp": spec.get("from_observation")})
            continue
        cands = [c for c in matched.get(item, []) if c["id"] not in used]
        if not cands:
            report.append(f"item {item}: SKIPPED, the loop proposed no pattern card for it")
            continue
        want = spec["kind"]
        check = spec.get("check")
        if check:
            check = {**check, "target": vocab.normalize_target(check["target"])}

        def rank(c):
            dc = c.get("draft_check") or {}
            return (c["suggested_kind"] != want, not (check and dc.get("action") == check["action"]), c["id"])

        card = sorted(cands, key=rank)[0]
        used.add(card["id"])
        confirm.append({"item": item, "card_id": card["id"], "kind": want,
                        "check": check if want == "hard_limit" else None})
    if conf.get("other_pattern_cards") == "confirm_as_guidance":
        for c in all_cards():
            if c["origin"] == "from_record" and c["id"] not in used and c["status"] == "candidate":
                confirm.append({"item": None, "card_id": c["id"], "kind": "guidance", "check": None})
    return {"owner": conf.get("owner", "Presenter"), "confirm": confirm, "add": add, "skipped": report}


def apply_confirmations() -> list[str]:
    plan = plan_confirmations()
    report = list(plan["skipped"])
    for c in plan["confirm"]:
        _set_card(c["card_id"], c["kind"], c["check"], plan["owner"])
        who = f"item {c['item']}" if c["item"] else "other pattern card"
        report.append(f"{who}: confirmed {c['card_id']} as {c['kind']}" + (f" with check {c['check']}" if c["check"] else ""))
    for a in plan["add"]:
        cid = add_person_card(a["statement"], a["kind"], plan["owner"], a["observation_dp"])
        report.append(f"item {a['item']}: added rule card {cid} ({a['kind']})")
    return report


def reset_demo() -> dict:
    """Every card back to candidate as the loop proposed it; person-added cards removed; cache kept.

    The held-back runs in the limits-only and with-cards conditions are cleared from the index (not
    from the cache), so the Evaluate screen starts empty and "Run the evaluation" fills it again.
    """
    idx = get_index()
    with idx.tx() as c:
        rows = c.execute("SELECT id, original FROM cards WHERE origin='from_record'").fetchall()
        for r in rows:
            o = json.loads(r["original"])
            c.execute("UPDATE cards SET statement=?, reason=?, reason_source=?, kind=?, scope=?, status='candidate', "
                      "owner=NULL, confirmed_at=NULL, check_json=NULL WHERE id=?",
                      (o["statement"], o["reason"], "record" if o["reason"] else None, o["suggested_kind"],
                       json.dumps(o["scope"]), r["id"]))
        person = [r["id"] for r in c.execute("SELECT id FROM cards WHERE origin='added_by_person'").fetchall()]
        for cid in person:
            c.execute("DELETE FROM card_evidence WHERE card_id=?", (cid,))
            c.execute("DELETE FROM cards WHERE id=?", (cid,))
        c.execute("UPDATE single_observations SET card_id=NULL")
        runs = [r["id"] for r in c.execute("SELECT id FROM runs WHERE condition IN ('limits_only','with_cards')").fetchall()]
        for rid in runs:
            for t in ("agent_decisions", "verdicts", "limit_blocks"):
                c.execute(f"DELETE FROM {t} WHERE run_id=?", (rid,))
            c.execute("DELETE FROM runs WHERE id=?", (rid,))
    from .scoring import compute_scores
    compute_scores()
    return {"pattern_cards_reset": len(rows), "person_cards_removed": len(person), "runs_cleared": len(runs)}


def precompute(progress: Callable[[str], None] = print) -> None:
    from ..agents.instructions import AGENTS
    from .. import llm
    from . import evaluate, judge, patterns, replay
    idx = get_index()
    all_ids = [r["id"] for r in idx.all("SELECT id FROM incidents ORDER BY id")]
    working = [r["id"] for r in idx.all("SELECT id FROM incidents WHERE split='working' ORDER BY id")]
    progress("1/5 baseline, both agents, all 18 incidents")
    runs = replay.replay_many(AGENTS, all_ids, "baseline")
    judge.judge_runs(runs)
    for rid in runs:
        idx.execute("UPDATE runs SET cards_key=? WHERE id=?", (evaluate.cards_key("baseline"), rid))
    progress(f"   model calls so far: {llm.cap_status()['calls']}")
    progress("2/5 pattern finding on the working-set baseline")
    res = patterns.find_patterns()
    progress(f"   {patterns.store_patterns(res)}")
    del working
    progress("3/5 applying seed/demo_confirmations.yaml")
    reset_demo()
    for line in apply_confirmations():
        progress("   " + line)
    progress("4/5 evaluation on the held-back incidents in three conditions")
    evaluate.run_evaluation(lambda d, t, s: (d % 20 == 0 or d == t) and progress(f"   {s}: {d}/{t}"))
    progress(f"   model calls so far: {llm.cap_status()['calls']}")
    progress("5/5 done. Run `make reset-demo` before presenting.")
