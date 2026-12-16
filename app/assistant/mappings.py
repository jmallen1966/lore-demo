"""The mapping job (architecture, section 13): one dataset's mapping, written as far as code can take it and by the
model only where a judgement is needed. Code copies the shipped template, runs the checker, merges what the model
adds, saves each version and previews the result; the model is called for the gaps the checker found between the
template and this instance's pull, for the whole mapping when no template ships, for a fix when the checker still
reports problems, and for a change a person asked for. The job runs in the assistant service because the model
provider lives here; it reaches the core as the person who asked, through the API with their token, since every
operation it uses is panel-exposed and never a model's. Nothing here reads the lake or the workspace directly.

The task is the input blocks first (the dataset, the profile, the schema, the mode and what the mode brings), then
the owner's prompt (prompts/mapping.md, word for word), then one line asking for the mode's output: the long input
first and the instruction last, the source's text marked off from the words because it is untrusted. The reply's
<mapping> block is YAML the core checks like any mapping; its <open_questions> lines are stored with the draft for a
person. A reply cut off at max_tokens is a failure, not a mapping. A job's progress is a stage name and counts."""
from __future__ import annotations

import json
import logging
import re
import threading
import uuid
from pathlib import Path
from typing import Any, Callable

import yaml

from .provider import Message, ModelProvider
from .replays import Busy, Core

log = logging.getLogger("lore.assistant.mappings")

PROMPT = Path(__file__).with_name("prompts") / "mapping.md"
CLOSING = {
    "gaps": "Write the additions for these gaps now, in the two blocks described above.",
    "whole": "Write the whole mapping now, in the two blocks described above.",
    "fix": "Write the mapping with the problems fixed now, in the two blocks described above.",
    "change": "Write the mapping with the change made now, in the two blocks described above.",
}
FIX_ROUNDS = 2          # the checker's problems go back to the model at most this many times
NONE = "no open questions"


def prompt_text() -> str:
    return PROMPT.read_text()


def _block(tag: str, body: str) -> str:
    return f"<{tag}>\n{body.strip()}\n</{tag}>"


def _field(name: str, f: dict[str, Any]) -> str:
    s = name
    if f.get("required"):
        s += " (required)"
    if f.get("values"):
        s += " one of " + "/".join(f["values"])
    return s


def schema_text(schema: dict[str, Any]) -> str:
    """The schema as lines: each entity type with its kinds and fields, each relationship type with the pairs it
    connects. The kind field is left out: the route or target sets it."""
    lines = [f"schema version {schema['version']}"]
    for name, t in schema["entity_types"].items():
        kinds = t.get("kinds") or {}
        lines.append(f"entity type {name}: {t['description']}")
        if kinds:
            lines.append("  kinds: " + ", ".join(kinds))
        lines.append("  fields: " + ", ".join(_field(n, f) for n, f in t["fields"].items() if n != "kind"))
        for k, kd in kinds.items():
            if kd.get("fields"):
                lines.append(f"  fields of {name}/{k} only: " + ", ".join(_field(n, f) for n, f in kd["fields"].items()))
    for name, r in schema["relationship_types"].items():
        ends = "; ".join(f"{c.get('from', c.get('from_type'))} -> {c['to']}" for c in r["connects"])
        lines.append(f"relationship type {name}: {r['description']} Connects {ends}.")
        if r.get("properties"):
            lines.append("  properties: " + ", ".join(_field(n, f) for n, f in r["properties"].items()))
    lines.append("system fields, set by Lore and never a target: " + ", ".join(schema["system_fields"]))
    return "\n".join(lines)


def profile_text(profile: dict[str, Any]) -> str:
    """The pull as lines: each table with its rows, each column with its kind, fill and distinct count, and for codes
    and categories every value with its count."""
    lines = []
    for t in profile["tables"]:
        where = f"nested in {t['parent']}" if t.get("parent") else f"file {t['file']}"
        lines.append(f"table {t['name']}: {t['rows']} rows, {where}")
        for c in t["columns"]:
            line = f"  {c['name']}: {c['kind']}, {c['filled']} filled, {c['distinct']} distinct"
            if c.get("values"):
                line += "; values: " + ", ".join(f"{v} ({n} rows)" for v, n in c["values"].items())
            elif c.get("keys"):
                line += "; keys: " + ", ".join(c["keys"])
            lines.append(line)
        if t.get("empty_columns"):
            lines.append("  empty in every row: " + ", ".join(t["empty_columns"]))
    for s in profile.get("skipped") or []:
        lines.append(f"file {s['file']} not read: {s['reason']}")
    return "\n".join(lines)


def _clean(node: Any) -> Any:
    """The mapping as the core serialises it, without the nulls and empties of optional fields, so the YAML the
    model reads is the shape the prompt describes."""
    if isinstance(node, dict):
        return {k: _clean(v) for k, v in node.items() if v is not None and v != {} and v != []}
    if isinstance(node, list):
        return [_clean(v) for v in node]
    return node


def mapping_text(mapping: dict[str, Any]) -> str:
    doc = _clean(mapping)
    for k in ("entities", "relationships"):
        doc.setdefault(k, [])
    return yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=120)


def gaps_text(gaps: list[dict[str, Any]]) -> str:
    lines = []
    for g in gaps:
        if g["gap"] == "route_value":
            lines.append(f"- route_value: table {g['table']}, column {g['column']}, value {g['value']} ({g['rows']} rows) has no target")
        elif g["gap"] == "lookup_value":
            lines.append(f"- lookup_value: table {g['table']}, field {g['field']} from column {g['column']}, value {g['value']} "
                         f"({g['rows']} rows) is not in the lookup")
        else:
            lines.append(f"- missing_column: table {g['table']}, field {g['field']} reads column {g['column']}, which this pull lacks")
    return "\n".join(lines)


def rules_for(mapping: dict[str, Any], tables: set[str]) -> dict[str, Any]:
    """The mapping's entries on the given tables: what the model's additions must fit."""
    return {"entities": [e for e in mapping.get("entities") or [] if e.get("table") in tables],
            "relationships": [r for r in mapping.get("relationships") or [] if r.get("table") in tables]}


def task_for(prompt: str, source: str, dataset: str, profile: dict[str, Any], schema: dict[str, Any], mode: str,
             blocks: dict[str, str]) -> str:
    parts = [_block("dataset", f"source: {source}\ndataset: {dataset}\nschema_version: {schema['version']}"),
             _block("profile", profile_text(profile)), _block("schema", schema_text(schema)), _block("mode", mode)]
    parts += [_block(k, v) for k, v in blocks.items()]
    return "\n\n".join(parts) + "\n\n" + prompt.strip() + "\n\n" + CLOSING[mode]


def parse_reply(text: str) -> tuple[dict[str, Any], list[str]]:
    """The <mapping> block as a document and the <open_questions> lines. The document's content is checked by the
    core, not here."""
    m = re.search(r"<mapping>\s*(.*?)\s*</mapping>", text, re.S)
    if not m:
        raise RuntimeError("the reply has no <mapping> block")
    try:
        doc = yaml.safe_load(m.group(1))
    except yaml.YAMLError as e:
        raise RuntimeError(f"the mapping block is not YAML: {type(e).__name__}") from None
    if not isinstance(doc, dict):
        raise RuntimeError("the mapping block is not a document")
    q = re.search(r"<open_questions>\s*(.*?)\s*</open_questions>", text, re.S)
    lines = [ln.strip().lstrip("-*• ").strip() for ln in (q.group(1) if q else "").splitlines()]
    return doc, [ln for ln in lines if ln and ln.lower().rstrip(".") != NONE]


def merge_additions(mapping: dict[str, Any], additions: list[Any]) -> tuple[dict[str, Any], list[Any]]:
    """Each addition goes into the rule it names: a route value into the route on its table and column, a lookup
    value into the lookup of the field named, a replacement column (or skip) as the field's source. An addition that
    names no rule the mapping has is returned, not applied."""
    unapplied: list[Any] = []
    for a in additions:
        if not isinstance(a, dict):
            unapplied.append(a)
            continue
        entries = [e for e in mapping.get("entities") or [] if e.get("table") == a.get("table")]
        done = False
        if a.get("gap") == "route_value" and a.get("value") is not None and a.get("target"):
            for e in entries:
                route = e.get("route")
                if route and route.get("column") == a.get("column"):
                    route.setdefault("values", {})[str(a["value"])] = str(a["target"])
                    done = True
        elif a.get("gap") == "lookup_value" and a.get("value") is not None and a.get("stored") is not None:
            for e in entries:
                for f in e.get("fields") or []:
                    if f.get("target") == a.get("field") and isinstance(f.get("lookup"), dict):
                        f["lookup"][str(a["value"])] = str(a["stored"])
                        done = True
        elif a.get("gap") == "missing_column" and a.get("source"):
            for e in entries:
                for f in e.get("fields") or []:
                    if f.get("target") == a.get("field") and f.get("source") is not None:
                        f["source"] = str(a["source"])
                        done = True
        if not done:
            unapplied.append(a)
    return mapping, unapplied


def _whole(doc: dict[str, Any], source: str, dataset: str, schema: dict[str, Any]) -> dict[str, Any]:
    """The model's document with the dataset and schema version pinned by code, whatever it wrote there."""
    return {"source": source, "dataset": dataset, "schema_version": schema["version"],
            "entities": doc.get("entities") or [], "relationships": doc.get("relationships") or []}


Progress = Callable[[str], None]


def write_mapping(core: Core, provider: ModelProvider, source: str, dataset: str, *, snapshot: str = "",
                  change: str = "", progress: Progress | None = None) -> dict[str, Any]:
    """One dataset's mapping, to its preview when the checker is satisfied. Returns counts and the version."""
    stage = progress or (lambda s: None)
    stage("profiling")
    profile = core.run("mapping_get_source_profile", {"source": source, "dataset": dataset, "snapshot": snapshot})
    schema = core.run("explore_get_schema", {})
    prompt = prompt_text()
    questions: list[str] = []
    calls = 0

    def ask(mode: str, blocks: dict[str, str]) -> dict[str, Any]:
        nonlocal calls
        task = task_for(prompt, source, dataset, profile, schema, mode, blocks)
        log.info("mapping %s/%s: %s, %d chars", source, dataset, mode, len(task))
        reply = provider.complete([Message(role="user", text=task)], [], system=None)
        calls += 1
        log.info("mapping %s/%s: tokens in %s, out %s", source, dataset,
                 (reply.usage.get("input") or 0) + (reply.usage.get("cache_written") or 0) + (reply.usage.get("cache_read") or 0),
                 reply.usage.get("output"))
        if reply.stop_reason == "max_tokens":
            raise RuntimeError("the reply was cut off; raise LORE_MAPPING_MAX_TOKENS")
        doc, asked = parse_reply(reply.text)
        questions.extend(q for q in asked if q not in questions)
        return doc

    def save(mapping: dict[str, Any], first: bool) -> dict[str, Any]:
        return core.run("mapping_create_draft" if first else "mapping_update_draft",
                        {**mapping, "snapshot": snapshot, "open_questions": questions})

    stage("checking")
    draft: dict[str, Any] | None
    try:
        draft = core.run("mapping_get_draft", {"source": source, "dataset": dataset})
    except RuntimeError as e:
        if "no_such_draft" not in str(e):
            raise
        draft = None
    if draft is None:
        try:
            draft = core.run("mapping_create_draft", {"source": source, "dataset": dataset, "snapshot": snapshot})   # the template, copied by code
        except RuntimeError as e:
            if "no_template" not in str(e):
                raise
            stage("writing")
            draft = save(_whole(ask("whole", {}), source, dataset, schema), first=True)
        else:
            if draft["gaps"]:
                stage("writing")
                tables = {g["table"] for g in draft["gaps"]}
                doc = ask("gaps", {"gaps": gaps_text(draft["gaps"]), "template_rules": mapping_text(rules_for(draft["mapping"], tables))})
                merged, unapplied = merge_additions(json.loads(json.dumps(draft["mapping"])), doc.get("additions") or [])
                questions.extend(f"An addition named no rule of the mapping and was not applied: {json.dumps(a)}" for a in unapplied)
                draft = save(merged, first=False)
    else:
        questions.extend(draft.get("open_questions") or [])
        if change:
            stage("writing")
            doc = ask("change", {"current_mapping": mapping_text(draft["mapping"]), "change_request": change})
            draft = save(_whole(doc, source, dataset, schema), first=False)
        elif snapshot:
            draft = save(draft["mapping"], first=False)          # the same mapping, checked against the pull named
    for _ in range(FIX_ROUNDS):
        if not draft["problems"]:
            break
        stage("fixing")
        doc = ask("fix", {"current_mapping": mapping_text(draft["mapping"]), "problems": "\n".join(f"- {p}" for p in draft["problems"])})
        draft = save(_whole(doc, source, dataset, schema), first=False)
    previewed = False
    if not draft["problems"] and draft.get("status") != "active":
        stage("previewing")
        core.run("mapping_preview_draft", {"source": source, "dataset": dataset})
        previewed = True
    return {"source": source, "dataset": dataset, "version": draft["version"], "template": draft.get("template", False),
            "problems": len(draft["problems"]), "open_questions": len(questions), "previewed": previewed, "model_calls": calls}


class MappingJobs:
    """Mapping jobs in flight, by id: whose, which dataset, the stage, and the outcome or the failure's name. One job
    per person at a time, as for replays."""

    def __init__(self, provider: ModelProvider):
        self.provider = provider
        self._jobs: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()

    def start(self, core: Core, ask: dict[str, Any], *, owner: str) -> dict[str, Any]:
        job_id = uuid.uuid4().hex[:12]
        state: dict[str, Any] = {"job": job_id, "owner": owner, "source": ask["source"], "dataset": ask["dataset"],
                                 "stage": "starting", "running": True, "failed": "", "result": None}
        with self._lock:
            if any(j["owner"] == owner and j["running"] for j in self._jobs.values()):
                raise Busy("a mapping job of yours is still running; ask again when it has finished")
            self._jobs[job_id] = state

        def progress(stage: str) -> None:
            with self._lock:
                state["stage"] = stage

        def work() -> None:
            try:
                result = write_mapping(core, self.provider, ask["source"], ask["dataset"], snapshot=ask.get("snapshot") or "",
                                       change=ask.get("change") or "", progress=progress)
                with self._lock:
                    state["result"] = result
            except Exception as e:
                log.warning("mapping %s/%s failed: %s", ask["source"], ask["dataset"], type(e).__name__)
                with self._lock:
                    state["failed"] = str(e)[:300]
            finally:
                with self._lock:
                    state["running"] = False
                    state["stage"] = "done"

        threading.Thread(target=work, daemon=True).start()
        return _shown(state)

    def status(self, job_id: str, *, owner: str) -> dict[str, Any] | None:
        with self._lock:
            s = self._jobs.get(job_id)
            return _shown(s) if s and s["owner"] == owner else None


def _shown(state: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in state.items() if k != "owner"}
