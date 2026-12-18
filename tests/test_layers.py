"""The rules of CLAUDE.md that were sentences until 2026-12-15, as tests: the import
direction, flat tool schemas, the list budget, and the writes a model may run with no person in front of them.
Rulings of 2026-12-15: adapters may import app.core.schema; the assistant holds its own model and MCP client adapters;
the assistant reaches the core over MCP, and over the HTTP API for the two panel-exposed replay operations."""
import ast
import json
import re
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parents[1] / "app"

# which app packages each layer may import; anything under app not listed here is a violation
ALLOWED = {
    "core": ("app.core", "app.shared"),
    "adapters": ("app.core.ports", "app.core.schema", "app.shared"),
    "api": ("app.core", "app.shared", "app.wiring"),
    "mcp_server": ("app.core", "app.shared", "app.wiring"),
    "worker": ("app.core", "app.shared", "app.wiring"),
    "assistant": ("app.shared",),
    "channels": ("app.shared",),
    "eval": ("app.core", "app.shared", "app.assistant", "app.adapters.fakes", "app.wiring"),   # a composition root on the fakes
}
# database, object-store and model client libraries: only adapters import them, and the assistant its own two
CLIENTS = {"falkordb", "boto3", "botocore", "sqlite3", "psycopg", "psycopg2", "redis", "anthropic", "mcp", "httpx", "fastembed",
           "httpx2", "jwt", "slack_sdk"}
CLIENTS_ALLOWED = {"assistant": {"anthropic", "mcp", "httpx2", "httpx"},   # its own model and MCP client adapters
                   "mcp_server": {"mcp"},                                  # the server SDK it is generated onto
                   "channels": {"slack_sdk", "httpx", "boto3", "botocore"}}   # the Slack SDK, the conversation service's client, and
# the bucket client of the Slack listener's lake writer (app/channels/slack/lake.py): the core treats the lake's source area as
# read-only, so the pull that fills slack/channels cannot go through it; the writer is a source system's pull, beside the channel (2026-12-18)

# tools whose input is nested on purpose, each with its reason; everything else is flat
NESTED_ALLOWED = {
    "mapping_create_draft": "a mapping is a document with a fixed shape; no unions in it; the mapping job's write, never a model's",
    "mapping_update_draft": "the same document",
    "ingest_run_loads": "the datasets ticked on the inventory listing, each with its pull; the panel's one call, never a model's",
    "incident_update_load_line": "the person's change on a line of a replay's load, its parts as the draft holds them; the panel's, never a model's (2026-12-18)",
}

# every write a model may run at direct tier, with no person deciding it first; adding one is a deliberate act here
DIRECT_WRITES_A_MODEL_MAY_RUN = {
    "review_propose_match",         # a proposal
    "quality_propose_fix",          # a proposal on a finding that is not a pair (2026-12-17)
    "incident_run_replay",          # records who asked; the job runs in the assistant service
    "incident_propose_load_part",   # a proposal on a line of a replay's load; the person decides it (2026-12-18)
    "incident_propose_trigger",    # a kind tool's proposal on a line of a replay's load; the person decides it (2026-12-18)
    "incident_propose_signal",     # a kind tool's proposal on a line of a replay's load; the person decides it (2026-12-18)
    "incident_propose_action",     # a kind tool's proposal on a line of a replay's load; the person decides it (2026-12-18)
    "incident_propose_result",     # a kind tool's proposal on a line of a replay's load; the person decides it (2026-12-18)
    "incident_propose_lesson",     # a kind tool's proposal on a line of a replay's load; the person decides it (2026-12-18)
    "incident_propose_reference",  # a kind tool's proposal on a line of a replay's load; the person decides it (2026-12-18)
}


def _imports(path: Path):
    tree = ast.parse(path.read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                yield node.lineno, a.name
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            yield node.lineno, node.module


def _layer(path: Path) -> str | None:
    rel = path.relative_to(APP).parts
    return rel[0] if len(rel) > 1 else None     # app/wiring.py and app/__init__.py are the composition root


def test_the_import_direction_holds():
    bad = []
    for path in sorted(APP.rglob("*.py")):
        layer = _layer(path)
        if layer is None or layer not in ALLOWED:
            continue
        for line, module in _imports(path):
            top = module.split(".")[0]
            if top == "app":
                if not any(module == a or module.startswith(a + ".") for a in ALLOWED[layer]):
                    bad.append(f"{path.relative_to(APP.parent)}:{line}: import {module}")
            elif top in CLIENTS:
                if layer == "adapters" or top in CLIENTS_ALLOWED.get(layer, ()):
                    continue
                bad.append(f"{path.relative_to(APP.parent)}:{line}: import {module} (a client library outside adapters)")
    assert not bad, "\n".join(bad)


def test_the_composition_root_is_the_only_file_outside_adapters_that_imports_them():
    bad = [f"{p.relative_to(APP.parent)}:{line}" for p in APP.rglob("*.py") if _layer(p) not in (None, "adapters", "eval")
           for line, module in _imports(p) if module.startswith("app.adapters")]
    assert not bad, "\n".join(bad)


@pytest.fixture(scope="module")
def ops():
    from app.wiring import registry
    return registry.all()


def _walk(node, path=""):
    if isinstance(node, dict):
        yield path, node
        for k, v in node.items():
            yield from _walk(v, f"{path}/{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from _walk(v, f"{path}[{i}]")


def test_model_tool_schemas_are_flat(ops):
    unions, nested = [], []
    for op in ops:
        if op.exposure != "model":
            continue
        schema = op.input_schema()
        for path, node in _walk(schema):
            if any(k in node for k in ("anyOf", "oneOf", "allOf")):
                unions.append(f"{op.name}{path}")
            if path and op.name not in NESTED_ALLOWED and ("$ref" in node or (node.get("type") == "object" and "properties" in node)):
                nested.append(f"{op.name}{path}")
    assert not unions, "unions in tool schemas:\n" + "\n".join(unions)
    assert not nested, "nested objects in tool schemas (name the tool and its reason in NESTED_ALLOWED):\n" + "\n".join(nested)


def test_a_list_tool_with_a_limit_reports_its_total(ops):
    """The budget of the tool contract: a paged list says how many there are in all. A get tool's limit bounds a
    picture or a timeline and is not a page."""
    bad = [op.name for op in ops if op.exposure == "model" and op.name.split("_")[1] in ("list", "search", "find")
           and "limit" in op.input_model.model_fields and "total" not in op.output_model.model_fields]
    assert not bad, bad


def test_the_writes_a_model_may_run_without_a_person_are_exactly_the_named_ones(ops):
    found = {op.name for op in ops if op.exposure == "model" and op.kind == "write" and op.risk_tier == "direct"}
    assert found == DIRECT_WRITES_A_MODEL_MAY_RUN, (
        f"new: {sorted(found - DIRECT_WRITES_A_MODEL_MAY_RUN)}; gone: {sorted(DIRECT_WRITES_A_MODEL_MAY_RUN - found)}")


def test_the_schema_the_model_sees_is_valid_json():
    from app.wiring import registry
    for op in registry.all():
        json.dumps(op.input_schema())


def test_a_list_tools_limit_is_capped_by_its_declared_budget(ops):
    """The output budget is the one place a list's cap is declared; the limit field's maximum is that cap."""
    bad = []
    for op in ops:
        fld = op.input_model.model_fields.get("limit")
        if fld is None:
            continue
        cap = next((m.le for m in fld.metadata if hasattr(m, "le")), None)
        if op.output_budget.limit is None or cap != op.output_budget.limit:
            bad.append(f"{op.name}: limit max {cap}, budget {op.output_budget.limit}")
    assert not bad, "\n".join(bad)


def test_the_errors_a_tool_declares_are_the_ones_its_module_raises(ops):
    """Declared errors are what the model is told to expect: each is raised somewhere in the handler's module, and
    every code a service module raises is declared by one of its tools. A service built as a package (onboarding,
    since 2026-12-16) is one unit: its modules share the helpers that raise."""
    import inspect
    raised_in, declared_in = {}, {}
    for op in ops:
        module = Path(inspect.getsourcefile(op.handler))
        if module.parent.name != "services" and (module.parent / "__init__.py").exists():
            module = module.parent                                     # the package is the unit
        text = "\n".join(p.read_text() for p in sorted(module.glob("*.py"))) if module.is_dir() else module.read_text()
        raised_in[module] = set(re.findall(r'OperationError\(\s*"([a-z_]+)"', text))
        prefixes = set(re.findall(r'OperationError\(\s*"([a-z_]+)"\s*\+', text))     # a code built at run time
        declared_in.setdefault(module, set()).update(e.name for e in op.errors)
        unraised = [e.name for e in op.errors if e.name not in raised_in[module]
                    and not any(e.name.startswith(pre) for pre in prefixes)]
        assert not unraised, f"{op.name} declares {unraised}, which {module.name} never raises"
    for module, raised in raised_in.items():
        undeclared = {c for c in raised if not c.endswith("_") and c != "invalid_input"} - declared_in[module]
        assert not undeclared, f"{module.name} raises {sorted(undeclared)}, declared by none of its tools"
