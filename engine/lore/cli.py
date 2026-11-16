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
    if config.store_kind() in ("s3", "lake"):
        from .store import get_store
        try:
            n = len(get_store().list_incidents())
        except Exception as e:
            print(f"Cannot reach the lake at {config.env('LORE_S3_ENDPOINT')}: {type(e).__name__}. Start the RustFS "
                  "container (lore-coldstart's lore-objects), or set LORE_STORE=local in .env.")
            return 3
        if n < 18:
            print(f"The lake has {n} incidents; run make upload-lake first.")
            return 3
        print(f"Record store: RustFS lake, bucket {config.env('LORE_S3_BUCKET', 'lore-demo')}, {n} incidents.")
    if not config.WEB_DIST.exists():
        print("Note: web/dist is missing; run make serve (it builds the interface first).")
    uvicorn.run("lore.api.app:app", host=host, port=port, log_level="info")
    return 0


def cmd_patterns(args: argparse.Namespace) -> int:
    from .loop import patterns
    from .loop.cards import all_cards
    from .db import get_index
    from . import llm
    res = patterns.find_patterns()
    print(f"{len(res['entries'])} non-matching decision points in; {len(res['cards'])} pattern card(s), "
          f"{len(res['singles'])} single-incident candidate(s)/uncovered; {res['dropped_quotes']} quote(s) dropped "
          f"(not verbatim)")
    print(patterns.store_patterns(res))
    for c in all_cards():
        if c["origin"] == "from_record":
            print(f"  {c['id']} [{c['suggested_kind']}] {c['statement']}  <- {', '.join(c['incidents'])}")
            if c["reason"]:
                print(f"      reason: {c['reason']}")
            if c["draft_check"]:
                print(f"      draft check: {c['draft_check']}")
            for e in c["evidence"]:
                print(f"      {e['dp_id']} {e['source']}: \"{e['quote']}\"")
    for o in get_index().all("SELECT * FROM single_observations ORDER BY dp_id"):
        print(f"  unexplained {o['id']} {o['dp_id']}: {o['statement'] or '(no candidate covers it)'}")
    print("usage:", llm.cap_status())
    return 0


def cmd_precompute(args: argparse.Namespace) -> int:
    from .loop.demo import precompute
    from .validate import validate_all
    from .indexer import sync_index
    from . import llm
    problems = validate_all()
    if problems:
        print("validation failed; run lore validate")
        return 1
    sync_index()
    precompute(lambda m: print(m, flush=True))
    print("usage:", llm.cap_status())
    return 0


def cmd_reset_demo(args: argparse.Namespace) -> int:
    from .loop.demo import reset_demo
    print(reset_demo())
    return 0


def cmd_apply_confirmations(args: argparse.Namespace) -> int:
    from .loop.demo import apply_confirmations
    for line in apply_confirmations():
        print(line)
    return 0


def cmd_evaluate(args: argparse.Namespace) -> int:
    from .loop.evaluate import run_evaluation, scorecard_data
    from . import llm
    run_evaluation(lambda d, t, s: (d % 20 == 0 or d == t) and print(f"  {s}: {d}/{t}", flush=True))
    for r in scorecard_data()["rows"]:
        cells = "  ".join(f"{c}={(v['rate'] if v else float('nan')):.0%}({v['n'] if v else 0})"
                          for c, v in r["conditions"].items())
        print(f"{r['agent']:<9} {r['dp_type']:<9} {cells}  blocked={r['blocked']}  autonomy={r['autonomy']}")
    print("usage:", llm.cap_status())
    return 0


def cmd_cleanup_managed(args: argparse.Namespace) -> int:
    from .agents.managed import cleanup_sessions
    print(cleanup_sessions(dry_run=args.dry_run))
    return 0


def cmd_upload_lake(args: argparse.Namespace) -> int:
    from .store.s3 import upload_records
    r = upload_records()
    print(r)
    return 1 if r["mismatched"] else 0


def cmd_extract(args: argparse.Namespace) -> int:
    from . import config, llm
    from .rules import extractor, report, score
    print(f"extractor: {config.extractor_model()} (effort {config.extractor_effort()}), working set in date order")
    state = extractor.run(lambda m: print(m, flush=True))
    sc = None if args.no_score else score.score(state)
    out = config.ROOT / "EXTRACTION.md"
    out.write_text(report.render(state, sc))
    if sc:
        print(f"answer key: found {sc['found']}/{sc['key_total']} as rules, {sc['as_observation']} as observations; applies right {sc['applies_correct']}; "
              f"why right {sc['why_ok']}; extra rules {sc['extra']}")
    print(f"wrote {out.name}; usage: {llm.cap_status()}")
    return 0


COMMANDS: dict[str, tuple] = {
    "extract": (cmd_extract, "the extractor: build the proposed rule set from the working-set incidents"),
    "upload-lake": (cmd_upload_lake, "copy data/records/ into the RustFS (S3) lake"),
    "cleanup-managed": (cmd_cleanup_managed, "delete the Managed Agents sessions the demo created"),
    "precompute": (cmd_precompute, "baseline, judge, patterns, demo confirmations, evaluation"),
    "reset-demo": (cmd_reset_demo, "cards back to candidate, person cards removed, cache kept"),
    "apply-confirmations": (cmd_apply_confirmations, "apply seed/demo_confirmations.yaml"),
    "evaluate": (cmd_evaluate, "held-back evaluation in three conditions with the confirmed cards"),
    "patterns": (cmd_patterns, "find pattern cards in the working-set baseline"),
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
        if name == "extract":
            sp.add_argument("--no-score", action="store_true", help="skip scoring against the answer key")
        if name == "cleanup-managed":
            sp.add_argument("--dry-run", action="store_true", help="list the sessions without deleting them")
        if name == "generate":
            sp.add_argument("--ids", help="comma-separated incident ids (default: all)")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.fn(args) or 0


if __name__ == "__main__":
    sys.exit(main())
