"""The expert interview (DESIGN.md, "The expert interview"): step 4, Ask the experts. An AI interviewer, Lore's first
agent, talks with an expert who has handled incidents of one type. It has read the type's brief, gate list, runbook
and audit (whose open questions are its agenda), guides the expert one question at a time, shows an artefact when
asked, proposes changes the answers call for, and saves a change only once the expert confirms it.

The life cycle (lifecycle.py): starting an interview moves the newest build's guardrails and playbook to In review.
Every confirmed change is a new build, named by time like every other, holding the changed part and the parts it did
not touch as they were, labelled In review. At the end the expert approves, and Lore, in code, marks every guardrail
entry `approved` in a last build and labels its guardrails and playbook Approved; or the interview pauses, stays In
review, and resumes later from where it stopped.

Each interview is kept in the type's folder, `interviews/interview-<time>.json`: the expert, the build it started
from, the conversation, the changes saved, and its state (open, paused or approved).
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

from .. import config
from ..observability import telemetry
from ..storage import lake
from . import gates, gateway, incident_types, lifecycle, procedure, summarize, virtual_runbook

PROMPT = Path(__file__).resolve().parents[1] / "prompts" / "interview" / "interview.md"
FOLDER = "interviews/"
ARTEFACT = {"guardrails": "gates", "playbook": "procedure"}       # the names the interviewer uses, and the parts'
SHOWN = ("brief", "guardrails", "playbook", "audit", "full")
MAX_STEPS = 8                                                       # tool rounds in one turn, at most

TOOLS = [
    {"name": "show_artefact", "description": (
        "Show the expert one artefact beside the conversation, at the entry being talked about when `identifier` is "
        "given (a step's or a guardrail's identifier, or a short phrase copied from the artefact)."),
     "input_schema": {"type": "object", "properties": {"artefact": {"type": "string", "enum": list(SHOWN)},
                                                       "identifier": {"type": "string"}},
                      "required": ["artefact"]}},
    {"name": "propose_change", "description": (
        "Propose a change to the guardrails (the gate list) or the playbook (the runbook), for the expert to confirm. "
        "`now` is the exact text as it stands (copied from the artefact); `proposed` is what replaces it. To add, "
        "quote the line the addition follows as `now`, and give that line followed by the addition as `proposed`."),
     "input_schema": {"type": "object", "properties": {
         "artefact": {"type": "string", "enum": list(ARTEFACT)}, "identifier": {"type": "string"},
         "now": {"type": "string"}, "proposed": {"type": "string"}, "reason": {"type": "string"}},
         "required": ["artefact", "identifier", "now", "proposed", "reason"]}},
    {"name": "save_change", "description": "Save a change the expert has confirmed, in their own words. The same fields "
                                           "as the proposal.",
     "input_schema": {"type": "object", "properties": {
         "artefact": {"type": "string", "enum": list(ARTEFACT)}, "identifier": {"type": "string"},
         "now": {"type": "string"}, "proposed": {"type": "string"}, "reason": {"type": "string"}},
         "required": ["artefact", "identifier", "now", "proposed", "reason"]}},
    {"name": "finish", "description": "End the interview: approved only when the expert has said in their own words that "
                                      "they approve the gate list and the runbook as they stand; otherwise it pauses.",
     "input_schema": {"type": "object", "properties": {"approved": {"type": "boolean"}, "summary": {"type": "string"}},
                      "required": ["approved", "summary"]}},
]


def model() -> str:
    """Sonnet by default, the user's choice: a conversation needs quick turns, and a turn is one call among many.
    LORE_INTERVIEW_MODEL overrides it."""
    return config.env("LORE_INTERVIEW_MODEL", "claude-sonnet-5-5")


def prompt() -> str:
    """The prompt, with the rules every artefact keeps (prompts/rules.md) at its top."""
    return (PROMPT.parents[1] / "rules.md").read_text() + PROMPT.read_text()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _key(gid: str, sid: str) -> str:
    return incident_types.key(gid, f"{FOLDER}{sid}.json")


def sessions(gid: str) -> list[str]:
    """The type's interviews by name, newest first."""
    try:
        pfx = incident_types.key(gid, FOLDER)
    except ValueError:
        return []
    return sorted((k[len(pfx):-5] for k in lake.keys(pfx) if k.endswith(".json")), reverse=True)


def load(gid: str, sid: str) -> dict | None:
    body = lake.get(_key(gid, sid))
    return json.loads(body) if body else None


def _save(gid: str, s: dict) -> None:
    lake.put(_key(gid, s["id"]), json.dumps(s, indent=1) + "\n")


def current(gid: str) -> dict | None:
    """The interview to resume: the newest one still open or paused."""
    for sid in sessions(gid):
        s = load(gid, sid)
        if s and s["state"] in ("open", "paused"):
            return s
    return None


def _inputs(gid: str, build: str, s: dict) -> str:
    b = virtual_runbook.load(gid, build) or {}
    done = "\n".join(f"- {c['artefact']} `{c['identifier']}`: {c['reason']}" for c in s["changes"]) or "None yet."
    return (prompt() + "\n\nTHE BRIEF:\n" + (b.get("brief") or {}).get("brief", "")
            + "\n\nTHE GATE LIST:\n" + (b.get("gates") or {}).get("gates", "")
            + "\nTHE RUNBOOK:\n" + (b.get("procedure") or {}).get("procedure", "")
            + "\nTHE AUDIT:\n" + (b.get("audit") or {}).get("audit", "")
            + f"\nTHE EXPERT: {s['expert']['name']}, {s['expert']['role']}."
            + "\n\nTHE CHANGES CONFIRMED SO FAR:\n" + done)


def start(gid: str, name: str, role: str) -> dict:
    """Start an interview with an expert on the type's newest build: its guardrails and playbook go In review, and
    the interviewer opens."""
    if not name.strip() or not role.strip():
        raise ValueError("the expert gives their name and role")
    if current(gid):
        raise ValueError("an interview is already open for this type; resume it")
    builds = virtual_runbook.names(gid)
    if not builds:
        raise ValueError("this type has no playbook yet; capture it first")
    sid = f"interview-{summarize.stamp_now()}"
    s = {"id": sid, "group": gid, "expert": {"name": name.strip(), "role": role.strip()}, "from": builds[0],
         "build": builds[0], "state": "open", "messages": [], "changes": [], "events": [], "started_at": _now()}
    for art in lifecycle.ARTEFACTS:
        lifecycle.record(gid, builds[0], art, "in_review", by=s["expert"]["name"], why=f"expert interview {sid}")
    return turn(gid, s, "Please begin the interview.")


def say(gid: str, sid: str, text: str) -> dict:
    """The expert's next message, and the interviewer's reply."""
    s = load(gid, sid)
    if s is None:
        raise ValueError(f"no interview {sid}")
    if s["state"] == "approved":
        raise ValueError("this interview has ended")
    s["state"] = "open"
    return turn(gid, s, text)


def pause(gid: str, sid: str) -> dict:
    s = load(gid, sid)
    if s is None:
        raise ValueError(f"no interview {sid}")
    if s["state"] == "open":
        s["state"] = "paused"
        _save(gid, s)
    return s


def turn(gid: str, s: dict, text: str) -> dict:
    """One turn: the expert's words, then the interviewer, using its tools until it answers in words."""
    from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage, messages_to_dict
    shown: list[dict] = []
    with telemetry.span("lore.run interview-turn", **{"lore.run": "interview-turn", "lore.group": gid,
                                                      "lore.interview": s["id"]}):
        history = messages_from(s) + [HumanMessage(text)]
        for _ in range(MAX_STEPS):
            system = _inputs(gid, s["build"], s)   # read again each round: a saved change changes it
            head = SystemMessage([{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}])
            reply = gateway.converse([head] + history, model(), TOOLS)
            history.append(reply)
            if not reply.tool_calls:
                break
            for call in reply.tool_calls:
                with telemetry.span(f"lore.tool {call['name']}", **{"lore.tool": call["name"]}):
                    result = _tool(gid, s, call["name"], call.get("args") or {}, shown)
                history.append(ToolMessage(result, tool_call_id=call["id"]))
        s["messages"] = messages_to_dict(history)
        s["events"] = s.get("events", []) + shown
        focus, s["pending"] = _focus(shown)      # a proposal is answered by the next turn; it stays only if made again
        if focus:
            s["focus"] = focus                    # the document stays where it was until the talk moves it
        s["updated_at"] = _now()
        _save(gid, s)
    return {**view(s), "shown": shown}


def _focus(events: list[dict]) -> tuple[dict | None, dict | None]:
    """What the document pane shows after these events: the artefact last talked about (which build, which part, the
    entry, and the text just saved, to mark), and the change proposed and not yet answered, if any."""
    focus, pending = None, None
    for e in events:
        if "show" in e:
            focus = {"build": e["build"], "part": e["show"], "identifier": e.get("identifier")}
        elif "proposal" in e:
            p = e["proposal"]
            pending = p
            focus = {"build": e.get("build"), "part": p["artefact"], "identifier": p.get("identifier")}
        elif "saved" in e:
            pending = None
            focus = {"build": e["saved"], "part": e["artefact"], "identifier": e.get("identifier"),
                     "mark": e.get("proposed")}
        elif "approved" in e:
            pending = None
            focus = {"build": e["approved"], "part": "full"}
    return focus, pending


def messages_from(s: dict) -> list:
    from langchain_core.messages import messages_from_dict
    return messages_from_dict(s["messages"])


def _tool(gid: str, s: dict, name: str, args: dict, shown: list) -> str:
    try:
        if name == "show_artefact":
            art = args.get("artefact")
            if art not in SHOWN:
                return f"error: no artefact {art}"
            shown.append({"show": art, "build": s["build"], "identifier": args.get("identifier")})
            return f"shown: {art}"
        if name in ("propose_change", "save_change"):
            text = _text_of(gid, s, args)
            if text.count(args["now"]) != 1:
                return ("error: the wording now must be copied exactly from the artefact, and occur in it once; "
                        "quote more of it")
            if name == "propose_change":
                shown.append({"proposal": {k: args.get(k) for k in ("artefact", "identifier", "now", "proposed", "reason")},
                              "build": s["build"]})
                return "proposed: now ask the expert to confirm or correct it"
            build = _new_build(gid, s, {ARTEFACT[args["artefact"]]: text.replace(args["now"], args["proposed"], 1)},
                               f"expert interview {s['id']}: {args['reason']}"[:300])
            s["changes"].append({**{k: args.get(k) for k in ("artefact", "identifier", "now", "proposed", "reason")},
                                 "build": build, "at": _now()})
            s["build"] = build
            shown.append({"saved": build, "artefact": args["artefact"], "identifier": args["identifier"],
                          "proposed": args["proposed"]})
            return f"saved as {build}"
        if name == "finish":
            if args.get("approved"):
                build = approve(gid, s)
                shown.append({"approved": build})
                return f"approved: {build}"
            s["state"] = "paused"
            shown.append({"paused": True})
            return "paused: the guardrails and the playbook stay In review"
        return f"error: no tool {name}"
    except (KeyError, ValueError) as e:
        return f"error: {e}"


def _text_of(gid: str, s: dict, args: dict) -> str:
    """The text of the artefact a change is to, as it stands in the interview's current build."""
    if args.get("artefact") not in ARTEFACT:
        raise ValueError("the artefact is the guardrails or the playbook")
    part = ARTEFACT[args["artefact"]]
    b = virtual_runbook.load(gid, s["build"]) or {}
    return (b.get(part) or {}).get(part, "")


def _new_build(gid: str, s: dict, texts: dict[str, str], why: str) -> str:
    """A new build from the interview's current one, with these parts' texts changed and the rest as they were;
    its guardrails and playbook are In review."""
    group = incident_types.saved(gid)
    prev = virtual_runbook.load(gid, s["build"])
    stamp, name = virtual_runbook._new_name(gid)
    parts = {p: dict(prev[p]) for p in virtual_runbook.PARTS}
    for part, text in texts.items():
        rec = {**parts[part], "id": f"{part}-{stamp}", "made_at": _now(), "made_by": why}
        if part == "gates":
            rec["gates"] = text
            rec["parsed"], rec["error"] = gates.parse(text)
        else:
            rec["procedure"] = text
            rec["check"] = procedure.check(text, prev["brief"]["incidents"])
        parts[part] = rec
    folder = virtual_runbook._folder(gid, name)
    lake.put(folder + "brief.json", json.dumps(prev["brief"], indent=1) + "\n")
    for p in virtual_runbook.PARTS:
        lake.put(folder + f"{p}.json", json.dumps(parts[p], indent=1) + "\n")
    lake.put(folder + "virtual-runbook.md", virtual_runbook.assemble(group, prev["brief"], parts, name))
    for art in lifecycle.ARTEFACTS:
        lifecycle.record(gid, name, art, "in_review", by=s["expert"]["name"], why=why)
    return name


def approve(gid: str, s: dict) -> str:
    """The expert approves: a last build whose every guardrail entry is marked approved (in code, never by the
    model), and its guardrails and playbook labelled Approved, by the expert."""
    b = virtual_runbook.load(gid, s["build"]) or {}
    text = (b.get("gates") or {}).get("gates", "")
    marked = re.sub(r"(approval_state:\s*)candidate\b", r"\1approved", text)
    build = _new_build(gid, s, {"gates": marked}, f"expert interview {s['id']}: approved") if marked != text else s["build"]
    for art in lifecycle.ARTEFACTS:
        lifecycle.record(gid, build, art, "approved", by=s["expert"]["name"], why=f"expert interview {s['id']}")
    s["build"] = build
    s["state"] = "approved"
    s["approved_at"] = _now()
    return build


def view(s: dict) -> dict:
    """The interview as the page shows it: the conversation in words (the interviewer's tool use left out), the
    changes saved, the build it is on, and its state."""
    from langchain_core.messages import messages_from_dict
    lines = []
    for m in messages_from_dict(s["messages"]):
        if m.type == "human" and m.content != "Please begin the interview.":
            lines.append({"who": "expert", "text": m.content if isinstance(m.content, str) else str(m.content)})
        elif m.type == "ai":
            text = gateway._text(m).strip()
            if text:
                lines.append({"who": "interviewer", "text": text})
    return {"id": s["id"], "group": s["group"], "expert": s["expert"], "from": s["from"], "build": s["build"],
            "state": s["state"], "changes": s["changes"], "conversation": lines, "events": s.get("events", []),
            "focus": s["focus"] if "focus" in s else _focus(s.get("events", []))[0],
            "pending": s["pending"] if "pending" in s else _focus(s.get("events", []))[1]}
