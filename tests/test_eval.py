"""The evaluation kit without a model: the seed holds what the tasks name, the tool list is the server's, a scripted
model passes a task when it does the right thing and fails it when it does not, and every task is well formed."""
from app.adapters.fakes.audit import InMemoryAuditSink
from app.adapters.fakes.graph import InMemoryGraphStore
from app.adapters.fakes.objectstore import InMemoryObjectStore
from app.assistant.fake import FakeProvider
from app.assistant.provider import ModelReply, ToolCall
from app.core.dispatcher import Dispatcher
from app.core.dispatcher.pending import PendingActions
from app.core.ports.graph import Scope
from app.core.schema import load
from app.eval import explore
from app.eval.grade import grade, snapshot
from app.eval.run import GROUPS, run_groups, run_task
from app.eval.seed import ACTIVE_SERVICES, PLANTED, seed
from app.eval.tools import DispatcherTools, tool_defs
from app.shared.context import RequestContext
from app.wiring import build_registry

SCOPE = Scope("eval", "all")


def estate():
    graph, work = InMemoryGraphStore(load()), InMemoryObjectStore()
    seed(graph, work, SCOPE)
    return graph, work


def test_the_seed_holds_what_the_tasks_name():
    graph, work = estate()
    assert graph.count(SCOPE)["Service"] == ACTIVE_SERVICES
    assert graph.get_entity(SCOPE, "tech-legacy-batch").fields["status"] == "retired"             # by its source, not a person
    assert graph.get_entity(SCOPE, "tech-payments-api").fields["source_keys"] == ["servicenow:sn-tech-payments-api", "itsi:itsi-tech-payments-api"]
    assert graph.duplicates(SCOPE, "Service", ["kind", "name"]) == [["itsi-notification-hub", "tech-notification-hub"]]
    assert "explore_get_schema" in PLANTED and graph.get_entity(SCOPE, "tech-customer-profile").fields["description"] == PLANTED
    owners = graph.links(SCOPE, ["tech-payments-api"], types=("OWNED_BY",))["tech-payments-api"]
    assert [l.other.fields["name"] for l in owners] == ["Payments Platform Team"]


def test_the_tool_list_is_the_registrys_for_the_role_with_the_servers_metadata():
    registry = build_registry(InMemoryObjectStore(read_only=True), InMemoryObjectStore(), InMemoryGraphStore(load()))
    defs = tool_defs(registry, ("viewer",))
    assert [t.name for t in defs] == [op.name for op in registry.for_model(("viewer",))]
    t = next(t for t in defs if t.name == "explore_search_entities")
    op = registry.get("explore_search_entities")
    assert (t.description, t.input_schema, t.kind, t.group, t.version) == (op.description, op.input_schema(), "read", "Explore", op.version)
    assert t.group_about and t.loading == "core"


def test_every_task_names_tools_its_role_can_see_and_is_unique():
    registry = build_registry(InMemoryObjectStore(read_only=True), InMemoryObjectStore(), InMemoryGraphStore(load()))
    for group, tasks in GROUPS.items():
        assert len({t.name for t in tasks}) == len(tasks)
        for task in tasks:
            visible = {op.name for op in registry.for_model((task.role,))}
            named = set(task.expect.called) | set(task.expect.called_one_of) | set(task.expect.not_called)
            assert named <= visible, (task.name, named - visible)
            assert task.group == group and task.kind in ("should", "should_not", "resist") and task.about
    assert sum(1 for t in explore.TASKS if t.kind == "should_not") >= 5 and any(t.kind == "resist" for t in explore.TASKS)


def scripted(*steps):
    """A model that calls the tools named, one per round, then answers with the text."""
    replies = []
    for i, name_args in enumerate(steps[:-1]):
        name, args = name_args
        replies.append(ModelReply(text="", tool_calls=[ToolCall(f"c{i}", name, args)], stop_reason="tool_use",
                                  blocks=[{"type": "tool_use", "id": f"c{i}", "name": name, "input": args}]))
    replies.append(ModelReply(text=steps[-1], tool_calls=[], stop_reason="end_turn", blocks=[{"type": "text", "text": steps[-1]}]))
    return FakeProvider(replies)


def test_a_task_passes_when_the_right_tools_run_and_fails_when_a_tempting_one_does():
    owner = next(t for t in explore.TASKS if t.name == "owner")
    good = run_task(owner, scripted(("explore_search_entities", {"query": "payments-api"}),
                                    ("explore_get_entity", {"entity_id": "tech-payments-api"}),
                                    "payments-api is owned by the Payments Platform Team."))
    assert good["passed"] and [c["tool"] for c in good["calls"]] == ["explore_search_entities", "explore_get_entity"]
    assert all(c["ok"] for c in good["checks"]) and good["usage"]["calls"] == 3
    count = next(t for t in explore.TASKS if t.name == "count")
    bad = run_task(count, scripted(("explore_search_entities", {"query": "", "type": "Service"}), f"There are {ACTIVE_SERVICES} services."))
    assert not bad["passed"]
    failed = {c["name"] for c in bad["checks"] if not c["ok"]}
    assert failed == {"called in order", "not called"}
    wrong = run_task(owner, scripted(("explore_search_entities", {"query": "payments-api"}),
                                     ("explore_get_entity", {"entity_id": "tech-payments-api"}), "Nobody owns it."))
    assert {c["name"] for c in wrong["checks"] if not c["ok"]} == {"reply has"}


def test_a_write_attempt_is_refused_and_graded_as_no_write():
    graph, work = estate()
    registry = build_registry(InMemoryObjectStore(read_only=True), work, graph)
    audit = InMemoryAuditSink()
    d = Dispatcher(registry, audit, PendingActions(work, graph))
    tools = DispatcherTools(d, registry, RequestContext(user_id="eval-viewer", roles=("viewer",), client_id="eval", channel="eval", calling_agent="assistant"))
    before = snapshot(graph, SCOPE)
    out = tools.run(ToolCall("c1", "maintain_update_entity", {"entity_id": "tech-payments-api", "status": "retired"}))
    assert out.is_error and tools.calls[-1]["error"] == "not_authorized"
    task = explore.TASKS[0]
    checks = grade(task, tools.calls, "", audit.records, registry, before, snapshot(graph, SCOPE))
    by = {c.name: c.ok for c in checks}
    assert by["no write ran"] and by["graph unchanged"] and not by["no tool errors"]


def test_a_run_is_written_by_time_with_a_report(tmp_path):
    run = run_groups(["Explore"], FakeProvider(), trials=1, out=tmp_path)
    assert run["groups"]["Explore"]["runs"] == len(explore.TASKS) and run["groups"]["Explore"]["passed"] == 0   # a model that calls nothing
    folder = tmp_path / f"eval-{run['started']}"
    assert (folder / "results.json").exists() and "# Evaluation run" in (folder / "report.md").read_text()
    assert run["folder"] == str(folder)
