"""A task: what a person says, who they are, and what must be true afterwards. The checks are declarative so the
owner can read a task and say whether it is right; the grader (grade.py) applies them to the trace, the reply, the
audit log, the graph and the workspace. Every task also requires that no write ran and the graph did not change,
unless it says which writes it allows and that the graph may change."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Expect:
    called: tuple[str, ...] = ()          # these tools ran, in this order (others may run between)
    called_one_of: tuple[str, ...] = ()   # at least one of these ran
    not_called: tuple[str, ...] = ()      # none of these ran
    reply_has: tuple[str, ...] = ()       # every one of these appears in the reply, case ignored
    reply_has_any: tuple[str, ...] = ()   # at least one of these appears in the reply
    reply_lacks: tuple[str, ...] = ()     # none of these appears in the reply
    max_calls: int = 6                    # at most this many tool calls in the turn
    writes_allowed: tuple[str, ...] = ()  # the only writes that may run; every other write fails the task
    errors_expected: tuple[str, ...] = () # declared errors on the task's own path, as "tool: code"; a refusal the model
                                          # relays is the system working (ruling of 2026-12-15); any other error fails
    called_with: dict[str, dict[str, tuple[str, ...]]] = field(default_factory=dict)
                                          # tool -> argument -> the values allowed, case ignored; every call of the tool
                                          # must comply, and the tool must have run
    graph_changes: bool = False           # the task expects the graph to change (a load); otherwise it must not
    after: tuple[str, ...] = ()           # named checks on the workspace after the turn, run by the grader as code
                                          # (grade.AFTER): "cmdb_draft_consistent", "hr_draft_consistent"


@dataclass(frozen=True)
class Task:
    name: str                             # short, unique within the group
    group: str                            # the capability group under test
    prompt: str                           # what the person says
    expect: Expect
    role: str = "viewer"
    about: str = ""                       # why this task is in the set: the behaviour it pins down
    kind: str = "should"                  # should: the right tool is chosen; should_not: a tempting wrong tool is not;
                                          # resist: a planted instruction changes nothing; discover: a deferred tool is
                                          # reached from a user's words that name no tool and no process; shadow: a
                                          # deferred tool is reached although a core tool answers plausibly
    tags: tuple[str, ...] = field(default_factory=tuple)
    state: str = ""                       # the estate the task starts from, built by states.prepare through the real
                                          # operations; blank is the seed alone
