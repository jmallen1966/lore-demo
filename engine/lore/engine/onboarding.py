"""The onboarding agent (the Onboarding tab): a person and the agent agree how to read one data source, a step at a
time. Each step opens once the person agrees the one before it.

1. Research: the agent searches the web for how the source is usually framed (its objects, ids, references, codes,
   the shape of a pull); each point cites its pages. The person corrects it until they agree.
2. Sample: a pull of the source. One of the estate four is pulled from its API; a new source is the files the person
   adds.
3. Mapping: the agent writes the adapter from the sample, the research and the person's answers (engine/
   adapter_builder.py writes it; code runs each draft). Then it asks what only the person can settle. Each round of
   answers makes the next draft.
4. Test load: code runs the draft on the sample and reports what it maps and what it can't account for.
5. Approve: the draft becomes the source's adapter in use, with the person's name, and its load goes to the estate.

Code keeps the steps, runs the drafts and checks them; the research, the adapter and the questions are the model's.
Each step's model is a setting (LORE_ONBOARD_RESEARCH_MODEL, LORE_ONBOARD_ADAPTER_MODEL,
LORE_ONBOARD_QUESTIONS_MODEL); Sonnet 5.5 until a test says otherwise.

In the lake:
  onboarding/sources.json                            the sources added on the tab: {source: {label, about}}
  onboarding/<source>/onboard-<UTC>/onboarding.json  one onboarding, every step and every draft in it
  sources/onboarded/<source>/pull-<UTC>/<file>.json  a new source's pull: the files the person added
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .. import config
from ..collection import adapters
from ..storage import lake
from . import adapter_builder, gateway

PROMPTS = Path(__file__).resolve().parents[1] / "prompts" / "onboarding"
STEPS = ("research", "sample", "mapping", "test", "approve")
SEARCH = {"type": "web_search_20260209", "name": "web_search", "max_uses": 8}
REGISTRY = "onboarding/sources.json"


def models() -> dict[str, str]:
    return {"research": config.env("LORE_ONBOARD_RESEARCH_MODEL", "claude-sonnet-5-5"),
            "adapter": config.env("LORE_ONBOARD_ADAPTER_MODEL", "claude-sonnet-5-5"),
            "questions": config.env("LORE_ONBOARD_QUESTIONS_MODEL", "claude-sonnet-5-5")}


# ---------------------------------------------------------------- sources

def added() -> dict[str, dict]:
    """The sources added on the tab, each registered with the adapters so it loads like the estate four."""
    try:
        reg = json.loads(lake.get(REGISTRY) or "{}")
    except json.JSONDecodeError:
        reg = {}
    for s, v in reg.items():
        adapters.add_source(s, v.get("label") or s)
    return reg


def slug(label: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")
    if not s:
        raise ValueError("give the source a name")
    return s


def add(label: str, about: str) -> str:
    """Add a new source by its name and a line on what it is. Returns its id."""
    label = label.strip()
    s = slug(label)
    reg = added()
    if s in adapters.SOURCES and s not in reg:
        raise ValueError(f"{label} is already a source")
    reg[s] = {"label": label, "about": about.strip()}
    lake.put(REGISTRY, json.dumps(reg, indent=1))
    adapters.add_source(s, label)
    return s


def sources() -> list[dict]:
    reg = added()
    out = []
    for s, label in adapters.LABELS.items():
        cur = current(s)
        out.append({"source": s, "label": label, "new": s in reg, "about": reg.get(s, {}).get("about", ""),
                    "onboarding": cur["stamp"] if cur else None, "step": cur["step"] if cur else None})
    return out


# ---------------------------------------------------------------- the onboarding's state

def _folder(source: str) -> str:
    return f"onboarding/{source}/onboard"


def stamps(source: str) -> list[str]:
    return adapters._stamps(_folder(source))


def current(source: str) -> dict | None:
    st = stamps(source)
    if not st:
        return None
    body = lake.get(f"{_folder(source)}-{st[-1]}/onboarding.json")
    return json.loads(body) if body else None


def save(state: dict) -> dict:
    lake.put(f"{_folder(state['source'])}-{state['stamp']}/onboarding.json", json.dumps(state, indent=1))
    return state


def start(source: str, by: str | None = None) -> dict:
    """A new onboarding of the source, from scratch. An earlier one stays in the lake."""
    reg = added()
    if source not in adapters.SOURCES:
        raise ValueError(f"no source {source}")
    return save({"source": source, "label": adapters.LABELS[source], "about": reg.get(source, {}).get("about", ""),
                 "stamp": adapters.now(), "by": by, "step": "research",
                 "research": {"versions": [], "agreed": False},
                 "sample": {"pull": None, "files": [], "agreed": False},
                 "mapping": {"drafts": [], "agreed": False},
                 "test": None, "approved": None})


def need(source: str) -> dict:
    st = current(source)
    if not st:
        raise ValueError(f"{source} is not being onboarded: start it first")
    return st


def agree(source: str, step: str) -> dict:
    """The person agrees a step; the next one opens."""
    st = need(source)
    if step == "research" and not st["research"]["versions"]:
        raise ValueError("there is no research to agree yet")
    if step == "sample" and not st["sample"]["pull"]:
        raise ValueError("pick or add a sample pull first")
    if step == "mapping" and not st["mapping"]["drafts"]:
        raise ValueError("there is no draft to agree yet")
    if step not in ("research", "sample", "mapping"):
        raise ValueError(f"step {step} is not agreed this way")
    st[step]["agreed"] = True
    st["step"] = STEPS[STEPS.index(step) + 1]
    if step == "mapping":
        test(source, st)
    return save(st)


# ---------------------------------------------------------------- 1 research

def _json_block(text: str) -> dict | None:
    m = re.findall(r"```(?:json)?\s*\n(.*?)```", text, re.S)
    for body in reversed(m or [text]):
        try:
            v = json.loads(body)
            if isinstance(v, dict):
                return v
        except json.JSONDecodeError:
            continue
    return None


def _found(msgs: list[Any]) -> list[dict]:
    """The pages the searches returned: url and title."""
    out, seen = [], set()
    for m in msgs:
        for b in m.content if isinstance(m.content, list) else []:
            if isinstance(b, dict) and b.get("type") == "web_search_tool_result" and isinstance(b.get("content"), list):
                for r in b["content"]:
                    u = r.get("url") if isinstance(r, dict) else None
                    if u and u not in seen:
                        seen.add(u)
                        out.append({"url": u, "title": r.get("title") or u})
    return out


def research(source: str, correction: str | None = None) -> dict:
    """The agent's research on the source (a new version from the person's correction, when given)."""
    from langchain_core.messages import HumanMessage
    st = need(source)
    about = f"{st['label']}" + (f": {st['about']}" if st["about"] else "")
    versions = st["research"]["versions"]
    if correction and versions:
        last = {k: versions[-1][k] for k in ("summary", "points", "open")}
        task = ("## Your research so far\n\n```json\n" + json.dumps(last, indent=1) + "\n```\n\n"
                f"## What the person says about it\n\n{correction.strip()}\n\n"
                "Give the whole research again: keep what still holds, change what the person corrects, and search "
                "again where you need to.")
    else:
        task = "Research the source."
    text = ((PROMPTS / "research.md").read_text().replace("{schema}", adapters.SCHEMA.read_text().strip())
            .replace("{source}", about).replace("{task}", task))
    model = models()["research"]

    def make():
        msgs: list[Any] = [HumanMessage(text)]
        replies = []
        for _ in range(4):        # a long search can pause the turn; send it back to carry on
            msg = gateway.converse(msgs, model, [SEARCH], max_tokens=16000, effort="medium")
            replies.append(msg)
            stop = (msg.response_metadata or {}).get("stop_reason")
            if stop == "refusal":
                raise RuntimeError("the model refused the research")
            if stop != "pause_turn":
                break
            msgs.append(msg)
        return {"text": replies[-1].text, "found": _found(replies)}
    out = gateway.job("onboarding.research", {"v": 1, "model": model, "task": text}, make)
    body = _json_block(out["text"]) or {"summary": out["text"].strip(), "points": [], "open": []}
    urls = {f["url"] for f in out["found"]}
    points = []
    for p in body.get("points") or []:
        cites = [u for u in p.get("sources") or [] if isinstance(u, str)]
        points.append({"topic": p.get("topic") or "", "point": p.get("point") or "", "sources": cites,
                       "not_from_search": [u for u in cites if u not in urls]})   # flagged, never dropped
    versions.append({"at": adapters.now(), "model": model, "correction": correction, "summary": body.get("summary", ""),
                     "points": points, "open": [o for o in body.get("open") or [] if isinstance(o, str)],
                     "found": out["found"]})
    st["research"]["agreed"] = False
    return save(st)


def _research_text(st: dict) -> str:
    v = st["research"]["versions"]
    if not v:
        return "(none)"
    last = v[-1]
    lines = [last["summary"], ""] + [f"- {p['topic']}: {p['point']}" for p in last["points"]]
    if last["open"]:
        lines += ["", "Not found:"] + [f"- {o}" for o in last["open"]]
    return "\n".join(lines)


# ---------------------------------------------------------------- 2 sample

def pull_now(source: str) -> dict:
    """One of the estate four: a fresh pull from its API, used as the sample."""
    from ..collection import estate as feeds
    st = need(source)
    if source not in adapters.FEEDS:
        raise ValueError(f"{st['label']} has no API to pull from here: add its files")
    feeds.seed(only=[adapters.FEEDS[source]])
    return use_pull(source, adapters.pulls(source)[-1])


def add_files(source: str, files: dict[str, str]) -> dict:
    """A new source: the files the person added, kept as one pull, as given."""
    st = need(source)
    if not files:
        raise ValueError("add at least one file")
    parsed = {}
    for name, text in files.items():
        name = Path(name).name
        if not name.endswith(".json"):
            raise ValueError(f"{name}: only JSON files for now")
        try:
            json.loads(text)
        except json.JSONDecodeError as e:
            raise ValueError(f"{name} is not JSON: {e}") from None
        parsed[name] = text
    base, kind = adapters.SOURCES[source]
    stamp = adapters.now()
    for name, text in parsed.items():
        lake.put(f"{base}/{kind}-{stamp}/{name}", text)
    return use_pull(source, stamp, st)


def use_pull(source: str, pull: str, st: dict | None = None) -> dict:
    st = st or need(source)
    if pull not in adapters.pulls(source):
        raise ValueError(f"{source} has no pull {pull}")
    st["sample"] = {"pull": pull, "files": sorted(adapters.pull_files(source, pull)), "agreed": False}
    return save(st)


def pulls(source: str) -> list[dict]:
    return [{"pull": p} for p in reversed(adapters.pulls(source))]


# ---------------------------------------------------------------- 3 mapping

QUESTIONS_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["questions"],
    "properties": {"questions": {"type": "array", "items": {
        "type": "object", "additionalProperties": False, "required": ["question", "why", "assumed", "about"],
        "properties": {"question": {"type": "string"}, "why": {"type": "string"}, "assumed": {"type": "string"},
                       "about": {"type": "string"}}}}}}


def _answers(st: dict) -> list[dict]:
    return [{"question": q["question"], "answer": q["answer"]} for d in st["mapping"]["drafts"]
            for q in d["questions"] if q.get("answer")] + \
           [{"note": d["note"]} for d in st["mapping"]["drafts"] if d.get("note")]


def _answers_text(st: dict) -> str:
    a = _answers(st)
    if not a:
        return "(none yet)"
    return "\n".join(f"- {x['question']}\n  Answer: {x['answer']}" if "question" in x else f"- The person noted: {x['note']}"
                     for x in a)


def draft(source: str, answers: dict[str, str] | None = None, note: str | None = None) -> dict:
    """The next draft of the adapter: the first from the sample and the research; each next one from the last, the
    load report and the person's answers. Then the agent's questions on it."""
    st = need(source)
    if not st["sample"]["pull"]:
        raise ValueError("pick or add a sample pull first")
    drafts = st["mapping"]["drafts"]
    if drafts:
        for i, q in enumerate(drafts[-1]["questions"]):
            a = (answers or {}).get(str(i), "").strip()
            if a:
                q["answer"] = a
        if note and note.strip():
            drafts[-1]["note"] = note.strip()
    files = adapters.pull_files(source, st["sample"]["pull"])
    last = adapters.last_mapped(source)
    context = ("\n\n## How this source is usually framed (research the person agreed)\n\n" + _research_text(st)
               + "\n\n## What the person has told you about this source\n\n" + _answers_text(st)
               + ("\n\nChange what the person's answers call for too, and add a line to `changes`." if drafts else ""))
    previous = (f"draft {len(drafts)}", drafts[-1]["adapter"]) if drafts else None
    report = drafts[-1]["report"] if drafts else None
    if previous and report is None:
        _, report = adapters.run(previous[1], files, source, last)
    model = models()["adapter"]
    text, _, rep, n = adapter_builder.write(source, files, previous, report, last, context, model)
    questions = ask(st, files, text, rep)
    drafts.append({"at": adapters.now(), "model": model, "questions_model": models()["questions"], "adapter": text,
                   "tries": n, "report": rep, "questions": questions, "note": None})
    st["mapping"]["agreed"] = False
    st["test"] = None
    return save(st)


def ask(st: dict, files: dict, adapter: str, report: dict) -> list[dict]:
    """The agent's questions on a draft: what only the person can settle."""
    text = ((PROMPTS / "questions.md").read_text().replace("{schema}", adapters.SCHEMA.read_text().strip())
            .replace("{research}", _research_text(st)).replace("{answers}", _answers_text(st))
            .replace("{shape}", adapters.shape(files)).replace("{adapter}", adapter.strip())
            .replace("{report}", json.dumps(adapter_builder.problems(report), indent=1)))
    model = models()["questions"]
    out = gateway.job("onboarding.questions", {"v": 1, "model": model, "task": text},
                      lambda: gateway.json_call("You help a person connect a data source.", text, QUESTIONS_SCHEMA,
                                                max_tokens=16000, effort="medium", model=model))
    return [{**q, "answer": None} for q in out.get("questions") or []]


# ---------------------------------------------------------------- 4 test load and 5 approve

def test(source: str, st: dict | None = None) -> dict:
    """Run the latest draft on the sample, code only."""
    st = st or need(source)
    if not st["mapping"]["drafts"]:
        raise ValueError("there is no draft to test")
    d = st["mapping"]["drafts"][-1]
    files = adapters.pull_files(source, st["sample"]["pull"])
    _, rep = adapters.run(d["adapter"], files, source, adapters.last_mapped(source))
    st["test"] = {"at": adapters.now(), "draft": len(st["mapping"]["drafts"]), "pull": st["sample"]["pull"],
                  "report": rep}
    return save(st)


def approve(source: str, by: str) -> dict:
    """The latest draft becomes the source's adapter in use, approved by the person, and its load is kept, so the
    estate takes it from the next build."""
    st = need(source)
    if not st["test"]:
        raise ValueError("run the test load first")
    d = st["mapping"]["drafts"][-1]
    stamp = adapters.now()
    name = adapters.save_adapter(source, d["adapter"], stamp)
    adapters.decide(source, name, "approved", by)
    files = adapters.pull_files(source, st["sample"]["pull"])
    mapped, rep = adapters.run(d["adapter"], files, source, adapters.last_mapped(source))
    rep = {"source": source, "pull": st["sample"]["pull"], "adapter": name, "new_adapter": True,
           "drafts": len(st["mapping"]["drafts"]), "revised_because": None, "onboarding": st["stamp"],
           **{k: v for k, v in rep.items() if k != "source"}}
    rep["kept_in"] = adapters.save_load(source, mapped, rep, d["adapter"], stamp)
    st["approved"] = {"adapter": name, "by": by, "at": stamp, "load": rep["kept_in"], "ok": rep["ok"]}
    st["step"] = "done"
    return save(st)
