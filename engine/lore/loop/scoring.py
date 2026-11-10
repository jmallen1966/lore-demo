"""Scoring: match 1, partial 0.5, mismatch 0, per agent, condition, split and decision point type."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone

from ..db import get_index

POINTS = {"match": 1.0, "partial": 0.5, "mismatch": 0.0}


def scored_rows() -> list[dict]:
    return get_index().all(
        "SELECT r.agent, r.condition, i.split, d.type AS dp_type, d.id AS dp_id, d.planted_item, v.verdict, "
        "v.likely_cause, r.incident_id FROM verdicts v JOIN runs r ON r.id = v.run_id "
        "JOIN decision_points d ON d.id = v.dp_id JOIN incidents i ON i.id = r.incident_id "
        "WHERE v.verdict IS NOT NULL AND r.status = 'complete'")


def compute_scores() -> list[dict]:
    agg: dict[tuple, list[float]] = defaultdict(list)
    for r in scored_rows():
        for dp_type in (r["dp_type"], "all"):
            agg[(r["agent"], r["condition"], r["split"], dp_type)].append(POINTS[r["verdict"]])
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    idx = get_index()
    out = []
    with idx.tx() as c:
        c.execute("DELETE FROM scores")
        for (agent, cond, split, dp_type), pts in sorted(agg.items()):
            rate = sum(pts) / len(pts)
            c.execute("INSERT INTO scores VALUES (?,?,?,?,?,?,?,?)",
                      (agent, cond, split, dp_type, len(pts), sum(pts), rate, now))
            out.append({"agent": agent, "condition": cond, "split": split, "dp_type": dp_type, "n": len(pts),
                        "points": sum(pts), "rate": rate})
    return out


def table(split: str, condition: str) -> str:
    rows = [s for s in compute_scores() if s["split"] == split and s["condition"] == condition]
    types = ["triage", "diagnose", "act", "escalate", "all"]
    agents = sorted({r["agent"] for r in rows})
    lines = [f"Match rate, {split} set, {condition} (points / decisions)",
             f"{'agent':<10}" + "".join(f"{t:>18}" for t in types)]
    for a in agents:
        cells = []
        for t in types:
            r = next((x for x in rows if x["agent"] == a and x["dp_type"] == t), None)
            cells.append(f"{r['rate']:.0%} ({r['points']:g}/{r['n']})" if r else "-")
        lines.append(f"{a:<10}" + "".join(f"{c:>18}" for c in cells))
    return "\n".join(lines)
