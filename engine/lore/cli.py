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


COMMANDS: dict[str, tuple] = {
    "ping": (cmd_ping, "one small model call to check the key"),
    "usage": (cmd_usage, "model calls and tokens used so far"),
}


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="lore")
    sub = p.add_subparsers(dest="command", required=True)
    for name, (fn, help_) in COMMANDS.items():
        sp = sub.add_parser(name, help=help_)
        sp.set_defaults(fn=fn)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.fn(args) or 0


if __name__ == "__main__":
    sys.exit(main())
