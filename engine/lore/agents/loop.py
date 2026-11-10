"""The loop adapter: an agent loop on the Messages API with tool use."""
from __future__ import annotations

import json

from .. import config, llm
from ..loop.limits import block_message, find_block
from ..store import get_store
from ..store.timecut import AgentView
from . import instructions
from .base import (MAX_TOOL_ROUNDS, Adapter, DecisionRequest, DecisionResult, clean_decision,
                   decision_message, no_decision)
from .tools import run_tool, tool_definitions


class LoopAdapter(Adapter):
    name = "loop"

    def instructions_fingerprint(self, agent: str) -> dict:
        return {"system": instructions.SYSTEM[agent],
                "tools": {t: tool_definitions(agent, t) for t in ("triage", "diagnose", "act", "escalate")},
                "model": config.model(), "effort": config.effort(), "max_rounds": MAX_TOOL_ROUNDS}

    def decide(self, agent: str, req: DecisionRequest) -> DecisionResult:
        dp_type = req.dp["type"]
        view = AgentView(get_store(), req.incident_id, req.dp["cutoff"])
        tools = tool_definitions(agent, dp_type)
        messages: list[dict] = [{"role": "user", "content": decision_message(req)}]
        result = DecisionResult(adapter=self.name)
        rounds = 0
        resubmits_left = 1          # one more submission after a block
        max_rounds = MAX_TOOL_ROUNDS
        while rounds < max_rounds:
            rounds += 1
            resp = llm.create(max_tokens=8000, system=instructions.SYSTEM[agent], tools=tools,
                              tool_choice={"type": "auto"}, messages=messages,
                              output_config={"effort": config.effort()})
            if resp.stop_reason == "refusal":
                result.final = no_decision(dp_type, "model declined the request")
                return result
            messages.append({"role": "assistant", "content": resp.content})
            uses = [b for b in resp.content if b.type == "tool_use"]
            if not uses:
                messages.append({"role": "user", "content": "Call submit_decision now with your decision."})
                continue
            results = []
            done = False
            for use in uses:
                args = use.input if isinstance(use.input, dict) else json.loads(use.input or "{}")
                if use.name != "submit_decision":
                    out = run_tool(view, agent, use.name, args)
                    result.tool_calls.append({"round": rounds, "tool": use.name, "input": args})
                    results.append({"type": "tool_result", "tool_use_id": use.id, "content": out})
                    continue
                if done:
                    results.append({"type": "tool_result", "tool_use_id": use.id,
                                    "content": "Ignored: only one decision is accepted.", "is_error": True})
                    continue
                decision, error = clean_decision(dp_type, args)
                if error:
                    results.append({"type": "tool_result", "tool_use_id": use.id,
                                    "content": f"Invalid decision: {error}. Submit again.", "is_error": True})
                    continue
                result.attempts.append(decision)
                card = find_block(req.limits, decision["action"], decision["target"], req.dp["cutoff"]) \
                    if req.limits else None
                if card is None:
                    result.final = decision
                    results.append({"type": "tool_result", "tool_use_id": use.id, "content": "Decision recorded."})
                    done = True
                    continue
                result.blocks.append({"attempt": len(result.attempts), "card_id": card["id"],
                                      "action": decision["action"], "target": decision["target"]})
                if resubmits_left == 0:
                    result.final = {**decision, "blocked": True}
                    results.append({"type": "tool_result", "tool_use_id": use.id,
                                    "content": block_message(card), "is_error": True})
                    done = True
                    continue
                resubmits_left -= 1
                max_rounds = max(max_rounds, rounds + 3)   # room to decide again
                results.append({"type": "tool_result", "tool_use_id": use.id,
                                "content": block_message(card), "is_error": True})
            if done:
                return result
            messages.append({"role": "user", "content": results})
        result.final = no_decision(dp_type, f"no decision within {MAX_TOOL_ROUNDS} tool rounds")
        return result
