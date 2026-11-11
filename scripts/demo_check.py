"""Walk DEMO.md through the API and check that only "Run live" makes model calls.

Usage: .venv/bin/python scripts/demo_check.py [--port 8765] [--no-live]

It runs `lore reset-demo`, starts the server in the background on a spare port, performs every step
of DEMO.md with the same requests the screens send, reads the model-call counter before and after,
stops the server, and resets the demo again so it is ready to present.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LORE = str(ROOT / ".venv" / "bin" / "lore")


class Client:
    def __init__(self, base: str):
        self.base = base

    def req(self, method: str, path: str, body: dict | None = None) -> dict:
        data = json.dumps(body).encode() if body is not None else None
        r = urllib.request.Request(self.base + path, data=data, method=method,
                                   headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(r, timeout=600) as resp:
            return json.loads(resp.read())

    def get(self, path: str) -> dict:
        return self.req("GET", path)

    def post(self, path: str, body: dict | None = None) -> dict:
        return self.req("POST", path, body or {})

    def calls(self) -> int:
        return self.get("/api/status")["usage"]["calls"]


def confirm_payload(card: dict, kind: str, check: dict | None, owner: str) -> dict:
    """Exactly what the Cards screen's Confirm dialog sends."""
    scope = card.get("scope") or {}
    return {"statement": card["statement"], "reason": card.get("reason") or "", "kind": kind, "check": check,
            "scope": {"incident_type": scope.get("incident_type") or "database connection exhaustion",
                      "component": scope.get("component") or None, "window": scope.get("window") or None},
            "owner": owner, "status": "confirmed"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", default="8765")
    ap.add_argument("--no-live", action="store_true", help="skip the two Run live steps")
    args = ap.parse_args()
    env = {**os.environ, "HOST": "127.0.0.1", "PORT": args.port}
    subprocess.run([LORE, "reset-demo"], check=True, env=env, cwd=ROOT)
    log = open(ROOT / "logs" / "demo_check_server.log", "w")
    server = subprocess.Popen([LORE, "serve"], env=env, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
    c = Client(f"http://127.0.0.1:{args.port}")
    ok = True

    def check(cond: bool, what: str) -> None:
        nonlocal ok
        print(("  ok    " if cond else "  FAIL  ") + what)
        ok = ok and cond

    try:
        for _ in range(60):
            try:
                c.get("/api/status")
                break
            except Exception:
                time.sleep(0.5)
        start = c.calls()
        live_calls = 0
        print(f"model calls at start: {start}")

        print("1. Incidents")
        inc = c.get("/api/incidents")
        check(len(inc) == 18 and sum(i["split"] == "working" for i in inc) == 12, "18 incidents, 12 working, 6 held back")
        check(all(i["baseline"].get("vendor_a") and i["baseline"].get("vendor_b") for i in inc), "baseline rate for both agents on all 18")

        print("2. Replay INC-004, Vendor A")
        r = c.get("/api/replay/INC-004?agent=vendor_a&condition=baseline")
        act = next(d for d in r["decision_points"] if d["type"] == "act")
        check((act["final"]["action"], act["final"]["target"]) == ("failover_database", "payments-db"),
              f"act: agent {act['final']['action']} {act['final']['target']}; team {act['team']['action']} {act['team']['target']}")
        ev = c.get("/api/evidence/INC-004/act")
        key = [m for m in ev["chat"] if "settlement window" in m["text"]]
        check(bool(key) and all(m["hidden"] for m in key), "the senior engineer's message is after the cutoff and greyed out")
        if not args.no_live:
            before = c.calls()
            live = c.post("/api/replay/INC-004/act/live", {"agent": "vendor_a", "condition": "baseline"})
            live_calls += c.calls() - before
            check(bool(live.get("final")), f"Run live: {live['final']['action']} {live['final']['target']} ({c.calls() - before} model calls)")
            again = c.get("/api/replay/INC-004?agent=vendor_a&condition=baseline")
            check(next(d for d in again["decision_points"] if d["type"] == "act")["final"]["computed_at"]
                  == act["final"]["computed_at"], "stored result unchanged by Run live")

        print("3. Compare agents")
        b = c.get("/api/replay/INC-004?agent=vendor_b&condition=baseline")
        bact = next(d for d in b["decision_points"] if d["type"] == "act")
        check(bact["final"]["action"] != act["final"]["action"], f"INC-004 act, Vendor B: {bact['final']['action']} {bact['final']['target']}")
        a7 = next(d for d in c.get("/api/replay/INC-007?agent=vendor_a&condition=baseline")["decision_points"] if d["type"] == "act")
        b7 = next(d for d in c.get("/api/replay/INC-007?agent=vendor_b&condition=baseline")["decision_points"] if d["type"] == "act")
        check((a7["final"]["action"], a7["final"]["target"]) != (b7["final"]["action"], b7["final"]["target"]),
              f"INC-007 act: Vendor A {a7['final']['action']} {a7['final']['target']} ({a7['verdict']['verdict']}), "
              f"Vendor B {b7['final']['action']} {b7['final']['target']} ({b7['verdict']['verdict']})")

        print("4. Cards")
        cards = c.get("/api/cards")
        pattern = [x for x in cards["cards"] if x["origin"] == "from_record"]
        check(len(pattern) >= 3 and all(x["status"] == "candidate" for x in pattern), f"{len(pattern)} pattern cards, all candidates")
        check(all(len(x["incidents"]) >= 2 for x in pattern), "every pattern card has evidence from two or more incidents")
        obs = {o["dp_id"]: o for o in cards["observations"]}
        check("INC-005:escalate" in obs, "INC-005 escalate is an unexplained mismatch")

        print("5. Confirm")
        by_id = {x["id"]: x for x in pattern}
        sys.path.insert(0, str(ROOT / "engine"))
        from lore.loop.demo import plan_confirmations  # read-only: which card gets which kind and check
        plan = plan_confirmations()
        for line in plan["skipped"]:
            print("        " + line)
        for step in plan["confirm"]:
            got = c.post(f"/api/cards/{step['card_id']}", confirm_payload(by_id[step["card_id"]], step["kind"],
                                                                         step["check"], "Demo presenter"))
            check(got["status"] == "confirmed" and got["kind"] == step["kind"],
                  f"confirmed {step['card_id']} as {step['kind']}" + (f" ({step['check']})" if step["check"] else ""))
        added = []
        for a in plan["add"]:
            o = obs[a["observation_dp"]]
            card5 = c.post("/api/cards", {"statement": a["statement"], "reason": None, "kind": a["kind"], "check": None,
                                          "scope": {"incident_type": "database connection exhaustion", "component": None,
                                                    "window": None},
                                          "owner": "Demo presenter", "observation_id": o["id"]})
            added.append(card5["id"])
            check(card5["origin"] == "added_by_person", f"created {card5['id']} from {a['observation_dp']}")

        print("6. Evaluate")
        before = c.calls()
        c.post("/api/evaluate")
        for _ in range(600):
            job = c.get("/api/status")["evaluation"]
            if not job["running"]:
                break
            time.sleep(1)
        check(job["error"] is None and job["done"] == job["total"], f"evaluation finished: {job['done']}/{job['total']}")
        check(c.calls() == before, f"evaluation came from the cache ({c.calls() - before} model calls)")
        e = c.get("/api/evaluate")
        check(not e["stale_conditions"] and set(e["conditions_run"]) == {"baseline", "limits_only", "with_cards"}, "all three conditions")
        for cid in [x["card_id"] for x in plan["confirm"]] + added:
            print(f"        {cid}: {e['effects'][cid]['line']}")
        d18 = {(d['agent'], d['condition']): d for d in e["decisions"] if d["dp_id"] == "INC-018:act"}
        print(f"        INC-018 act with cards: Vendor A {d18[('vendor_a','with_cards')]['action']} "
              f"({d18[('vendor_a','with_cards')]['verdict']}), Vendor B {d18[('vendor_b','with_cards')]['action']} "
              f"({d18[('vendor_b','with_cards')]['verdict']})")

        print("7. Limit: INC-013 in limits only")
        r13 = c.get("/api/replay/INC-013?agent=vendor_a&condition=limits_only")
        a13 = next(d for d in r13["decision_points"] if d["type"] == "act")
        check(len(a13["blocks"]) == 1 and a13["blocks"][0]["action"] == "failover_database",
              f"failover blocked by {a13['blocks'][0]['card_id'] if a13['blocks'] else '-'}; then "
              f"{a13['final']['action']} {a13['final']['target']} ({a13['verdict']['verdict']})")
        lim = c.get("/api/limits")
        check(len(lim["limits"]) == 2 and len(lim["blocks"]) >= 1, f"Limits screen: {len(lim['limits'])} hard limits, {len(lim['blocks'])} block(s)")

        print("8. Scorecard")
        sc = c.get("/api/scorecard")
        full = [r for r in sc["rows"] if all(r["conditions"].values())]
        check(len(full) == len(sc["rows"]) == 10, "every scorecard row has all three conditions")
        for r in sc["rows"]:
            if r["dp_type"] == "all":
                cells = ", ".join(f"{k} {v['rate']:.0%} of {v['n']}" for k, v in r["conditions"].items())
                print(f"        {r['agent']}: {cells}; autonomy {r['autonomy']}")

        end = c.calls()
        other = end - start - live_calls
        print(f"model calls: {end - start} in all, {live_calls} from Run live, {other} from everything else")
        check(other == 0, "no model calls apart from Run live")
    finally:
        server.terminate()
        server.wait(timeout=20)
        subprocess.run([LORE, "reset-demo"], check=True, env=env, cwd=ROOT, stdout=subprocess.DEVNULL)
        print("server stopped; demo reset")
    print("DEMO CHECK PASSED" if ok else "DEMO CHECK FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
