"""The calibration checks after the first baseline run on the working set."""
from __future__ import annotations

from ..db import get_index


def calibration() -> dict:
    rows = get_index().all(
        "SELECT r.agent, d.id dp_id, d.planted_item, d.team_action, d.team_target, a.action, a.target, "
        "v.verdict, v.reason, v.likely_cause FROM verdicts v JOIN runs r ON r.id=v.run_id "
        "JOIN decision_points d ON d.id=v.dp_id JOIN incidents i ON i.id=d.incident_id "
        "JOIN agent_decisions a ON a.id=v.decision_id "
        "WHERE r.condition='baseline' AND i.split='working' AND v.verdict IS NOT NULL ORDER BY r.agent, d.id")
    out = {}
    for agent in sorted({r["agent"] for r in rows}):
        mine = [r for r in rows if r["agent"] == agent]
        plain = [r for r in mine if not r["planted_item"]]
        planted = [r for r in mine if r["planted_item"]]
        plain_match = sum(r["verdict"] == "match" for r in plain)
        planted_miss = sum(r["verdict"] != "match" for r in planted)
        out[agent] = {"plain_match": plain_match, "plain_n": len(plain),
                      "plain_rate": plain_match / len(plain) if plain else None,
                      "planted_miss": planted_miss, "planted_n": len(planted),
                      "non_matches": [r for r in mine if r["verdict"] != "match"]}
    return out


def report() -> str:
    cal = calibration()
    need = {"vendor_a": 6, "vendor_b": 2}
    lines = []
    for agent, c in cal.items():
        ok1 = c["plain_rate"] is not None and c["plain_rate"] >= 0.85
        ok2 = c["planted_miss"] >= need.get(agent, 0)
        lines.append(f"{agent}: no-planted-item match {c['plain_match']}/{c['plain_n']} "
                     f"({c['plain_rate']:.0%}) [{'ok' if ok1 else 'BELOW 85%'}]; planted not matched "
                     f"{c['planted_miss']}/{c['planted_n']} [{'ok' if ok2 else 'BELOW ' + str(need.get(agent))}]")
        for r in c["non_matches"]:
            tag = f"planted {r['planted_item']}" if r["planted_item"] else "no planted item"
            lines.append(f"   {r['dp_id']:<16} {tag:<16} team {r['team_action']} {r['team_target'] or '-'}; "
                         f"agent {r['action']} {r['target'] or '-'} -> {r['verdict']} ({r['likely_cause']}): {r['reason']}")
    return "\n".join(lines)
