"""python -m app.eval [--group Explore ...] [--trials N] [--provider claude|fake] [--model NAME]; exits 1 when a group is under its bar

Runs on the in-memory fakes whatever .env says: the store settings are pinned before anything is imported. The model
is real unless --provider fake, which exercises the runner with no model behind it."""
from __future__ import annotations

import argparse
import os
import sys

os.environ.update(LORE_GRAPH_STORE="fake", LORE_OBJECT_STORE="fake", LORE_AUDIT_SINK="fake", LORE_MCP_URL="")   # never a live store

from . import run as runner  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m app.eval", description="Run the evaluation set on the fakes.")
    p.add_argument("--group", action="append", choices=sorted(runner.GROUPS), help="a group to run; default every group")
    p.add_argument("--trials", type=int, default=1, help="runs per task; the result is a pass rate")
    p.add_argument("--provider", choices=("claude", "fake"), default="claude")
    p.add_argument("--model", default=None, help="the model, for the claude provider; default LORE_ASSISTANT_MODEL")
    a = p.parse_args(argv)
    if a.provider == "fake":
        from ..assistant.fake import FakeProvider
        provider = FakeProvider()
    else:
        from ..assistant.claude import ClaudeProvider
        provider = ClaudeProvider(model=a.model)
    run = runner.run_groups(a.group or sorted(runner.GROUPS), provider, trials=a.trials)
    print(runner.report(run))
    print(f"written to {run['folder']}")
    return 0 if run["gate"] else 1          # the gate: the run's pass rate at or above the one bar (run.BAR), not every task passing


if __name__ == "__main__":
    sys.exit(main())
