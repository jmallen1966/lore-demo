"""Settings: one table, read from the environment, documented from the same table."""
import re

from lore import cli, config

ROOT = config.ROOT


def test_the_readme_settings_tables_are_current():
    text = (ROOT / "README.md").read_text()
    m = re.search(r"<!-- settings:.*?-->\n(.*?)<!-- /settings -->", text, re.S)
    assert m, "README.md has no settings markers"
    assert m.group(1).strip() == cli.settings_markdown().strip(), "run: .venv/bin/lore config --markdown, and paste it into README.md"


def test_env_example_is_current():
    assert (ROOT / ".env.example").read_text() == cli.env_example(), "run: .venv/bin/lore config --env > .env.example"


def test_every_name_read_in_code_is_a_setting():
    """Every LORE_* name in the code (strings, docstrings and comments included) is one the settings table knows,
    so nothing can be configured that the README does not show."""
    known = config.names()
    seen = {}
    for p in (ROOT / "engine" / "lore").rglob("*.py"):
        if p.name == "config.py":
            continue
        for name in set(re.findall(r"\bLORE_[A-Z][A-Z0-9_]*\b", p.read_text())):
            seen.setdefault(name, p.relative_to(ROOT))
    unknown = {n: str(f) for n, f in seen.items() if n not in known}
    assert unknown == {}, unknown


def test_only_config_reads_the_environment():
    for p in (ROOT / "engine" / "lore").rglob("*.py"):
        if p.name != "config.py":
            assert "os.environ" not in p.read_text() and "config.env(" not in p.read_text(), p


def test_a_job_s_settings_come_from_the_table_then_the_environment(monkeypatch):
    for name in ("LORE_LEARN_MODEL", "LORE_LEARN_MAX_TOKENS", "LORE_EFFORT", "LORE_LEARN_EFFORT", "LORE_QUICK_EFFORT"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setitem(config.JOBS, "quick", ("m-q", 10, "low", "a job with its own effort"))
    assert (config.model("learn"), config.max_tokens("learn"), config.effort("learn")) == ("claude-opus-5-5", 48000, "medium")
    assert config.effort("quick") == "low"                           # the job's own
    monkeypatch.setenv("LORE_EFFORT", "high")
    assert config.effort("learn") == "high" and config.effort("quick") == "low"   # a job's own effort stands
    monkeypatch.setenv("LORE_QUICK_EFFORT", "medium")
    monkeypatch.setenv("LORE_LEARN_MODEL", "m-x")
    monkeypatch.setenv("LORE_LEARN_MAX_TOKENS", "12")
    assert (config.model("learn"), config.max_tokens("learn"), config.effort("quick")) == ("m-x", 12, "medium")


def test_the_estate_graph_is_named_by_one_setting(monkeypatch):
    monkeypatch.delenv("LORE_ESTATE_GRAPH_NAME", raising=False)
    assert config.estate_graph_name() == "lore_demo_estate"
    monkeypatch.setenv("LORE_ESTATE_GRAPH_NAME", "e")
    assert config.estate_graph_name() == "e"


def test_secrets_are_never_printed():
    for r in config.describe():
        if any(s in r["name"] for s in config.SECRET):
            assert r["current"] in ("(set)", "(unset)"), r
