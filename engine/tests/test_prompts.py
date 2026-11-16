"""The walk's prompts (DESIGN.md, "Where the prompts and the team's lists live")."""
import re

import pytest

from lore.rules import walk

# Words from the test incidents, runbook and catalog. Domain knowledge must come from the runbook, the catalog
# and the team file, never from a prompt.
DEV_WORDS = ["payment", "treasury", "settlement", "failover", "failing over", "standby", "replica", "pool",
             "dba", "reporting", "recon-batch", "fraud", "ledger", "deploy history", "kill queries", "INC-",
             "Priya", "Ravi", "Mei", "Dana", "Arjun", "Jun", "Tom", "Sam"]


@pytest.mark.parametrize("name", walk.PROMPT_NAMES)
def test_every_placeholder_is_filled(name):
    text = walk.prompt(name)
    assert text.strip()
    assert not re.search(r"\{\w+\}", text), f"{name}.md has a placeholder the team file does not fill"


def test_prompt_hashes_cover_every_prompt():
    hashes = walk.prompt_hashes()
    assert set(hashes) == set(walk.PROMPT_NAMES) and all(len(h) == 8 for h in hashes.values())


def _leaks() -> dict[str, list[str]]:
    found = {}
    for name in walk.PROMPT_NAMES:
        text = walk.prompt_text(name)
        hits = [w for w in DEV_WORDS if re.search(rf"\b{re.escape(w)}", text, re.I if w.islower() else 0)]
        if hits:
            found[name] = hits
    return found


@pytest.mark.xfail(strict=True, reason="prompts not yet tuned; remove this mark once the lint passes")
def test_prompts_carry_no_words_from_the_test_incidents():
    assert _leaks() == {}
