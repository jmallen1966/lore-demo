import pytest
from pydantic import BaseModel

from app.core.registry import Operation, Registry


class In(BaseModel):
    pass


def make(name, group="Explore", kind="read", **more):
    return Operation(name=name, version=1, group=group, description="d", input_model=In, output_model=In,
                     kind=kind, risk_tier="direct", audit_event="e", display_hint="h", handler=lambda c, i: In(),
                     **more)


def test_name_must_carry_the_group_prefix_and_a_verb_from_the_list():
    make("explore_get_entity")
    make("review_approve_proposal", group="Match decisions", kind="write")
    with pytest.raises(ValueError):
        make("get_entity")                                 # no group
    with pytest.raises(ValueError):
        make("explore_fetch_entity")                       # verb not in the list
    with pytest.raises(ValueError):
        make("explore_create_entity", kind="read")         # write verb on a read
    make("review_list_work", group="My work")               # a tool keeps its prefix when its group label changes
    with pytest.raises(ValueError):
        make("nope_get_entity")                            # prefix not in the list
    with pytest.raises(ValueError):
        make("explore_get_entity", group="Browsing")       # unknown group


def test_duplicate_names_are_refused():
    r = Registry()
    r.register(make("explore_get_entity"))
    with pytest.raises(ValueError):
        r.register(make("explore_get_entity"))


def test_allowed_roles_come_from_the_group_minus_exclusions():
    assert make("explore_get_entity").allowed_roles == {"viewer", "editor", "reviewer", "administrator"}
    assert make("review_get_proposal", group="Match").allowed_roles == {"editor", "reviewer", "administrator"}
    assert make("review_get_proposal", group="Match", excluded_roles=frozenset({"editor"})).allowed_roles == {"reviewer", "administrator"}
    assert make("admin_get_workspace", group="Audit").allowed_roles == {"reviewer", "administrator"}
    assert make("admin_delete_graph", group="Reset", kind="write").allowed_roles == {"administrator"}


def test_panel_only_operations_are_left_out_of_a_model_tool_list():
    from app.core.registry import Registry
    r = Registry()
    r.register(make("explore_get_entity"))
    r.register(make("mapping_approve_draft", group="Mapping", kind="write", exposure="panel"))
    assert make("explore_get_entity").exposure == "model" and make("explore_get_entity").loading == "deferred"
    assert [o.name for o in r.for_roles(("administrator",))] == ["explore_get_entity", "mapping_approve_draft"]
    assert [o.name for o in r.for_model(("administrator",))] == ["explore_get_entity"]


def test_a_model_facing_description_names_no_plumbing_canvas_or_panel():
    """Architecture, "What goes where": a description says when to call the tool and what the result holds. Where
    it reads or writes is plumbing; the canvas and the panel are the door's business, said on the result."""
    from app.adapters.fakes.graph import InMemoryGraphStore
    from app.adapters.fakes.objectstore import InMemoryObjectStore
    from app.core.registry import ROLES
    from app.core.schema import load
    from app.wiring import build_registry
    banned = ("workspace/", ".json", "canvas", "panel", "Reads the", "Reads nothing", "Writes ", "Deletes workspace", "Deletes under")
    registry = build_registry(InMemoryObjectStore(read_only=True), InMemoryObjectStore(), InMemoryGraphStore(load()))
    offenders = {op.name: w for op in registry.for_model(tuple(ROLES)) for w in banned if w in op.description}
    assert offenders == {}


def test_an_argument_that_names_a_schema_type_lists_the_names():
    """Found by the first evaluation run: a model guessed line_of_business. The description carries the spelling."""
    from app.adapters.fakes.graph import InMemoryGraphStore
    from app.adapters.fakes.objectstore import InMemoryObjectStore
    from app.core.schema import load
    from app.wiring import build_registry
    schema = load()
    registry = build_registry(InMemoryObjectStore(read_only=True), InMemoryObjectStore(), InMemoryGraphStore(load()))
    seen = 0
    for op in registry.all():
        fld = op.input_model.model_fields.get("type")
        if fld is None:
            continue
        seen += 1
        names = schema.relationship_types if op.name == "maintain_delete_relationship" else schema.entity_types
        assert all(n in (fld.description or "") for n in names), op.name
        assert op.input_schema()["properties"]["type"]["description"].endswith("spelled exactly so.")
    assert seen >= 7


def test_every_model_facing_argument_has_a_description():
    """Found by the prompt review of 2026-12-15: the two mapping-draft tools showed five arguments each with no
    description, on the one write where the model composes a structured payload. The description is the only
    specification the model has for an argument; every top-level argument of a model-facing tool carries one."""
    from app.adapters.fakes.graph import InMemoryGraphStore
    from app.adapters.fakes.objectstore import InMemoryObjectStore
    from app.core.registry import ROLES
    from app.core.schema import load
    from app.wiring import build_registry
    registry = build_registry(InMemoryObjectStore(read_only=True), InMemoryObjectStore(), InMemoryGraphStore(load()))
    blank = {f"{op.name}.{name}" for op in registry.for_model(tuple(ROLES))
             for name, prop in op.input_schema().get("properties", {}).items() if not prop.get("description")}
    assert blank == set()


def test_leads_to_names_other_registered_tools_and_the_built_registry_links_resolve():
    r = Registry()
    r.register(make("explore_get_thing", leads_to=("explore_get_other",)))
    with pytest.raises(ValueError):
        r.check_links()                                   # dangling
    r.register(make("explore_get_other", leads_to=("explore_get_other",)))
    with pytest.raises(ValueError):
        r.check_links()                                   # itself
    r2 = Registry()
    r2.register(make("explore_get_thing", leads_to=("explore_get_other",)))
    r2.register(make("explore_get_other"))
    r2.check_links()
    from app.adapters.fakes.graph import InMemoryGraphStore
    from app.adapters.fakes.objectstore import InMemoryObjectStore
    from app.core.guides import GUIDES
    from app.core.schema import load
    from app.wiring import build_registry
    built = build_registry(InMemoryObjectStore(read_only=True), InMemoryObjectStore(), InMemoryGraphStore(load()))
    built.check_links()
    guide = built.get("explore_get_guide")
    assert not guide.leads_to                          # which tools a guide leads to depends on the process: its result carries them
    from app.shared.context import RequestContext
    ctx = RequestContext(user_id="u", roles=("administrator",), client_id="c", scope="everything", channel="test", calling_agent="t", trace_id="t")
    out = guide.handler(ctx, guide.input_model(process="reset"))
    assert out.leads_to == [s.tool for s in GUIDES["reset"].steps if s.tool] and guide.handler(ctx, guide.input_model()).leads_to == []
    assert built.get("explore_count_entities").leads_to == ("explore_list_inventory",)   # a count of the graph leads to what the lake holds
    linked = [op for op in built.all() if op.leads_to]
    assert len(linked) >= 10 and all(built.get(n).exposure == "model" for op in linked for n in op.leads_to)


def test_a_tool_named_inside_a_description_is_a_registered_tool():
    """A description that sends the model elsewhere ("admin_get_workspace holds that") must name a tool that exists, or
    the routing sentence points at nothing."""
    import re
    from app.adapters.fakes.graph import InMemoryGraphStore
    from app.adapters.fakes.objectstore import InMemoryObjectStore
    from app.core.schema import load
    from app.wiring import build_registry
    built = build_registry(InMemoryObjectStore(read_only=True), InMemoryObjectStore(), InMemoryGraphStore(load()))
    ops = list(built.operations.values()) if hasattr(built, "operations") else list(built.all())
    names = {op.name for op in ops}
    for op in ops:
        codes = {e.name for e in op.errors}          # a declared error named in the text (no_such_run) is not a tool
        for token in re.findall(r"\b[a-z]+_[a-z]+_[a-z_]+\b", op.description):
            assert token in names or token in codes, (op.name, token)


def test_every_description_file_is_a_model_facing_tool_and_is_its_description():
    """A model-facing tool's description is the owner's text in app/core/services/descriptions/<tool>.md, read into
    the operation at import (ruling of 2026-12-16); a panel-only tool carries one line in code and has no file. So a
    file with no tool is an orphan, a file for a panel tool is a prompt nobody reads, and the text read is the file's."""
    from app.adapters.fakes.graph import InMemoryGraphStore
    from app.adapters.fakes.objectstore import InMemoryObjectStore
    from app.core.schema import load
    from app.core.services.descriptions import available, description
    from app.wiring import build_registry
    built = build_registry(InMemoryObjectStore(read_only=True), InMemoryObjectStore(), InMemoryGraphStore(load()))
    assert available(), "no description files"
    for tool in available():
        op = built.get(tool)
        assert op.exposure == "model", tool
        assert op.description == description(tool) and op.description and not op.description.endswith("\n"), tool
