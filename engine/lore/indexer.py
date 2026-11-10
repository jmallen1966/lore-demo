"""Load incident records into the index: pointers to records and the decision points."""
from __future__ import annotations

import json

from .db import get_index
from .store import get_store


def sync_index() -> int:
    store, idx = get_store(), get_index()
    n = 0
    with idx.tx() as c:
        for inc_id in store.list_incidents():
            meta = store.read_json(inc_id, "meta.json")
            dec = store.read_json(inc_id, "decisions.json")
            c.execute("INSERT OR REPLACE INTO incidents (id, title, start, end, service, split, summary, cause) "
                      "VALUES (?,?,?,?,?,?,?,?)",
                      (meta["id"], meta["title"], meta["start"], meta["end"], meta["service"], meta["split"],
                       meta["summary"], dec["cause"]))
            for dp in dec["decision_points"]:
                c.execute("INSERT OR REPLACE INTO decision_points (id, incident_id, type, seq, cutoff, decided_at, "
                          "team_action, team_target, also_acceptable, planted_item, judge_skip, skip_reason) "
                          "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                          (dp["id"], inc_id, dp["type"], dp["seq"], dp["cutoff"], dp["decided_at"],
                           dp["team"]["action"], dp["team"]["target"], json.dumps(dp.get("also_acceptable") or []),
                           dp.get("planted_item"), 1 if dp.get("judge") == "skip" else 0, dp.get("skip_reason")))
                n += 1
    return n
