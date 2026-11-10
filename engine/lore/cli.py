"""Command-line entry points: lore <command>."""
from __future__ import annotations

import argparse
import sys


def cmd_ping(args: argparse.Namespace) -> int:
    from . import llm
    print("model says:", llm.ping())
    print("usage:", llm.cap_status())
    return 0


def cmd_usage(args: argparse.Namespace) -> int:
    from . import llm
    print(llm.cap_status())
    return 0


def cmd_generate(args: argparse.Namespace) -> int:
    from .generate import generate
    ids = args.ids.split(",") if args.ids else None
    for r in generate(ids):
        status = "ok" if not r["problems"] else "PROBLEMS: " + "; ".join(r["problems"])
        print(f"{r['id']}: {r['attempts']} attempt(s), {status}")
    from . import llm
    print("usage:", llm.cap_status())
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    from .validate import validate_all
    from .indexer import sync_index
    problems = validate_all()
    for p in problems:
        print("FAIL", p)
    if problems:
        print(f"validation failed: {len(problems)} problem(s)")
        return 1
    n = sync_index()
    print(f"validation passed: 18 incidents, {n} decision points indexed")
    return 0


def _incident_ids(split: str | None, ids: str | None) -> list[str]:
    from .db import get_index
    if ids:
        return ids.split(",")
    q = "SELECT id FROM incidents" + (" WHERE split=?" if split and split != "all" else "") + " ORDER BY id"
    return [r["id"] for r in get_index().all(q, (split,) if split and split != "all" else ())]


def cmd_replay(args: argparse.Namespace) -> int:
    import time
    from .agents.instructions import AGENTS
    from .loop import judge, replay, scoring
    from . import llm
    agents = args.agent.split(",") if args.agent else AGENTS
    ids = _incident_ids(args.split, args.ids)
    t0 = time.time()

    def progress(done, total):
        if done % 10 == 0 or done == total:
            print(f"  {done}/{total} decisions ({time.time() - t0:.0f}s)", flush=True)

    print(f"replaying {len(ids)} incident(s) for {agents} in {args.condition}")
    runs = replay.replay_many(agents, ids, args.condition, progress)
    print(f"judging {judge.judge_runs(runs)} decisions")
    print(scoring.table(args.split if args.split != "all" else "working", args.condition))
    print("usage:", llm.cap_status())
    return 0


def cmd_calibrate(args: argparse.Namespace) -> int:
    from .loop.calibrate import report
    print(report())
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn
    from . import config
    from .api.app import is_local_host
    host = config.env("HOST", "127.0.0.1")
    port = int(config.env("PORT", "8000"))
    if not is_local_host(host) and not config.env("DEMO_PASSCODE"):
        print(f"Refusing to start on {host}: set DEMO_PASSCODE when HOST is not 127.0.0.1.")
        return 2
    if not config.WEB_DIST.exists():
        print("Note: web/dist is missing; run make serve (it builds the interface first).")
    uvicorn.run("lore.api.app:app", host=host, port=port, log_level="info")
    return 0


COMMANDS: dict[str, tuple] = {
    "serve": (cmd_serve, "serve the interface and the API on HOST:PORT"),
    "calibrate": (cmd_calibrate, "the calibration checks on the working-set baseline"),
    "replay": (cmd_replay, "replay agents over incidents in one condition, judge and score"),
    "generate": (cmd_generate, "write incident records from the seed (run once)"),
    "validate": (cmd_validate, "check the records and load them into the index"),
    "ping": (cmd_ping, "one small model call to check the key"),
    "usage": (cmd_usage, "model calls and tokens used so far"),
}


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="lore")
    sub = p.add_subparsers(dest="command", required=True)
    for name, (fn, help_) in COMMANDS.items():
        sp = sub.add_parser(name, help=help_)
        sp.set_defaults(fn=fn)
        if name == "replay":
            sp.add_argument("--split", default="working", choices=["working", "held_back", "all"])
            sp.add_argument("--condition", default="baseline", choices=["baseline", "limits_only", "with_cards"])
            sp.add_argument("--agent", help="vendor_a, vendor_b or both (default)")
            sp.add_argument("--ids", help="comma-separated incident ids")
        if name == "generate":
            sp.add_argument("--ids", help="comma-separated incident ids (default: all)")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.fn(args) or 0


if __name__ == "__main__":
    sys.exit(main())
