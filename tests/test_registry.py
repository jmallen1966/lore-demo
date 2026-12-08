import pytest
from pydantic import BaseModel

from app.core.registry import Operation, Registry


class In(BaseModel):
    pass


def make(name, group="Explore", kind="read"):
    return Operation(name=name, version=1, group=group, description="d", input_model=In, output_model=In,
                     kind=kind, risk_tier="direct", audit_event="e", display_hint="h", handler=lambda c, i: In())


def test_name_must_carry_the_group_prefix_and_a_verb_from_the_list():
    make("explore_get_entity")
    make("review_approve_proposal", group="Review", kind="write")
    with pytest.raises(ValueError):
        make("get_entity")                                 # no group
    with pytest.raises(ValueError):
        make("explore_fetch_entity")                       # verb not in the list
    with pytest.raises(ValueError):
        make("explore_create_entity", kind="read")         # write verb on a read
    with pytest.raises(ValueError):
        make("maintain_get_entity", group="Explore")       # prefix does not match the group


def test_duplicate_names_are_refused():
    r = Registry()
    r.register(make("explore_get_entity"))
    with pytest.raises(ValueError):
        r.register(make("explore_get_entity"))


def test_allowed_roles_come_from_the_group_minus_exclusions():
    assert make("explore_get_entity").allowed_roles == {"viewer", "editor", "reviewer", "administrator"}
    assert make("review_get_proposal", group="Review").allowed_roles == {"reviewer"}
