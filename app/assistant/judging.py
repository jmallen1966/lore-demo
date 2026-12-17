"""The judging pass (architecture, section 10): the pairs the match rules put together that nobody has judged go to
the model in batches, with everything the graph holds about each side, and each judgement comes back as a match
proposal for a reviewer to decide. Code finds the pairs, builds each pack and records what the model returns; the
judgement is the model's, and the decision stays a person's. The pass runs in the assistant service because the model
provider lives here; it reaches the core over MCP as the person's assistant does, since every tool it uses is a
model's (the candidates list, the entity read, the schema, the proposal), so a proposal is recorded as the person's
via the assistant, as one the chat makes is. It runs after a load and when a person asks for it in the panel.

The task is the schema and the pairs first, then the owner's prompt (prompts/judge.md, word for word), then one line
asking for the judgements: the material first and the instruction last, the sources' text marked off from the words
because it is untrusted. The reply is two tagged lines per pair. A pair whose judgement is not one of the three
words, or whose reason is empty, is left unjudged and counted, never read into something else; a proposal the core
refuses (already proposed meanwhile, a person's not-this, no rule) is counted by its code. A reply cut off at
max_tokens is a failure, not a judgement."""
from __future__ import annotations

import json
import logging
import re
import threading
import uuid
from pathlib import Path
from typing import Any, Callable

from .provider import Message, ModelProvider, ToolCall
from .replays import Busy, Core, CoreError

log = logging.getLogger("lore.assistant.judging")

PROMPT = Path(__file__).with_name("prompts") / "judge.md"
CLOSING = "Judge these pairs now, two lines per pair as described above."
BATCH = 20              # pairs per model call: a few hundred tokens each, well under the order-matters threshold
JUDGEMENTS = ("same", "different", "unsure")
PAGE = 200              # the candidates list's budget

Progress = Callable[[str], None]


def prompt_text() -> str:
    return PROMPT.read_text()


def _block(tag: str, body: str, **attrs: str) -> str:
    opening = tag + "".join(f' {k}="{v}"' for k, v in attrs.items())
    return f"<{opening}>\n{body.strip()}\n</{tag}>"


def schema_text(schema: dict[str, Any], type_name: str) -> str:
    """One entity type as the prompt's <schema> block describes it: its description, kinds and fields."""
    t = schema["entity_types"][type_name]
    kinds = t.get("kinds") or {}
    values = (t["fields"].get("kind") or {}).get("values") or list(kinds)
    lines = [f"entity type {type_name}: {t['description']}"]
    if values:
        lines.append("kinds: " + ", ".join(values))
    lines.append("fields: " + ", ".join(n for n in t["fields"] if n != "kind"))
    return "\n".join(lines)


def side_text(e: dict[str, Any]) -> str:
    """One record as the prompt's <a> or <b> describes it, from the entity read: id, kind and name; the other names
    its sources give; its sources with their keys; its fields with the source of each; its relationships; what a
    person has confirmed; and the entities a person has said it is not."""
    lines = [f"id: {e['id']}", f"kind: {e['kind']}", f"name: {e['name']}"]
    others = [n for n in e.get("source_names") or [] if n and n != e["name"]]
    lines.append("other names: " + (", ".join(dict.fromkeys(others)) or "none"))
    lines.append("sources and keys: " + (", ".join(e.get("source_keys") or []) or "none"))
    given = e.get("field_sources") or {}
    fields = [f"{k}: {json.dumps(v) if not isinstance(v, str) else v}" + (f" (from {given[k]})" if given.get(k) else "")
              for k, v in (e.get("fields") or {}).items() if k not in ("kind", "name", "not_this")]
    lines.append("fields: " + ("; ".join(fields) or "none"))
    rels = [f"{r['type']} {'to' if r['direction'] == 'out' else 'from'} {r['other_name']} ({r['other_type']}, from "
            f"{', '.join(r.get('sources') or []) or 'unknown'})" for r in e.get("relationships") or []]
    lines.append("relationships: " + ("; ".join(rels) or "none"))
    c = e.get("confirmation")
    lines.append("confirmed: " + (f"by {c['by']} on {c['at'][:10]}" + (f", since then changed: {', '.join(c['changed'])}"
                                  if c.get("changed") else "") if c else "no"))
    nots = [n["name"] for n in e.get("not_this") or []]
    lines.append("a person has said it is not: " + (", ".join(nots) or "nobody has"))
    return "\n".join(lines)


def paired_by(c: dict[str, Any]) -> str:
    if c["rule"] == ["similar"]:
        return f"names the vector index scores alike, {c['score']:.2f}"
    return "equal " + " and ".join(c["rule"])


def pair_text(n: int, c: dict[str, Any], a: dict[str, Any], b: dict[str, Any]) -> str:
    return _block("pair", "\n".join([_block("paired_by", paired_by(c)), _block("a", side_text(a)), _block("b", side_text(b))]),
                  n=str(n))


def task_for(prompt: str, schema: str, pairs: list[str]) -> str:
    return _block("schema", schema) + "\n\n" + "\n\n".join(pairs) + "\n\n" + prompt.strip() + "\n\n" + CLOSING


_JUDGEMENT = re.compile(r'<judgement pair="(\d+)">\s*(\w+)\s*</judgement>')
_REASON = re.compile(r'<reason pair="(\d+)">(.*?)</reason>', re.S)


def parse_reply(text: str) -> dict[int, tuple[str, str]]:
    """Each pair's judgement and reason, for the pairs where the judgement is one of the three words and the reason
    is not empty; the rest are left out, since code reads the exact values and interprets nothing else."""
    reasons = {int(n): " ".join(r.split()) for n, r in _REASON.findall(text)}
    out: dict[int, tuple[str, str]] = {}
    for n, j in _JUDGEMENT.findall(text):
        if j in JUDGEMENTS and reasons.get(int(n)):
            out[int(n)] = (j, reasons[int(n)])
    return out


class McpCore:
    """The core as the pass reaches it: the person's own tools connection, carrying their token, so the MCP server
    names the agent and the core authorises each call as the person via the assistant. A tool's error text is the
    code and the message as the server writes them."""

    def __init__(self, tools: Any):
        self.tools = tools

    def run(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        r = self.tools.run(ToolCall(id=uuid.uuid4().hex, name=name, arguments=arguments))
        if r.is_error:
            code, _, message = r.content.partition(": ")
            raise CoreError(name, 0, code if code.replace("_", "").isalnum() else "", message or r.content)
        return json.loads(r.content)


class Judging:
    """One run of the pass: the pairs nobody has judged, read in full, judged in batches, each judgement recorded as
    a proposal. `type` narrows it to one entity type; blank is every type with match rules."""

    def __init__(self, core: Core, provider: ModelProvider):
        self.core, self.provider = core, provider

    def _unjudged(self, type_name: str) -> list[dict[str, Any]]:
        found: list[dict[str, Any]] = []
        offset = 0
        while True:
            page = self.core.run("review_list_candidates", {"type": type_name, "limit": PAGE, "offset": offset})
            found.extend(c for c in page["candidates"] if not c.get("proposal"))
            offset += len(page["candidates"])
            if offset >= page["total"] or not page["candidates"]:
                return found

    def _judge(self, schema: dict[str, Any], batch: list[dict[str, Any]], entities: dict[str, dict[str, Any]]) -> dict[int, tuple[str, str]]:
        texts = [pair_text(i + 1, c, entities[c["a"]["id"]], entities[c["b"]["id"]]) for i, c in enumerate(batch)]
        task = task_for(prompt_text(), schema_text(schema, batch[0]["type"]), texts)
        log.info("judging %s: %d pairs, %d chars", batch[0]["type"], len(batch), len(task))
        reply = self.provider.complete([Message(role="user", text=task)], [], system=None)
        log.info("judging %s: tokens in %s, out %s", batch[0]["type"],
                 (reply.usage.get("input") or 0) + (reply.usage.get("cache_written") or 0) + (reply.usage.get("cache_read") or 0),
                 reply.usage.get("output"))
        if reply.stop_reason == "max_tokens":
            raise RuntimeError("the reply was cut off; raise LORE_JUDGE_MAX_TOKENS")
        return parse_reply(reply.text)

    def run(self, type_name: str = "", progress: Progress | None = None) -> dict[str, Any]:
        stage = progress or (lambda s: None)
        stage("finding")
        pairs = self._unjudged(type_name)
        result: dict[str, Any] = {"type": type_name, "pairs": len(pairs), "judged": dict.fromkeys(JUDGEMENTS, 0),
                                  "unanswered": 0, "refused": {}, "model_calls": 0}
        if not pairs:
            return result
        stage("reading")
        schema = self.core.run("explore_get_schema", {})
        entities: dict[str, dict[str, Any]] = {}
        for c in pairs:
            for side in (c["a"], c["b"]):
                if side["id"] not in entities:
                    entities[side["id"]] = self.core.run("explore_get_entity", {"entity_id": side["id"]})
        pairs.sort(key=lambda c: c["type"])             # one type per call: the schema block describes it
        batches: list[list[dict[str, Any]]] = []
        for c in pairs:
            if batches and batches[-1][0]["type"] == c["type"] and len(batches[-1]) < BATCH:
                batches[-1].append(c)
            else:
                batches.append([c])
        for batch in batches:
            stage("judging")
            judged = self._judge(schema, batch, entities)
            result["model_calls"] += 1
            stage("recording")
            for i, c in enumerate(batch):
                if i + 1 not in judged:
                    result["unanswered"] += 1
                    continue
                judgement, reason = judged[i + 1]
                try:
                    self.core.run("review_propose_match", {"a_id": c["a"]["id"], "b_id": c["b"]["id"],
                                                           "judgement": judgement, "reason": reason})
                    result["judged"][judgement] += 1
                except CoreError as e:
                    result["refused"][e.code or "error"] = result["refused"].get(e.code or "error", 0) + 1
        return result


class JudgeJobs:
    """Judging passes in flight, by id: whose, the type, the stage, and the outcome or the failure's name. One per
    person at a time, as for replays and mappings."""

    def __init__(self, provider: ModelProvider):
        self.provider = provider
        self._jobs: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()

    def start(self, core: Core, type_name: str, *, owner: str) -> dict[str, Any]:
        job_id = uuid.uuid4().hex[:12]
        state: dict[str, Any] = {"job": job_id, "owner": owner, "type": type_name, "stage": "starting", "running": True,
                                 "failed": "", "result": None}
        with self._lock:
            if any(j["owner"] == owner and j["running"] for j in self._jobs.values()):
                raise Busy("a judging pass of yours is still running; ask again when it has finished")
            self._jobs[job_id] = state

        def progress(stage: str) -> None:
            with self._lock:
                state["stage"] = stage

        def work() -> None:
            try:
                result = Judging(core, self.provider).run(type_name, progress)
                with self._lock:
                    state["result"] = result
            except Exception as e:
                log.warning("judging pass failed: %s", type(e).__name__)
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
