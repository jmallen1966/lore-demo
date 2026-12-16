"""Pending actions (architecture.md, section 9, risk tiers). A confirm-tier call does not run: the dispatcher writes
a pending action and returns its preview, and the person who asked commits it in their own session in the panel, or
cancels it. An action is single-use, expires after fifteen minutes, and is bound to the person, the operation, the
arguments and the versions of the things it touches: the entities its arguments name, and the active mapping of a
dataset it names. If anything changed it is void. Nothing a model can call commits one: the three operations that
decide an action (actions.py) are exposed to the panel only. Records live under workspace/pending/<id>.json."""
from __future__ import annotations

import hashlib
import json
import threading
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from pydantic import BaseModel

from ...shared.context import RequestContext
from ...shared.stamps import STAMP
from ..ports.graph import GraphStore, Scope
from ..ports.objectstore import ObjectStore
from ..registry import Operation

PENDING = "pending/"
TTL = timedelta(minutes=15)


def now_stamp() -> str:
    return datetime.now(timezone.utc).strftime(STAMP)


def _hash(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


def ids_in(arguments: dict[str, Any]) -> list[str]:
    """The ids an operation's arguments name: id, *_id and the members of *_ids. What an action is bound to, and
    the only argument values the audit log records."""
    out: list[str] = []
    for k, v in arguments.items():
        if k == "id" or k.endswith("_id"):
            out.append(str(v))
        elif k.endswith("_ids") and isinstance(v, (list, tuple)):
            out.extend(str(x) for x in v)
    return out


class PendingAction(BaseModel):
    id: str
    user_id: str                    # who asked; only they commit
    operation: str
    version: int
    title: str                      # what it would do, in a few words: the preview's title
    arguments: dict[str, Any]       # as validated, defaults filled
    arguments_hash: str
    targets: dict[str, str]         # what it touches -> its version when proposed
    preview: dict[str, Any]
    created_at: str
    expires_at: str
    state: str = "pending"          # pending, committing, committed, cancelled, void
    why: str = ""                   # for void: expired or changed
    trace_id: str = ""
    decided_at: str = ""


class PendingActions:
    """The store and the binding rules. The dispatcher creates actions through it and the panel operations in
    actions.py decide them."""

    def __init__(self, workspace: ObjectStore, graph: GraphStore):
        self.workspace = workspace
        self.graph = graph
        self._locks: dict[str, threading.Lock] = {}
        self._locks_lock = threading.Lock()

    def lock_for(self, action_id: str) -> threading.Lock:
        """One lock per action in this process, held from the check to the saved outcome, so two approvals at once
        (a double click, a retry) run the operation once. Across processes the saved state `committing` is the mark."""
        with self._locks_lock:
            return self._locks.setdefault(action_id, threading.Lock())

    # -- creation, by the dispatcher
    def create(self, ctx: RequestContext, op: Operation, inp: BaseModel) -> PendingAction:
        """The action as proposed. Its title comes from the operation's preview, which says in a few words what it
        would do; an operation without a preview shows its arguments and the names of the entities they name."""
        scope = Scope(ctx.client_id, ctx.scope)
        arguments = inp.model_dump()
        if op.preview:
            preview = op.preview(ctx, inp).model_dump()
        else:
            preview = {"arguments": arguments, "entities": self._names(scope, arguments)}
        title = str(preview.get("title") or op.name.replace("_", " "))
        now = datetime.now(timezone.utc)
        action = PendingAction(id=uuid.uuid4().hex, user_id=ctx.user_id, operation=op.name, version=op.version,
                               title=title, arguments=arguments, arguments_hash=_hash(arguments),
                               targets=self.versions(scope, arguments), preview=preview,
                               created_at=now.strftime(STAMP), expires_at=(now + TTL).strftime(STAMP),
                               trace_id=ctx.trace_id)
        self.save(action)
        return action

    def _names(self, scope: Scope, arguments: dict[str, Any]) -> dict[str, str]:
        found = self.graph.get_entities(scope, ids_in(arguments))
        return {id: str(e.fields.get("name", "")) for id, e in found.items()}

    def versions(self, scope: Scope, arguments: dict[str, Any]) -> dict[str, str]:
        """What the action touches, each with a mark of its state now: an entity's fields; a dataset's active
        mapping. Compared again at commit."""
        out = {id: _hash(e.fields) for id, e in self.graph.get_entities(scope, ids_in(arguments)).items()}
        if arguments.get("source") and arguments.get("dataset"):
            raw = self.workspace.get(f"active/{arguments['source']}/{arguments['dataset']}.json")
            out[f"mapping:{arguments['source']}/{arguments['dataset']}"] = _hash(raw.decode("utf-8") if raw else "")
        return out

    # -- the store
    def save(self, action: PendingAction) -> None:
        self.workspace.put(f"{PENDING}{action.id}.json", action.model_dump_json().encode())

    def get(self, action_id: str) -> PendingAction | None:
        raw = self.workspace.get(f"{PENDING}{action_id}.json")
        return PendingAction.model_validate_json(raw) if raw else None

    def mine(self, user_id: str) -> list[PendingAction]:
        """The person's actions still open, oldest first; ones past their time are marked void on the way."""
        return mine(self.workspace, user_id)

    # -- the rules
    def check(self, ctx: RequestContext, action: PendingAction) -> str:
        """Why the action cannot be committed, or an empty string. Marks it void when its time or its world moved."""
        if action.user_id != ctx.user_id:
            return "not_yours"
        if action.state != "pending":
            return "decided"
        if action.expires_at <= now_stamp():
            self._void(action, "expired")
            return "expired"
        scope = Scope(ctx.client_id, ctx.scope)
        if _hash(action.arguments) != action.arguments_hash or self.versions(scope, action.arguments) != action.targets:
            self._void(action, "changed")
            return "changed"
        return ""

    def _void(self, action: PendingAction, why: str) -> None:
        action.state, action.why, action.decided_at = "void", why, now_stamp()
        self.save(action)


def mine(workspace: ObjectStore, user_id: str) -> list[PendingAction]:
    """The person's open actions from the store alone, for the work list as well as the panel."""
    now = now_stamp()
    out = []
    for o in workspace.list(PENDING):
        raw = workspace.get(o.key)
        if not raw:
            continue
        a = PendingAction.model_validate_json(raw)
        if a.user_id != user_id or a.state != "pending":
            continue
        if a.expires_at <= now:
            a.state, a.why, a.decided_at = "void", "expired", now
            workspace.put(o.key, a.model_dump_json().encode())
            continue
        out.append(a)
    return sorted(out, key=lambda a: a.created_at)
