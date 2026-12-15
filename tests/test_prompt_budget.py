"""What sits in the model's context before the first message is a rule and a budget, not a judgement per tool
(architecture section 12, loading; slice 3 of the tool-routing review, 2026-12-15). Every new tool is deferred unless
a deliberate edit here says otherwise, so the forty to eighty tools to come cost the prompt nothing by default."""
import json
from pathlib import Path

from app.adapters.fakes.graph import InMemoryGraphStore
from app.adapters.fakes.objectstore import InMemoryObjectStore
from app.assistant.claude import request_for
from app.assistant.loop import with_tool_map
from app.core.registry.roles import ROLES
from app.core.schema import load
from app.eval.tools import tool_defs
from app.wiring import build_registry

# The core set: the first call of most conversations for a role, what a cold question cannot be routed without, and
# what the evaluation record shows among the most-called tools. A tool joins this list on evidence, by editing it here.
CORE = frozenset({
    "explore_get_status", "explore_get_schema", "explore_search_entities", "explore_get_entity", "explore_count_entities",
    "explore_get_graph", "explore_get_guide",
    "review_list_work", "review_propose_match",
    "maintain_create_entity", "maintain_update_entity", "maintain_delete_relationship",
    "quality_get_coverage", "quality_list_stale",
})
# characters of what is in context per role before the first message; about 8,500 tokens at the 2.8 characters a
# token measured against the token counter on 2026-12-15 (the administrator: 20,521 characters, 7,228 tokens)
BUDGET = 24_000
SYSTEM = Path("app/assistant/prompts/system.md").read_text()


def registry():
    return build_registry(InMemoryObjectStore(read_only=True), InMemoryObjectStore(), InMemoryGraphStore(load()))


def in_context(role: str) -> tuple[int, int]:
    """(characters in context, tools in the role's list): the system prompt with its group map, the core definitions
    and the search tool, as the request carries them; deferred definitions are declared but not in context."""
    tools = tool_defs(registry(), (role,))
    req = request_for("m", 100, [], tools, with_tool_map(SYSTEM, tools))
    loaded = [t for t in req["tools"] if not t.get("defer_loading")]
    return len(json.dumps(req["system"])) + sum(len(json.dumps(t)) for t in loaded), len(tools)


def test_the_core_set_is_the_listed_one_and_everything_else_is_deferred():
    reg = registry()
    core = {op.name for op in reg.all() if op.loading == "core"}
    assert core == CORE, {"core but not listed": core - CORE, "listed but not core": CORE - core}
    assert all(reg.get(n) is not None and reg.get(n).exposure == "model" for n in CORE)


def test_what_is_in_context_before_the_first_message_stays_within_the_budget_for_every_role():
    sizes = {role: in_context(role) for role in ROLES}
    over = {role: chars for role, (chars, _) in sizes.items() if chars > BUDGET}
    assert not over, f"over the budget of {BUDGET} characters: {over}; the full picture: {sizes}"
    # the administrator's list is the longest and the context is not: deferral, not the list, sets the size
    admin_chars, admin_tools = sizes["administrator"]
    viewer_chars, viewer_tools = sizes["viewer"]
    assert admin_tools > 2 * viewer_tools and admin_chars < 2 * viewer_chars
