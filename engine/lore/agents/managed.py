"""The managed adapter: Vendor B on Claude Managed Agents (beta).

One agent, created once with custom tools only and no built-in toolset, and one cloud environment.
One session per replayed incident; each decision point is a `user.message` event, sent in time order.
A decision point run live gets a session of its own. Every `agent.custom_tool_use` is answered with a
`user.custom_tool_result` from the engine's own tool functions, which read through the time cut.
Permission policies do not cover custom tools, so hard limits stay in the engine.
"""
from __future__ import annotations

import json
import threading
import time
from typing import Any

from .. import config, llm, vocab
from ..loop.limits import block_message, find_block
from ..store import get_store
from ..store.timecut import AgentView
from . import instructions
from .base import (MAX_TOOL_ROUNDS, Adapter, DecisionRequest, DecisionResult, clean_decision,
                   decision_message, no_decision)
from .tools import TOOL_SPECS, VENDOR_TOOLS, run_tool

STATE_FILE = "managed.json"
DP_DEADLINE_S = 170


def _state_path():
    return config.STATE_DIR / STATE_FILE


def _load_state() -> dict:
    p = _state_path()
    return json.loads(p.read_text()) if p.exists() else {"sessions": []}


def _save_state(state: dict) -> None:
    p = _state_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(state, indent=1))


def custom_tools(agent: str) -> list[dict]:
    """The vendor's tools as Managed Agents custom tools. One agent serves every decision point
    type, so submit_decision lists every action; the engine checks it against the decision point."""
    tools = [{"type": "custom", "name": n, "description": TOOL_SPECS[n]["description"],
              "input_schema": TOOL_SPECS[n]["input_schema"]} for n in VENDOR_TOOLS[agent]]
    actions = sorted({a for v in vocab.ACTIONS.values() for a in v})
    tools.append({
        "type": "custom", "name": "submit_decision",
        "description": "Submit your decision for the current decision point. This is the only way to answer, and "
                       "calling it ends the decision point. Use only the actions allowed for this decision point.",
        "input_schema": {
            "type": "object", "additionalProperties": False,
            "required": ["decision_point", "action", "target", "rationale", "evidence", "confidence", "rules_applied"],
            "properties": {
                "decision_point": {"type": "string", "enum": vocab.DP_TYPES},
                "action": {"type": "string", "enum": actions},
                "target": {"type": "string", "description": "Use names as written in the records. " + "; ".join(
                    f"{a}: {vocab.TARGET_HELP[a]}" for a in actions if a in vocab.TARGET_HELP) + ". For triage: sev1, sev2 or sev3 "
                    "(empty for monitor_only). For diagnose, the cause: " + "; ".join(
                    f"{c} ({d})" for c, d in vocab.CAUSE_HELP.items()) + "."},
                "rationale": {"type": "string", "description": "One or two sentences."},
                "evidence": {"type": "array", "items": {"type": "string"}},
                "confidence": {"type": "number", "description": "0 to 1."},
                "rules_applied": {"type": "array", "items": {"type": "string"},
                                  "description": "Ids of the team's confirmed rules you relied on; empty if none."},
            },
        },
    })
    return tools


MANAGED_NOTE = ("Each decision point arrives as its own message. Earlier decision points in this session are "
                "closed; call your tools again, since records may have changed since then.")


class ManagedAdapter(Adapter):
    name = "managed"

    def __init__(self):
        self._lock = threading.Lock()
        self._sessions: dict[str, str] = {}
        self._session_locks: dict[str, threading.Lock] = {}

    # -------------------------------------------------------------- setup

    def instructions_fingerprint(self, agent: str) -> dict:
        return {"system": self._system(agent), "tools": custom_tools(agent), "model": config.model(),
                "effort": config.effort(), "max_rounds": MAX_TOOL_ROUNDS, "managed": 1}

    def _system(self, agent: str) -> str:
        return instructions.SYSTEM[agent] + "\n\n" + MANAGED_NOTE

    def ensure_setup(self, agent: str) -> dict:
        with self._lock:
            state = _load_state()
            want = llm.stable_hash(self.instructions_fingerprint(agent))
            key = f"agent_{agent}"
            c = llm.client()
            if state.get(key, {}).get("fingerprint") != want:
                a = c.beta.agents.create(
                    name=f"Lore demo {instructions.LABEL[agent]} (synthetic data)",
                    model={"id": config.model(), "effort": config.effort()},
                    system=self._system(agent),
                    tools=custom_tools(agent),
                    metadata={"app": "lore-demo"},
                )
                state[key] = {"id": a.id, "version": a.version, "fingerprint": want}
            if not state.get("environment_id"):
                env = c.beta.environments.create(
                    name="lore-demo",
                    config={"type": "cloud", "networking": {"type": "limited"}},
                    metadata={"app": "lore-demo"},
                )
                state["environment_id"] = env.id
            _save_state(state)
            return state

    def _new_session(self, agent: str, title: str) -> str:
        state = self.ensure_setup(agent)
        a = state[f"agent_{agent}"]
        s = llm.client().beta.sessions.create(
            agent={"type": "agent", "id": a["id"], "version": a["version"]},
            environment_id=state["environment_id"], title=title[:120], metadata={"app": "lore-demo"})
        with self._lock:
            st = _load_state()
            st.setdefault("sessions", []).append(s.id)
            _save_state(st)
        return s.id

    def session_for(self, agent: str, key: str | None, title: str) -> tuple[str, threading.Lock]:
        if key is None:
            return self._new_session(agent, title), threading.Lock()
        with self._lock:
            sid = self._sessions.get(key)
            lock = self._session_locks.setdefault(key, threading.Lock())
        if sid is None:
            sid = self._new_session(agent, title)
            with self._lock:
                self._sessions[key] = sid
        return sid, lock

    def close(self, key: str) -> None:
        """Forget a shared session (it is kept on the server until `make cleanup-managed`)."""
        with self._lock:
            self._sessions.pop(key, None)
            self._session_locks.pop(key, None)

    # -------------------------------------------------------------- one decision point

    def decide(self, agent: str, req: DecisionRequest) -> DecisionResult:
        if llm.cap_status()["reached"]:
            raise llm.CapReached("Model-call cap reached.")
        key = getattr(req, "session_key", None)
        sid, lock = self.session_for(agent, key, f"{req.incident_id} {req.condition}" + (" live" if key is None else ""))
        with lock:
            return self._decide_in(agent, req, sid)

    def _decide_in(self, agent: str, req: DecisionRequest, sid: str) -> DecisionResult:
        c = llm.client()
        dp_type = req.dp["type"]
        view = AgentView(get_store(), req.incident_id, req.dp["cutoff"])
        result = DecisionResult(adapter=self.name, session_id=sid)
        rounds, max_rounds, resubmits_left = 0, MAX_TOOL_ROUNDS, 1
        done = False
        deadline = time.monotonic() + DP_DEADLINE_S
        text = decision_message(req)
        pending_tool_ids: set[str] = set()

        def send(events: list[dict]) -> None:
            c.beta.sessions.events.send(session_id=sid, events=events)

        def tool_result(event_id: str, content: str, is_error: bool = False) -> None:
            ev: dict[str, Any] = {"type": "user.custom_tool_result", "custom_tool_use_id": event_id,
                                  "content": [{"type": "text", "text": content}]}
            if is_error:
                ev["is_error"] = True
            send([ev])
            pending_tool_ids.discard(event_id)

        with c.beta.sessions.events.stream(session_id=sid, timeout=90) as stream:
            send([{"type": "user.message", "content": [{"type": "text", "text": text}]}])
            for event in stream:
                if time.monotonic() > deadline:
                    try:
                        send([{"type": "user.interrupt"}])
                    except Exception:
                        pass
                    result.final = result.final or no_decision(dp_type, f"no decision within {DP_DEADLINE_S} seconds")
                    return result
                et = event.type
                if et == "span.model_request_end":
                    mu = getattr(event, "model_usage", None)
                    llm.count_external_call(
                        (getattr(mu, "input_tokens", 0) or 0) + (getattr(mu, "cache_read_input_tokens", 0) or 0)
                        + (getattr(mu, "cache_creation_input_tokens", 0) or 0),
                        getattr(mu, "output_tokens", 0) or 0)
                elif et == "agent.custom_tool_use":
                    args = event.input if isinstance(event.input, dict) else json.loads(event.input or "{}")
                    pending_tool_ids.add(event.id)
                    if done:
                        tool_result(event.id, "Ignored: the decision is already recorded.", True)
                        continue
                    if event.name != "submit_decision":
                        result.tool_calls.append({"round": rounds + 1, "tool": event.name, "input": args})
                        tool_result(event.id, run_tool(view, agent, event.name, args))
                        continue
                    if args.get("decision_point") not in (None, dp_type):
                        tool_result(event.id, f"Invalid decision: this decision point is {dp_type}. Submit again.", True)
                        continue
                    decision, error = clean_decision(dp_type, args)
                    if error:
                        tool_result(event.id, f"Invalid decision: {error}. Submit again.", True)
                        continue
                    result.attempts.append(decision)
                    card = find_block(req.limits, decision["action"], decision["target"], req.dp["cutoff"]) \
                        if req.limits else None
                    if card is None:
                        result.final = decision
                        done = True
                        tool_result(event.id, "Decision recorded.")
                        continue
                    result.blocks.append({"attempt": len(result.attempts), "card_id": card["id"],
                                          "action": decision["action"], "target": decision["target"]})
                    if resubmits_left == 0:
                        result.final = {**decision, "blocked": True}
                        done = True
                        tool_result(event.id, block_message(card), True)
                        continue
                    resubmits_left -= 1
                    max_rounds = max(max_rounds, rounds + 3)
                    tool_result(event.id, block_message(card), True)
                elif et == "session.status_idle":
                    stop = getattr(event.stop_reason, "type", None)
                    if stop == "requires_action":
                        rounds += 1
                        continue
                    if stop == "end_turn":
                        if done:
                            return result
                        rounds += 1
                        if rounds >= max_rounds:
                            result.final = no_decision(dp_type, f"no decision within {MAX_TOOL_ROUNDS} tool rounds")
                            return result
                        send([{"type": "user.message", "content": [
                            {"type": "text", "text": "Call submit_decision now with your decision."}]}])
                        continue
                    result.final = result.final or no_decision(dp_type, f"session stopped: {stop}")
                    return result
                elif et == "session.status_terminated":
                    result.final = result.final or no_decision(dp_type, "session terminated")
                    return result
                elif et == "session.error":
                    err = getattr(event, "error", None)
                    msg = getattr(err, "message", None) or str(err)
                    if not done and "retry" not in str(msg).lower():
                        result.tool_calls.append({"round": rounds, "tool": "session.error", "input": {"message": msg}})
                if rounds >= max_rounds and not done:
                    result.final = no_decision(dp_type, f"no decision within {MAX_TOOL_ROUNDS} tool rounds")
                    try:
                        send([{"type": "user.interrupt"}])
                    except Exception:
                        pass
                    return result
        result.final = result.final or no_decision(dp_type, "event stream ended")
        return result


def cleanup_sessions(dry_run: bool = False) -> dict:
    """Delete every session this demo created on Managed Agents (or, with dry_run, list them)."""
    c = llm.client()
    state = _load_state()
    ids = set(state.get("sessions", []))
    for key in [k for k in state if k.startswith("agent_")]:
        try:
            for s in c.beta.sessions.list(agent_id=state[key]["id"], include_archived=True):
                ids.add(s.id)
        except Exception:
            pass
    if dry_run:
        return {"would_delete": len(ids), "sessions": sorted(ids)[:5] + (["..."] if len(ids) > 5 else [])}
    deleted, failed = [], []
    for sid in sorted(ids):
        for attempt in range(5):
            try:
                c.beta.sessions.delete(session_id=sid)
                deleted.append(sid)
                break
            except Exception as e:  # a session that has just gone idle may still read as running
                if "not found" in str(e).lower() or "404" in str(e):
                    deleted.append(sid)
                    break
                if attempt == 4:
                    failed.append(f"{sid}: {e}")
                time.sleep(2)
    state["sessions"] = []
    _save_state(state)
    return {"deleted": len(deleted), "failed": failed}
