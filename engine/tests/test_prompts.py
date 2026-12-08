"""The prompts carry no domain knowledge from the test incidents."""
import re

import pytest

# Words from the test incidents, runbook and catalog. Domain knowledge must come from the incidents' own records,
# never from a prompt.
DEV_WORDS = ["payment", "treasury", "settlement", "failover", "failing over", "standby", "replica", "pool",
             "dba", "reporting-job", "reporting_job", "reporting job", "recon-batch", "fraud", "ledger", "deploy history", "kill queries", "INC-",
             "Priya", "Ravi", "Mei", "Dana", "Arjun", "Jun", "Tom", "Sam"]
PRODUCTS = ["ServiceNow", "PagerDuty", "Slack", "ITSI", "Splunk"]


def _hits(text: str, words: list[str]) -> list[str]:
    return [w for w in words if re.search(rf"\b{re.escape(w)}" + ("" if w.islower() else r"\b"), text, re.I if w.islower() else 0)]


def test_the_ingest_prompt_carries_no_words_from_the_test_incidents():
    from lore.engine import similarity
    assert _hits(similarity.STATEMENT_PROMPT.read_text(), DEV_WORDS) == []


@pytest.mark.parametrize("name", ["PROMPT", "GROUP_PROMPT", "RENDER_PROMPT", "GUARD_PROMPT", "FORK_PROMPT"])
def test_the_replay_prompts_carry_no_words_from_the_test_incidents_or_products(name):
    from lore.engine import source_extract
    assert _hits(getattr(source_extract, name).read_text(), DEV_WORDS + PRODUCTS) == []


def test_the_replay_writer_prompt_carries_no_words_from_the_test_incidents():
    from lore.engine import incident_graph
    assert _hits(incident_graph.REPLAY_PROMPT.read_text(), DEV_WORDS) == []
