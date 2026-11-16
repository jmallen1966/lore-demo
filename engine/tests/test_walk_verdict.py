"""The verdict is decided by code from the facts the step check reports (DESIGN.md, "Second review of the
prompts", batch 2)."""
import pytest

from lore.rules.walk import decide_verdict, owner_from_register


def part(condition="held", checked="no", action="full"):
    return {"part": "", "condition": condition, "checked": checked, "action": action, "evidence": []}


@pytest.mark.parametrize("p, late, gated, expected", [
    # b) did not hold: done anyway first, then checked, then not applicable
    (part("did_not_hold", "yes", "full"), False, False, "done_unneeded"),
    (part("did_not_hold", "yes", "not_done"), False, False, "checked_not_needed"),
    (part("did_not_hold", "no", "not_done"), False, False, "not_applicable"),
    (part("did_not_hold", "yes", "differently"), False, False, "checked_not_needed"),
    # c) unknown
    (part("unknown", "no", "not_done"), False, False, "undetermined"),
    (part("unknown", "no", "full"), False, False, "followed"),
    # d) held, or a step with no condition
    (part("held", "no", "full"), True, True, "followed_late"),
    (part("held", "no", "full"), False, True, "followed_with_condition"),
    (part("none", "no", "full"), False, False, "followed"),
    (part("held", "no", "part"), False, False, "partially_followed"),
    (part("held", "no", "differently"), False, False, "done_differently"),
    (part("held", "no", "not_done"), False, False, "skipped"),
])
def test_one_part(p, late, gated, expected):
    assert decide_verdict([p], late, gated) == expected


def test_several_parts_only_the_parts_that_held_count():
    # an escalation step with two triggers: one held and was followed, the other did not hold
    assert decide_verdict([part("held", "no", "full"), part("did_not_hold", "yes", "not_done")],
                          False, False) == "followed"


def test_several_parts_some_done_some_not_is_partial():
    assert decide_verdict([part("held", "no", "full"), part("held", "no", "not_done")],
                          False, False) == "partially_followed"


def test_several_parts_none_held():
    assert decide_verdict([part("did_not_hold", "no", "not_done"), part("did_not_hold", "yes", "not_done")],
                          False, False) == "checked_not_needed"
    assert decide_verdict([part("did_not_hold", "no", "not_done"), part("unknown", "no", "not_done")],
                          False, False) == "undetermined"


def test_no_parts_is_undetermined():
    assert decide_verdict([], False, False) == "undetermined"


ROWS = [("sre_on_call", "Avery"), ("sre", "Blake"), ("sre", "Casey"), ("approver", "")]


@pytest.mark.parametrize("given, expected", [
    ("Avery", "sre_on_call (Avery)"),
    ("sre_on_call (Avery)", "sre_on_call (Avery)"),
    ("sre_on_call", "sre_on_call (Avery)"),
    ("sre", "sre"),                       # two rows have this role: left as given
    ("approver", "approver"),
    ("network-ops", "network-ops"),       # a team with no row
    ("", "not in the record"),
])
def test_owner_from_register(given, expected):
    assert owner_from_register(given, ROWS) == expected
