"""The walk's prompts (DESIGN.md, "Where the prompts and the team's lists live")."""
import re

import pytest

from lore.rules import virtual, walk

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
    for mod, name in [(walk, n) for n in walk.PROMPT_NAMES] + [(virtual, n) for n in virtual.PROMPT_NAMES]:
        text = mod.prompt_text(name)
        name = f"{mod.__name__.rsplit('.', 1)[-1]}/{name}"
        hits = [w for w in DEV_WORDS if re.search(rf"\b{re.escape(w)}", text, re.I if w.islower() else 0)]
        if hits:
            found[name] = hits
    return found


def test_prompts_carry_no_words_from_the_test_incidents():
    assert _leaks() == {}


def test_the_ingest_prompt_carries_no_words_from_the_test_incidents():
    from lore import ingest
    text = ingest.prompt()
    hits = [w for w in DEV_WORDS if re.search(rf"\b{re.escape(w)}", text, re.I if w.islower() else 0)]
    assert hits == []


def test_the_type_name_prompt_carries_no_words_from_the_test_incidents():
    from lore import incident_types
    text = incident_types.PROMPT.read_text()
    assert [w for w in DEV_WORDS if re.search(rf"\b{re.escape(w)}", text, re.I if w.islower() else 0)] == []


@pytest.mark.parametrize("name", ["incident", "brief", "merge"])
def test_the_summarize_prompts_carry_no_words_from_the_test_incidents_or_products(name):
    from lore import summarize
    text = summarize.prompt(name)
    words = DEV_WORDS + ["ServiceNow", "PagerDuty", "Slack", "ITSI", "Splunk"]
    assert [w for w in words if re.search(rf"\b{re.escape(w)}", text, re.I if w.islower() else 0)] == []


def test_the_virtual_runbook_prompt_carries_no_words_from_the_test_incidents():
    from lore import runbook
    text = runbook.prompt("write") + runbook.prompt("audit")
    hits = [w for w in DEV_WORDS if re.search(rf"\b{re.escape(w)}", text, re.I if w.islower() else 0)]
    assert hits == []
