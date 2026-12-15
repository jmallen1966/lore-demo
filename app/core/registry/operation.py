"""One operation definition (architecture.md, section 5.1). Defined once; the API, the MCP server and the
assistant's tool list are all generated from it."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Literal

from pydantic import BaseModel

from ...shared.context import RequestContext
from .roles import GROUPS, PREFIXES, READ_VERBS, WRITE_VERBS, roles_for

Handler = Callable[[RequestContext, Any], BaseModel]

# the one sentence every proposal tool's description carries: what the model gets back and whose the decision is
PROPOSAL = ("The tool answers with what the change would do, not with the change: it is a proposal, and a person "
            "decides it.")


@dataclass(frozen=True)
class NamedError:
    name: str
    message: str      # written so the model can act on it


@dataclass(frozen=True)
class OutputBudget:
    limit: int | None = None   # None: a single result, no paging


@dataclass(frozen=True)
class Operation:
    name: str
    version: int
    group: str
    description: str
    input_model: type[BaseModel]
    output_model: type[BaseModel]
    kind: Literal["read", "write"]
    risk_tier: Literal["direct", "confirm", "review"]
    audit_event: str
    display_hint: str
    handler: Handler
    output_budget: OutputBudget = OutputBudget()
    errors: tuple[NamedError, ...] = ()
    excluded_roles: frozenset[str] = field(default_factory=frozenset)
    exposure: Literal["model", "panel"] = "model"   # panel: never listed to or callable by a model (architecture 5.1)
    preview: Handler | None = None                  # confirm tier: what the operation would do, without doing it
    loading: Literal["core", "deferred"] = "deferred"   # core: always in the model's list; deferred: found by search
    leads_to: tuple[str, ...] = ()                  # the tools a result of this one leads to next: once the result is in
                                                    # front of the model, their definitions are put in its hands by
                                                    # reference, so the next call needs no search (section 16)

    def __post_init__(self) -> None:
        if self.group not in GROUPS:
            raise ValueError(f"{self.name}: unknown group {self.group!r}")
        parts = self.name.split("_")
        if len(parts) < 3 or parts[0] not in PREFIXES:
            raise ValueError(f"{self.name}: tool names are <prefix>_<verb>_<thing>; the prefix is one of {', '.join(PREFIXES)}")
        verbs = READ_VERBS if self.kind == "read" else WRITE_VERBS
        if parts[1] not in verbs:
            raise ValueError(f"{self.name}: a {self.kind} verb must be one of {', '.join(verbs)}")

    @property
    def allowed_roles(self) -> frozenset[str]:
        return roles_for(self.group) - self.excluded_roles

    def input_schema(self) -> dict[str, Any]:
        """The input model's JSON schema with the null branch an optional field produces folded away, so the model
        sees one type per field and no unions (tool contract, section 11)."""
        return _without_null_branches(self.input_model.model_json_schema())


def _without_null_branches(node: Any) -> Any:
    if isinstance(node, list):
        return [_without_null_branches(n) for n in node]
    if not isinstance(node, dict):
        return node
    out = {k: _without_null_branches(v) for k, v in node.items()}
    options = out.get("anyOf")
    if isinstance(options, list):
        kept = [o for o in options if o != {"type": "null"}]
        if len(kept) == 1 and len(options) == 2:
            only = kept[0]
            out = {**only, **{k: v for k, v in out.items() if k != "anyOf"}}
    return out
