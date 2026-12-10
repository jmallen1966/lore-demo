"""Pending actions (architecture.md, section 9, risk tiers). A confirm-tier call does not run: the dispatcher writes
a pending action and returns its preview, and the person who asked commits it in their own session in the panel, or
cancels it. An action is single-use, expires after fifteen minutes, and is bound to the person, the operation, the
arguments and the versions of the things it touches: the entities its arguments name, and the active mapping of a
dataset it names. If anything changed it is void. Nothing a model can call commits one: the three operations here
are exposed to the panel only. Records live under workspace/pending/<id>.json."""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from ...shared.context import RequestContext
from ...shared.errors import OperationError
from ..ports.graph import GraphStore, Scope
from ..ports.objectstore import ObjectStore
from ..registry import NamedError, Operation

PENDING = "pending/"
TTL = timedelta(minutes=15)
STAMP = "%Y%m%dT%H%M%SZ"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _hash(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


class PendingAction(BaseModel):
    id: str
    user_id: str                    # who asked; only they commit
    operation: str
    version: int
    title: str                      # what it would do, in a few words
    arguments: dict[str, Any]       # as validated, defaults filled
    arguments_hash: str
    targets: dict[str, str]         # what it touches -> its version when proposed
    preview: dict[str, Any]
    created_at: str
    expires_at: str
    state: str = "pending"          # pending, committed, cancelled, void
    why: str = ""                   # for void: expired or changed
    trace_id: str = ""
    decided_at: str = ""


def describe(operation: str, arguments: dict[str, Any], names: dict[str, str]) -> str:
    """The action in a few words, for the panel and the work list; `names` gives the entities the arguments name."""
    where = "/".join(str(arguments[k]) for k in ("source", "dataset") if arguments.get(k))
    if operation == "maintain_update_entity":
        who = names.get(str(arguments.get("entity_id", "")), "") or str(arguments.get("entity_id", ""))
        if arguments.get("status") == "retired":
            return f"Retire {who}"
        if arguments.get("status") == "active":
            return f"Bring {who} back"
        names_of = [str(k) for k in arguments.get("fields", {}) or {}] + ([str(arguments["field"])] if arguments.get("field") else [])
        if len(names_of) == 1 and arguments.get("field"):
            return f"Set {arguments['field']} of {who} to {arguments.get('value', '')}"
        if len(names_of) == 1:
            return f"Set {names_of[0]} of {who} to {(arguments.get('fields') or {}).get(names_of[0], '')}"
        return f"Set {', '.join(names_of[:-1])} and {names_of[-1]} of {who}" if names_of else f"Change {who}"
    if operation == "maintain_create_entity":
        return f"Create {arguments.get('kind', '')} {str(arguments.get('type', '')).lower()} {arguments.get('name', '')}".replace("  ", " ")
    if operation == "maintain_delete_relationship":
        a = names.get(str(arguments.get("from_id", "")), "") or str(arguments.get("from_id", ""))
        b = names.get(str(arguments.get("to_id", "")), "") or str(arguments.get("to_id", ""))
        return f"Remove {arguments.get('type', '')} from {a} to {b}"
    if operation == "admin_delete_graph":
        return "Empty the graph"
    if operation == "admin_delete_loads":
        return f"Delete the loads of {where}" if where else "Delete every load"
    if operation == "admin_delete_mappings":
        return f"Delete the mappings of {where}" if where else "Delete every mapping"
    return operation.replace("_", " ")


def ids_in(arguments: dict[str, Any]) -> list[str]:
    out: list[str] = []
    for k, v in arguments.items():
        if k == "id" or k.endswith("_id"):
            out.append(str(v))
        elif k.endswith("_ids") and isinstance(v, (list, tuple)):
            out.extend(str(x) for x in v)
    return out


class PendingActions:
    """The store and the binding rules. The dispatcher creates actions through it and the panel operations below
    decide them; `dispatcher` is set by the dispatcher itself, so a commit runs the operation on the one path."""

    def __init__(self, workspace: ObjectStore, graph: GraphStore):
        self.workspace = workspace
        self.graph = graph
        self.dispatcher: Any = None

    # -- creation, by the dispatcher
    def create(self, ctx: RequestContext, op: Operation, inp: BaseModel) -> PendingAction:
        scope = Scope(ctx.client_id, ctx.scope)
        arguments = inp.model_dump()
        names = self._names(scope, arguments)
        preview = op.preview(ctx, inp).model_dump() if op.preview else {"arguments": arguments, "entities": names}
        now = _now()
        action = PendingAction(id=uuid.uuid4().hex, user_id=ctx.user_id, operation=op.name, version=op.version,
                               title=describe(op.name, arguments, names), arguments=arguments, arguments_hash=_hash(arguments),
                               targets=self.versions(scope, arguments), preview=preview,
                               created_at=now.strftime(STAMP), expires_at=(now + TTL).strftime(STAMP),
                               trace_id=ctx.trace_id)
        self.save(action)
        return action

    def _names(self, scope: Scope, arguments: dict[str, Any]) -> dict[str, str]:
        """The names of the entities the arguments name, for the title and the plain preview."""
        names = {}
        for id in ids_in(arguments):
            e = self.graph.get_entity(scope, id)
            if e is not None:
                names[id] = str(e.fields.get("name", ""))
        return names

    def versions(self, scope: Scope, arguments: dict[str, Any]) -> dict[str, str]:
        """What the action touches, each with a mark of its state now: an entity's fields; a dataset's active
        mapping. Compared again at commit."""
        out: dict[str, str] = {}
        for id in ids_in(arguments):
            e = self.graph.get_entity(scope, id)
            if e is not None:
                out[id] = _hash(e.fields)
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
        if action.expires_at <= _now().strftime(STAMP):
            self._void(action, "expired")
            return "expired"
        scope = Scope(ctx.client_id, ctx.scope)
        if _hash(action.arguments) != action.arguments_hash or self.versions(scope, action.arguments) != action.targets:
            self._void(action, "changed")
            return "changed"
        return ""

    def _void(self, action: PendingAction, why: str) -> None:
        action.state, action.why, action.decided_at = "void", why, _now().strftime(STAMP)
        self.save(action)


def mine(workspace: ObjectStore, user_id: str) -> list[PendingAction]:
    now = _now().strftime(STAMP)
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


# ---------- the panel operations

class ActionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action_id: str = Field(description="The pending action's id.")


class NoArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ActionRow(BaseModel):
    action_id: str
    operation: str
    title: str
    preview: dict[str, Any]
    created_at: str
    expires_at: str


class ActionsOut(BaseModel):
    total: int
    actions: list[ActionRow]


class Decided(BaseModel):
    action_id: str
    operation: str
    title: str
    state: str
    result: dict[str, Any] = {}     # the operation's output, when committed


WHY = {"not_yours": "Only the person who asked for this action can decide it.",
       "decided": "This action was already decided.",
       "expired": "This action has expired; ask for it again.",
       "changed": "Something this action touches changed since it was proposed; ask for it again."}


def _row(a: PendingAction) -> ActionRow:
    return ActionRow(action_id=a.id, operation=a.operation, title=a.title, preview=a.preview, created_at=a.created_at,
                     expires_at=a.expires_at)


def approve_action(pending: PendingActions):
    def run(ctx: RequestContext, inp: ActionIn) -> Decided:
        a = pending.get(inp.action_id)
        if a is None:
            raise OperationError("no_such_action", "No pending action has that id.")
        why = pending.check(ctx, a)
        if why:
            raise OperationError("action_" + ("void" if why in ("expired", "changed") else why), WHY[why])
        result = pending.dispatcher.commit(ctx, a)
        a.state, a.decided_at = "committed", _now().strftime(STAMP)
        pending.save(a)
        return Decided(action_id=a.id, operation=a.operation, title=a.title, state=a.state, result=result)
    return run


def delete_action(pending: PendingActions):
    def run(ctx: RequestContext, inp: ActionIn) -> Decided:
        a = pending.get(inp.action_id)
        if a is None:
            raise OperationError("no_such_action", "No pending action has that id.")
        if a.user_id != ctx.user_id:
            raise OperationError("action_not_yours", WHY["not_yours"])
        if a.state != "pending":
            raise OperationError("action_decided", WHY["decided"])
        a.state, a.decided_at = "cancelled", _now().strftime(STAMP)
        pending.save(a)
        return Decided(action_id=a.id, operation=a.operation, title=a.title, state=a.state)
    return run


def list_actions(pending: PendingActions):
    def run(ctx: RequestContext, inp: NoArgs) -> ActionsOut:
        rows = [_row(a) for a in pending.mine(ctx.user_id)]
        return ActionsOut(total=len(rows), actions=rows)
    return run


def operations(pending: PendingActions) -> list[Operation]:
    own = (NamedError("no_such_action", "No pending action has that id."),
           NamedError("action_not_yours", WHY["not_yours"]),
           NamedError("action_decided", WHY["decided"]))
    return [
        Operation(
            name="review_approve_action",
            version=1,
            group="My work",
            loading="core",
            description=("The person who asked for a pending action commits it: the operation runs as them, once, "
                         "if nothing it touches changed and its time has not run out. Panel only."),
            input_model=ActionIn,
            output_model=Decided,
            kind="write",
            risk_tier="direct",
            audit_event="action_committed",
            display_hint="pending",
            errors=own + (NamedError("action_void", "The action expired or what it touches changed."),),
            exposure="panel",
            handler=approve_action(pending),
        ),
        Operation(
            name="review_delete_action",
            version=1,
            group="My work",
            loading="core",
            description="The person who asked for a pending action cancels it. Panel only.",
            input_model=ActionIn,
            output_model=Decided,
            kind="write",
            risk_tier="direct",
            audit_event="action_cancelled",
            display_hint="pending",
            errors=own,
            exposure="panel",
            handler=delete_action(pending),
        ),
        Operation(
            name="review_list_actions",
            version=1,
            group="My work",
            loading="core",
            description="The person's own pending actions, oldest first: what each would do and when it expires. Panel only.",
            input_model=NoArgs,
            output_model=ActionsOut,
            kind="read",
            risk_tier="direct",
            audit_event="actions_listed",
            display_hint="pending",
            exposure="panel",
            handler=list_actions(pending),
        ),
    ]
