"""The three panel operations that decide a pending action: approve, cancel, list. They are part of the dispatcher
because approving runs the proposed operation on the dispatcher's own path (commit), re-authorized and audited as
committed; a dispatcher given pending actions registers them itself. Exposed to the panel only: nothing a model can
call commits an action."""
from __future__ import annotations

from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, ConfigDict, Field

from ...shared.context import RequestContext
from ...shared.errors import OperationError
from ..registry import NamedError, Operation
from .pending import PendingAction, now_stamp

if TYPE_CHECKING:
    from . import Dispatcher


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
       "decided": "This action was already decided, or is being committed now.",
       "expired": "This action has expired; ask for it again.",
       "changed": "Something this action touches changed since it was proposed; ask for it again."}


def _row(a: PendingAction) -> ActionRow:
    return ActionRow(action_id=a.id, operation=a.operation, title=a.title, preview=a.preview, created_at=a.created_at,
                     expires_at=a.expires_at)


def approve_action(d: Dispatcher):
    pending = d.pending

    def run(ctx: RequestContext, inp: ActionIn) -> Decided:
        with pending.lock_for(inp.action_id):
            a = pending.get(inp.action_id)          # read under the lock: the state another approval may have set
            if a is None:
                raise OperationError("no_such_action", "No pending action has that id.")
            why = pending.check(ctx, a)
            if why:
                raise OperationError("action_" + ("void" if why in ("expired", "changed") else why), WHY[why])
            a.state = "committing"                  # the mark for another process, before anything runs
            pending.save(a)
            try:
                result = d.commit(ctx, a)
            except Exception:
                a.state = "pending"                 # nothing ran; the person may try again
                pending.save(a)
                raise
            a.state, a.decided_at = "committed", now_stamp()
            pending.save(a)
        return Decided(action_id=a.id, operation=a.operation, title=a.title, state=a.state, result=result)
    return run


def delete_action(d: Dispatcher):
    pending = d.pending

    def run(ctx: RequestContext, inp: ActionIn) -> Decided:
        a = pending.get(inp.action_id)
        if a is None:
            raise OperationError("no_such_action", "No pending action has that id.")
        if a.user_id != ctx.user_id:
            raise OperationError("action_not_yours", WHY["not_yours"])
        if a.state != "pending":
            raise OperationError("action_decided", WHY["decided"])
        a.state, a.decided_at = "cancelled", now_stamp()
        pending.save(a)
        return Decided(action_id=a.id, operation=a.operation, title=a.title, state=a.state)
    return run


def list_actions(d: Dispatcher):
    def run(ctx: RequestContext, inp: NoArgs) -> ActionsOut:
        rows = [_row(a) for a in d.pending.mine(ctx.user_id)]
        return ActionsOut(total=len(rows), actions=rows)
    return run


def operations(d: Dispatcher) -> list[Operation]:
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
            handler=approve_action(d),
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
            handler=delete_action(d),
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
            handler=list_actions(d),
        ),
    ]
