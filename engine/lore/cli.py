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


COMMANDS: dict[str, tuple] = {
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
        if name == "generate":
            sp.add_argument("--ids", help="comma-separated incident ids (default: all)")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.fn(args) or 0


if __name__ == "__main__":
    sys.exit(main())
