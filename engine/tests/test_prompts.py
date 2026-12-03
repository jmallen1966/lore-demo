"""The prompts carry no domain knowledge from the test incidents."""
import re

import pytest

# Words from the test incidents, runbook and catalog. Domain knowledge must come from the incidents' own records,
# never from a prompt.
DEV_WORDS = ["payment", "treasury", "settlement", "failover", "failing over", "standby", "replica", "pool",
             "dba", "reporting-job", "reporting_job", "reporting job", "recon-batch", "fraud", "ledger", "deploy history", "kill queries", "INC-",
             "Priya", "Ravi", "Mei", "Dana", "Arjun", "Jun", "Tom", "Sam"]


def test_the_ingest_prompt_carries_no_words_from_the_test_incidents():
    from lore.collection import ingest
    text = ingest.STATEMENT_PROMPT.read_text()
    hits = [w for w in DEV_WORDS if re.search(rf"\b{re.escape(w)}" + ("" if w.islower() else r"\b"), text, re.I if w.islower() else 0)]
    assert hits == []


def test_the_type_name_prompt_carries_no_words_from_the_test_incidents():
    from lore.engine import incident_types
    text = incident_types.PROMPT.read_text()
    assert [w for w in DEV_WORDS if re.search(rf"\b{re.escape(w)}" + ("" if w.islower() else r"\b"), text, re.I if w.islower() else 0)] == []


@pytest.mark.parametrize("name", ["brief", "merge", "source", "group", "render", "guardrails", "forks"])
def test_the_summarize_prompts_carry_no_words_from_the_test_incidents_or_products(name):
    from lore.engine import summarize
    text = summarize.prompt(name)
    words = DEV_WORDS + ["ServiceNow", "PagerDuty", "Slack", "ITSI", "Splunk"]
    assert [w for w in words if re.search(rf"\b{re.escape(w)}" + ("" if w.islower() else r"\b"), text, re.I if w.islower() else 0)] == []


def test_the_virtual_runbook_prompt_carries_no_words_from_the_test_incidents():
    from lore.engine import audit, procedure
    text = procedure.prompt() + audit.prompt()
    hits = [w for w in DEV_WORDS if re.search(rf"\b{re.escape(w)}" + ("" if w.islower() else r"\b"), text, re.I if w.islower() else 0)]
    assert hits == []


def test_the_interview_prompt_carries_no_words_from_the_test_incidents():
    from lore.engine import interview
    text = interview.prompt()
    hits = [w for w in DEV_WORDS if re.search(rf"\b{re.escape(w)}" + ("" if w.islower() else r"\b"), text, re.I if w.islower() else 0)]
    assert hits == []


def test_the_genericize_prompt_carries_no_words_from_the_test_incidents_or_products():
    from lore.engine import runbook
    text = runbook.GENERIC_PROMPT.read_text()
    words = DEV_WORDS + ["ServiceNow", "PagerDuty", "Slack", "ITSI", "Splunk"]
    assert [w for w in words if re.search(rf"\b{re.escape(w)}" + ("" if w.islower() else r"\b"), text, re.I if w.islower() else 0)] == []


def test_the_graph_and_replay_prompts_carry_no_words_from_the_test_incidents():
    from lore.engine import incident_graph
    text = incident_graph.GRAPH_PROMPT.read_text() + incident_graph.SCHEMA.read_text() + incident_graph.REPLAY_PROMPT.read_text()
    hits = [w for w in DEV_WORDS if re.search(rf"\b{re.escape(w)}" + ("" if w.islower() else r"\b"), text, re.I if w.islower() else 0)]
    assert hits == []


def test_the_merge_prompts_carry_no_words_from_the_test_incidents():
    from lore.engine import runbook_merge
    text = runbook_merge.SUGGEST_PROMPT.read_text() + runbook_merge.MATCH_PROMPT.read_text()
    hits = [w for w in DEV_WORDS if re.search(rf"\b{re.escape(w)}" + ("" if w.islower() else r"\b"), text, re.I if w.islower() else 0)]
    assert hits == []
