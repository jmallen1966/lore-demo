"""Trust order per entity type: which source wins a field when several give it (architecture.md, section 13).

An administrator sets, per type, the sources in order of trust. The order applies at every load and at every
approved match: a field, the name included, comes from the most trusted source that gave it; a less trusted source
fills gaps and never overwrites. A type with no row keeps the plain rule, the first source to give a field keeps
it. The table fills itself as sources are onboarded: a mapping's approval puts its source into the row of every
type the mapping produced, after the sources that mapped the type before it, so the first source to map a type
heads its row, unless the person approving puts it first for that type: the approval carries that choice, made on
the preview's trust rows in the panel. admin_update_trust reorders a row later. The table is one file,
workspace/trust.json, in the lake, and the schema view shows it.
"""
from __future__ import annotations

import json
from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict, Field

from ...shared.context import RequestContext
from ...shared.errors import OperationError
from ..ports.objectstore import ObjectStore
from ..registry import PROPOSAL, NamedError, Operation
from ..schema import Schema
from .typed import naming_types

KEY = "trust.json"
HUMAN = "human"                 # the source a person's correction is recorded under; it heads every type's order


def order(table: dict[str, list[str]], type: str) -> list[str]:
    """The trust order applied at a load or an approved match: a person's correction first, then the type's row."""
    return [HUMAN] + [s for s in table.get(type, []) if s != HUMAN]


class TrustIn(BaseModel):
    model_config = ConfigDict(extra="forbid")


class UpdateTrustIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: str = Field(description="An entity type of the schema, Service or Contact for example.")
    sources: list[str] = Field(description="The sources in order of trust, most trusted first, by their source "
                                           "names (servicenow, itsi). Empty removes the type's row.")


class TrustRow(BaseModel):
    type: str
    sources: list[str]              # most trusted first; empty when no order is set and the first giver wins


class TrustOut(BaseModel):
    rows: list[TrustRow]            # one per entity type of the schema, in the schema's order


class WouldTrust(BaseModel):
    """What admin_update_trust would do: the type's order now and after."""
    title: str
    type: str
    before: list[str]
    after: list[str]


def trust_table(workspace: ObjectStore) -> dict[str, list[str]]:
    """The table as {type: [source, ...]}; a type without a row is absent."""
    raw = workspace.get(KEY)
    if not raw:
        return {}
    table = json.loads(raw)
    return {t: [str(s) for s in order] for t, order in table.items() if order}


def placement(table: dict[str, list[str]], types: list[str], source: str,
              first_for: Sequence[str] = ()) -> list[TrustRow]:
    """The rows of the given types as they stand once the source has joined them: a source already in a row keeps
    its place, a new one joins at the end, after every source that mapped the type before it; for the types in
    first_for the source heads the row instead, wherever it stood."""
    rows = []
    for t in types:
        row = table.get(t, [])
        if t in first_for:
            row = [source] + [s for s in row if s != source]
        elif source not in row:
            row = row + [source]
        rows.append(TrustRow(type=t, sources=row))
    return rows


def join_trust(workspace: ObjectStore, types: list[str], source: str, first_for: Sequence[str] = ()) -> list[TrustRow]:
    """Records the placement: how a mapping's approval fills the table as sources are onboarded."""
    table = trust_table(workspace)
    rows = placement(table, types, source, first_for)
    table.update({r.type: r.sources for r in rows})
    workspace.put(KEY, json.dumps(table, indent=1).encode())
    return rows


def _out(schema: Schema, table: dict[str, list[str]]) -> TrustOut:
    return TrustOut(rows=[TrustRow(type=t, sources=table.get(t, [])) for t in schema.entity_types])


def get_trust(workspace: ObjectStore, schema: Schema):
    def run(ctx: RequestContext, inp: TrustIn) -> TrustOut:
        return _out(schema, trust_table(workspace))
    return run


def _checked(schema: Schema, inp: UpdateTrustIn) -> list[str]:
    """The sources as they would be stored, or the named error."""
    if inp.type not in schema.entity_types:
        raise OperationError("no_such_type", f"{inp.type} is not an entity type; the types are "
                                             f"{', '.join(schema.entity_types)}.")
    sources = [s.strip().lower() for s in inp.sources]
    if any(not s for s in sources) or len(set(sources)) != len(sources):
        raise OperationError("bad_sources", "Name each source once, most trusted first.")
    return sources


def preview_trust(workspace: ObjectStore, schema: Schema):
    def run(ctx: RequestContext, inp: UpdateTrustIn) -> WouldTrust:
        sources = _checked(schema, inp)
        title = f"Trust {', '.join(sources)} for {inp.type}" if sources else f"Remove the trust order of {inp.type}"
        return WouldTrust(title=title, type=inp.type, before=trust_table(workspace).get(inp.type, []), after=sources)
    return run


def update_trust(workspace: ObjectStore, schema: Schema):
    def run(ctx: RequestContext, inp: UpdateTrustIn) -> TrustOut:
        sources = _checked(schema, inp)
        table = trust_table(workspace)
        if sources:
            table[inp.type] = sources
        else:
            table.pop(inp.type, None)
        workspace.put(KEY, json.dumps(table, indent=1).encode())
        return _out(schema, table)
    return run


def operations(workspace: ObjectStore, schema: Schema) -> list[Operation]:
    return [
        Operation(
            name="admin_get_trust",
            version=1,
            group="Settings",
            loading="deferred",
            description=("Returns, per entity type, the sources in order of trust: the one whose value stands for a "
                         "field when several sources give it, at every load and every approved match. A type with no "
                         "order keeps the first source to give a field. Read it when the user asks which source wins "
                         "or why a merged entity shows one source's name."),
            input_model=TrustIn,
            output_model=TrustOut,
            kind="read",
            risk_tier="direct",
            audit_event="trust_read",
            display_hint="trust",
            handler=get_trust(workspace, schema),
        ),
        Operation(
            name="admin_update_trust",
            version=1,
            group="Settings",
            loading="deferred",
            description=("Sets, for one entity type, the sources in order of trust, most trusted first. From then on a"
                         " field of that type, its name included, comes from the most trusted source that gave it: a "
                         "more trusted source overwrites at its next load, a less trusted one only fills gaps, and an "
                         "approved match keeps the trusted source's name. Entities already loaded change at their next"
                         " load or match, so say so. Only when the user says which source to trust for a type; an "
                         "empty list removes the order. " + PROPOSAL),
            input_model=naming_types(UpdateTrustIn, schema),
            output_model=TrustOut,
            kind="write",
            risk_tier="confirm",
            preview=preview_trust(workspace, schema),
            audit_event="trust_updated",
            display_hint="trust",
            errors=(NamedError("no_such_type", "The type is not in the schema."),
                    NamedError("bad_sources", "A source is blank or named twice.")),
            handler=update_trust(workspace, schema),
        ),
    ]
