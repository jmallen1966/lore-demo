"""The mapping job and the conversation about a mapping (architecture, section 13). One dataset's mapping is written
as far as code can take it and by the model only where a judgement is needed: code copies the shipped template, runs
the checker, merges what the model adds, saves each version and previews the result; the model is called for the gaps
the checker found between the template and this instance's pull, for the whole mapping when no template ships, and
for a fix when the checker still reports problems. Then the model opens the conversation: what it decided, what the
rules leave out and what it could not decide, with the whole state in front of it. While the mapping or its preview
is on the canvas the chat panel talks to this model: every turn is rebuilt from the current state by code, the model
answers in words, and a change it makes to the rules is checked, saved and previewed before its words come back. The
job and the talk run in the assistant service because the model provider lives here; they reach the core as the
person, through the API with their token, since every operation they use is panel-exposed and never a model's.
Nothing here reads the lake or the workspace directly.

The task is the input blocks first (the dataset, the profile, the schema, then what the mode brings: the draft, the
preview, the conversation, the gaps, the problems, the mode itself and the person's message last of the blocks), then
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
from .replays import Busy, Core, CoreError

log = logging.getLogger("lore.assistant.mappings")

PROMPT = Path(__file__).with_name("prompts") / "mapping.md"
CLOSING = {
    "gaps": "Write the additions for these gaps now, in the two blocks described above.",
    "whole": "Write the whole mapping now, in the two blocks described above.",
    "fix": "Write the mapping with the problems fixed now, in the two blocks described above.",
    "opening": "Open the conversation about this mapping now, as described above.",
    "talk": "Answer the person now, as described above.",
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
    elif f.get("examples"):
        s += " such as " + "/".join(f["examples"])
    return s


def schema_text(schema: dict[str, Any]) -> str:
    """The schema as lines: each entity type with its kinds and fields, each relationship type with the pairs it
    connects. A type's kinds are the kind field's values; the kinds table only adds fields to some of them. The kind
    field is left out of the fields: the route or target sets it."""
    lines = [f"schema version {schema['version']}"]
    for name, t in schema["entity_types"].items():
        kinds = t.get("kinds") or {}
        values = (t["fields"].get("kind") or {}).get("values") or list(kinds)
        lines.append(f"entity type {name}: {t['description']}")
        if values:
            lines.append("  kinds: " + ", ".join(values))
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
    """The user message: the input blocks first, the prompt word for word, the ask last. `blocks` are the ones the
    mode adds (draft, preview, conversation, gaps, template_rules, problems, message), in the order given."""
    parts = [_block("dataset", f"source: {source}\ndataset: {dataset}\nschema_version: {schema['version']}"),
             _block("profile", profile_text(profile)), _block("schema", schema_text(schema))]
    parts += [_block(k, v) for k, v in blocks.items() if k != "message"]
    parts.append(_block("mode", mode))
    if "message" in blocks:
        parts.append(_block("message", blocks["message"]))
    return "\n\n".join(parts) + "\n\n" + prompt.strip() + "\n\n" + CLOSING[mode]


def draft_text(draft: dict[str, Any]) -> str:
    """The draft as the model reads it: its state, what the model itself added to the template, the checker's
    findings and the open questions on record, then the mapping."""
    lines = [f"status: {draft.get('status', 'draft')}", f"version: {draft.get('version', '')}",
             "checked against: " + (draft.get("checked_against") or "the flat files"),
             "from the template: " + ("yes" if draft.get("template") else "no")]
    if draft.get("additions"):
        lines.append("your additions to the template, merged into the rules below:")
        lines.append(yaml.safe_dump(draft["additions"], sort_keys=False, allow_unicode=True, width=120).rstrip())
    for name in ("problems", "notes", "open_questions"):
        items = draft.get(name) or []
        lines.append(f"{name.replace('_', ' ')}: " + ("none" if not items else ""))
        lines += [f"- {x}" for x in items]
    lines.append("mapping:")
    lines.append(mapping_text(draft.get("mapping") or {}).rstrip())
    return "\n".join(lines)


def preview_text(preview: dict[str, Any]) -> str:
    """The preview as lines: counts in and out, rejects by reason, rows left out and by which rule, columns unread."""
    lines = ["rows in: " + (", ".join(f"{t} {n}" for t, n in (preview.get("rows_in") or {}).items()) or "none")]
    lines.append("entities: " + (", ".join(f"{c['target']} {c['count']}" for c in preview.get("by_target") or []) or "none"))
    lines.append("relationships: " + (", ".join(f"{c['type']} {c['count']}" + (f" ({c['unresolved_ends']} ends with no entity)" if c.get("unresolved_ends") else "")
                                                for c in preview.get("by_type") or []) or "none"))
    lines.append("rejected: " + (", ".join(f"{c['count']} rows: {c['reason']}" for c in preview.get("rejects") or []) or "none"))
    left = preview.get("left_out") or {}
    lines.append("left out, nothing to map: " + (", ".join(f"{t}: " + ", ".join(f"{n} rows by {rule}" for rule, n in rules.items())
                                                             for t, rules in left.items()) or "none"))
    unmapped = preview.get("unmapped") or {}
    lines.append("columns no rule reads: " + (", ".join(f"{t}: {', '.join(cols)}" for t, cols in unmapped.items()) or "none"))
    return "\n".join(lines)


def conversation_text(transcript: list[tuple[str, str]]) -> str:
    return "\n\n".join(f"{who}: {text}" for who, text in transcript) or "nothing yet"



def parse_reply(text: str, *, mapping_required: bool = True) -> tuple[str, dict[str, Any] | None, list[str] | None]:
    """The words outside the blocks, the <mapping> block as a document when there is one, and the <open_questions>
    lines, None when the reply has no such block. The document's content is checked by the core, not here."""
    m = re.search(r"<mapping>\s*(.*?)\s*</mapping>", text, re.S)
    doc: dict[str, Any] | None = None
    if m:
        try:
            doc = yaml.safe_load(m.group(1))
        except yaml.YAMLError as e:
            raise RuntimeError(f"the mapping block is not YAML: {type(e).__name__}") from None
        if not isinstance(doc, dict):
            raise RuntimeError("the mapping block is not a document")
    elif mapping_required:
        raise RuntimeError("the reply has no <mapping> block")
    q = re.search(r"<open_questions>\s*(.*?)\s*</open_questions>", text, re.S)
    words = re.sub(r"<(mapping|open_questions)>.*?</\1>", "", text, flags=re.S).strip()
    if not q:
        return words, doc, None
    lines = [ln.strip().lstrip("-*• ").strip() for ln in q.group(1).splitlines()]
    return words, doc, [ln for ln in lines if ln and ln.lower().rstrip(".") != NONE]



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


class Talk:
    """One person's conversation with the mapping model about one dataset, in the chat panel while the mapping or
    its preview is on the canvas. Every turn is built by code from the current state (profile, schema, draft, and
    the preview when the draft has no problems), the conversation so far and the person's words; the model answers
    in words, and when it changes the rules code checks, saves and previews the new version. The opening turn,
    after the job has written and checked the mapping, is the model's own: what it decided and what it left out."""

    def __init__(self, core: Core, provider: ModelProvider, source: str, dataset: str):
        self.core, self.provider, self.source, self.dataset = core, provider, source, dataset
        self.transcript: list[tuple[str, str]] = []
        self.lock = threading.Lock()
        self.calls = 0

    def _ask(self, mode: str, blocks: dict[str, str], profile: dict[str, Any], schema: dict[str, Any], *,
             mapping_required: bool) -> tuple[str, dict[str, Any] | None, list[str]]:
        task = task_for(prompt_text(), self.source, self.dataset, profile, schema, mode, blocks)
        log.info("mapping %s/%s: %s, %d chars", self.source, self.dataset, mode, len(task))
        reply = self.provider.complete([Message(role="user", text=task)], [], system=None)
        self.calls += 1
        log.info("mapping %s/%s: tokens in %s, out %s", self.source, self.dataset,
                 (reply.usage.get("input") or 0) + (reply.usage.get("cache_written") or 0) + (reply.usage.get("cache_read") or 0),
                 reply.usage.get("output"))
        if reply.stop_reason == "max_tokens":
            raise RuntimeError("the reply was cut off; raise LORE_MAPPING_MAX_TOKENS")
        return parse_reply(reply.text, mapping_required=mapping_required)

    def _save(self, mapping: dict[str, Any], *, first: bool, snapshot: str, questions: list[str],
              additions: list[Any]) -> dict[str, Any]:
        return self.core.run("mapping_create_draft" if first else "mapping_update_draft",
                             {**mapping, "snapshot": snapshot, "open_questions": questions, "additions": additions})

    def _fix(self, draft: dict[str, Any], profile: dict[str, Any], schema: dict[str, Any], snapshot: str,
             questions: list[str], stage: Progress) -> dict[str, Any]:
        """The checker's problems back to the model, FIX_ROUNDS times at most; then the preview when it is clean."""
        for _ in range(FIX_ROUNDS):
            if not draft["problems"]:
                break
            stage("fixing")
            _, doc, asked = self._ask("fix", {"current_mapping": mapping_text(draft["mapping"]),
                                              "problems": "\n".join(f"- {p}" for p in draft["problems"])}, profile, schema,
                                      mapping_required=True)
            questions.extend(q for q in asked or [] if q not in questions)
            draft = self._save(_whole(doc, self.source, self.dataset, schema), first=False, snapshot=snapshot,
                               questions=questions, additions=draft.get("additions") or [])
        return draft

    def _preview(self, draft: dict[str, Any], stage: Progress) -> dict[str, Any] | None:
        """The dry run of any draft the checker passes, an approved one included: the model answers about what the
        rules produce, and once the mapping is active that is what the next load will produce."""
        if draft["problems"]:
            return None
        stage("previewing")
        return self.core.run("mapping_preview_draft", {"source": self.source, "dataset": self.dataset})

    def _context(self, draft: dict[str, Any], preview: dict[str, Any] | None) -> dict[str, str]:
        blocks = {"draft": draft_text(draft)}
        if preview is not None:
            blocks["preview"] = preview_text(preview)
        blocks["conversation"] = conversation_text(self.transcript)
        return blocks

    def write(self, *, snapshot: str = "", progress: Progress | None = None) -> dict[str, Any]:
        """The job: the template copied and checked by code, the model asked for the gaps or, with no template, for
        the whole mapping, the checker's problems back to it, the preview, and then the model's opening words."""
        stage = progress or (lambda s: None)
        with self.lock:
            stage("profiling")
            profile = self.core.run("mapping_get_source_profile", {"source": self.source, "dataset": self.dataset, "snapshot": snapshot})
            schema = self.core.run("explore_get_schema", {})
            questions: list[str] = []
            before = self.calls
            stage("checking")
            draft: dict[str, Any] | None
            try:
                draft = self.core.run("mapping_get_draft", {"source": self.source, "dataset": self.dataset})
            except CoreError as e:
                if e.code != "no_such_draft":
                    raise
                draft = None
            if draft is None:
                try:    # the template, copied by code
                    draft = self.core.run("mapping_create_draft", {"source": self.source, "dataset": self.dataset, "snapshot": snapshot})
                except CoreError as e:
                    if e.code != "no_template":
                        raise
                    stage("writing")
                    _, doc, asked = self._ask("whole", {}, profile, schema, mapping_required=True)
                    questions.extend(asked or [])
                    draft = self._save(_whole(doc, self.source, self.dataset, schema), first=True, snapshot=snapshot,
                                       questions=questions, additions=[])
                else:
                    if draft["gaps"]:
                        stage("writing")
                        tables = {g["table"] for g in draft["gaps"]}
                        _, doc, asked = self._ask("gaps", {"gaps": gaps_text(draft["gaps"]),
                                                           "template_rules": mapping_text(rules_for(draft["mapping"], tables))},
                                                  profile, schema, mapping_required=True)
                        questions.extend(asked or [])
                        additions = [a for a in (doc.get("additions") or []) if isinstance(a, dict)]
                        merged, unapplied = merge_additions(json.loads(json.dumps(draft["mapping"])), doc.get("additions") or [])
                        questions.extend(f"An addition named no rule of the mapping and was not applied: {json.dumps(a)}" for a in unapplied)
                        draft = self._save(merged, first=False, snapshot=snapshot, questions=questions,
                                           additions=[a for a in additions if a not in unapplied])
            else:
                questions.extend(draft.get("open_questions") or [])
                if snapshot:    # a remap: the same mapping, checked against the pull named
                    draft = self._save(draft["mapping"], first=False, snapshot=snapshot, questions=questions,
                                       additions=draft.get("additions") or [])
            draft = self._fix(draft, profile, schema, snapshot, questions, stage)
            preview = self._preview(draft, stage)
            stage("opening")
            words, _, asked = self._ask("opening", self._context(draft, preview), profile, schema, mapping_required=False)
            if asked is not None and asked != (draft.get("open_questions") or []):      # the block holds every question still open
                draft = self._save(draft["mapping"], first=False, snapshot=snapshot, questions=asked,
                                   additions=draft.get("additions") or [])
                preview = self._preview(draft, stage)
            self.transcript.append(("you", words))
            return {"source": self.source, "dataset": self.dataset, "version": draft["version"], "template": draft.get("template", False),
                    "problems": len(draft["problems"]), "open_questions": len(draft.get("open_questions") or []),
                    "previewed": preview is not None, "model_calls": self.calls - before, "text": words}

    def say(self, message: str, *, progress: Progress | None = None) -> dict[str, Any]:
        """The person's turn: the model answers, and when it changes the rules the new version is checked, saved
        and previewed before the words come back. The reply says the mapping changed whenever a version was saved,
        the rules or only the open questions, since the panel fetches the page again on that word (2026-12-17, after
        an answered question left the canvas on the version before)."""
        stage = progress or (lambda s: None)
        if not self.lock.acquire(blocking=False):
            raise Busy("the mapping model is still answering; ask again when it has finished")
        try:
            stage("reading")
            draft = self.core.run("mapping_get_draft", {"source": self.source, "dataset": self.dataset})
            snapshot = draft.get("checked_against") or ""
            profile = self.core.run("mapping_get_source_profile", {"source": self.source, "dataset": self.dataset, "snapshot": snapshot})
            schema = self.core.run("explore_get_schema", {})
            preview = self._preview(draft, stage)
            before = self.calls
            stage("thinking")
            blocks = self._context(draft, preview)
            blocks["message"] = message
            words, doc, asked = self._ask("talk", blocks, profile, schema, mapping_required=False)
            version = draft["version"]
            if doc is not None:
                stage("checking")
                questions = list(asked or [])
                draft = self._save(_whole(doc, self.source, self.dataset, schema), first=False, snapshot=snapshot,
                                   questions=questions, additions=draft.get("additions") or [])
                draft = self._fix(draft, profile, schema, snapshot, questions, stage)
                preview = self._preview(draft, stage)
            elif asked is not None and asked != (draft.get("open_questions") or []) and draft.get("status") != "active":
                draft = self._save(draft["mapping"], first=False, snapshot=snapshot, questions=asked,
                                   additions=draft.get("additions") or [])
                preview = self._preview(draft, stage)
            self.transcript.append(("person", message))
            self.transcript.append(("you", words))
            return {"source": self.source, "dataset": self.dataset, "version": draft["version"], "problems": len(draft["problems"]),
                    "open_questions": len(draft.get("open_questions") or []), "previewed": preview is not None,
                    "changed": draft["version"] != version, "model_calls": self.calls - before, "text": words}
        finally:
            self.lock.release()


def write_mapping(core: Core, provider: ModelProvider, source: str, dataset: str, *, snapshot: str = "",
                  progress: Progress | None = None) -> dict[str, Any]:
    """One dataset's mapping written, checked, previewed and opened, as a job with no conversation before it."""
    return Talk(core, provider, source, dataset).write(snapshot=snapshot, progress=progress)


class MappingJobs:
    """Mapping jobs in flight, by id: whose, which dataset, the stage, and the outcome or the failure's name; and
    the conversations about mappings, one per person and dataset. One job per person at a time, as for replays."""

    def __init__(self, provider: ModelProvider):
        self.provider = provider
        self._jobs: dict[str, dict[str, Any]] = {}
        self._talks: dict[tuple[str, str, str], Talk] = {}
        self._lock = threading.Lock()

    def talk(self, core: Core, source: str, dataset: str, *, owner: str) -> Talk:
        """The person's conversation about the dataset, started on first use; the core is the one with their newest
        token."""
        with self._lock:
            t = self._talks.get((owner, source, dataset))
            if t is None:
                t = self._talks[(owner, source, dataset)] = Talk(core, self.provider, source, dataset)
            else:
                t.core = core
            return t

    def start(self, core: Core, ask: dict[str, Any], *, owner: str) -> dict[str, Any]:
        job_id = uuid.uuid4().hex[:12]
        state: dict[str, Any] = {"job": job_id, "owner": owner, "source": ask["source"], "dataset": ask["dataset"],
                                 "stage": "starting", "running": True, "failed": "", "result": None}
        with self._lock:
            if any(j["owner"] == owner and j["running"] for j in self._jobs.values()):
                raise Busy("a mapping job of yours is still running; ask again when it has finished")
            self._jobs[job_id] = state
        talk = self.talk(core, ask["source"], ask["dataset"], owner=owner)

        def progress(stage: str) -> None:
            with self._lock:
                state["stage"] = stage

        def work() -> None:
            try:
                result = talk.write(snapshot=ask.get("snapshot") or "", progress=progress)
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
