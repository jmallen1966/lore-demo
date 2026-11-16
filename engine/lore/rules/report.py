"""EXTRACTION.md: the proposed rule set, readable, with its evidence and how it scored."""
from __future__ import annotations

from .. import config

KIND = {"guidance": "Guidance", "guardrail": "Guardrail"}
BAR = {"stated_as_rule": "stated as a rule", "seen_in_two_or_more_incidents": "seen in two or more incidents"}


def _steps(att: list[dict]) -> str:
    if not att:
        return "every incident"
    return "; ".join(f"runbook step {a['step']}" if a.get("step") else f"new step: {a['new_step']}" for a in att)


def _check(c: dict | None) -> str:
    if not c:
        return ""
    return f"block `{c['action']}` on `{c['target']}`" + (f", {c['when']}" if c.get("when") else "")


def render(state: dict, sc: dict | None) -> str:
    L = ["# Extraction: the proposed rule set", "",
         "**Synthetic data.** Built by the extractor (DESIGN.md, increment 1), replaying the working-set incidents "
         "one at a time in date order. Every rule is **proposed**: nothing is in force until a person approves it.", "",
         f"- Incidents replayed: {len(state['incidents'])} ({', '.join(state['incidents'])})",
         f"- Model: `{state.get('model', config.extractor_model())}`, built {state.get('built_at', '')}",
         f"- Proposed rules: {len(state['rules'])}; open observations: "
         f"{sum(1 for o in state['observations'] if not o.get('promoted_to'))}; dismissed as noise: {state['noise']['count']}",
         f"- Evidence quotes dropped because they were not word for word in the record: {state['dropped_evidence']}", ""]
    if sc:
        L += ["## Score against the answer key", "",
              "The answer key is the five planted items in `seed/incidents.yaml`; the extractor never saw it.", "",
              f"- Found as rules: **{sc['found']} of {sc['key_total']}**; found as observations (seen once, held "
              f"back from being rules): {sc['as_observation']}; missed: {sc['key_total'] - sc['found'] - sc['as_observation']}",
              f"- \"When it applies\" right: {sc['applies_correct']} of {sc['found']} found",
              f"- \"Why\" right (or correctly left empty): {sc['why_ok']} of {sc['found']} found",
              f"- Rules not on the key: {sc['extra']['genuine_practice']} genuine practice, "
              f"{sc['extra']['runbook_restatement']} restating the runbook, {sc['extra']['unsupported']} unsupported", "",
              "| Key | The team's rule | Matched | Applies | Why | Comment |", "| --- | --- | --- | --- | --- | --- |"]
        key = {k["key_id"]: k for k in sc["key"]}
        for k in sorted(sc["result"]["key_items"], key=lambda x: x["key_id"]):
            matched = ", ".join(k["matched_rules"]) or (f"observation {k['matched_observation']}"
                                                         if k["matched_observation"] else "**missed**")
            L.append(f"| {k['key_id']} | {key[k['key_id']]['rule']} | {matched} | "
                     f"{'yes' if k['applies_correct'] else 'no'} | {k['why'].replace('_', ' ')} | {k['comment']} |")
        if sc["result"]["extra_rules"]:
            L += ["", "Rules not on the key:", ""]
            for e in sc["result"]["extra_rules"]:
                L.append(f"- **{e['rule_id']}**: {e['verdict'].replace('_', ' ')}. {e['comment']}")
        L.append("")
    L += ["## Proposed rules", ""]
    for r in state["rules"]:
        L += [f"### {r['id']}: {r['rule']}", "",
              "| Field | |", "| --- | --- |",
              f"| Kind | {KIND.get(r['kind'], r['kind'])} |",
              f"| When it applies | {r['when_applies']} |",
              f"| When it doesn't | {r['when_not']} |",
              f"| Why | {r['why'] or '*none given in the record*'} |",
              f"| Attaches to | {_steps(r['attaches_to'])} |"]
        if r["kind"] == "guardrail":
            L.append(f"| Draft check | {_check(r['draft_check']) or '*none drafted*'} |")
        L += [f"| Bar passed | {BAR.get(r['bar'], r['bar'])}: {r['bar_detail']} |",
              f"| Seen in | {', '.join(r['incidents'])} |", "", "Evidence:", ""]
        for e in r["evidence"]:
            at = f" {e['at']}" if e["at"] else ""
            L.append(f"- {e['incident']}{at}, {e['source']}: \"{e['quote']}\"")
        L += ["", "History: " + "; ".join(f"{h['incident']} {h['change']}" for h in r["history"]), ""]
    L += ["## Observations (not yet rules)", ""]
    for o in state["observations"]:
        status = f" Promoted to {o['promoted_to']}." if o.get("promoted_to") else ""
        L.append(f"- **{o['id']}** ({', '.join(o['incidents'])}): {o['text']} *Not a rule yet: {o['why_not_a_rule']}*{status}")
    L += ["", "## Incident by incident", "", "| Incident | New rules | Updated | Promoted | Contradicted | Observations | Noise | Quotes dropped |",
          "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for s in state["log"]:
        L.append(f"| {s['incident']} | {', '.join(s['new_rules']) or '-'} | {', '.join(s['updated']) or '-'} | "
                 f"{', '.join(s['promoted']) or '-'} | {', '.join(s['contradicted']) or '-'} | "
                 f"{', '.join(s['observations']) or '-'} | {s['noise']} | {s['dropped_evidence']} |")
    L += ["", "Examples of what was dismissed as noise:", ""] + [f"- {x}" for x in state["noise"]["examples"][:12]]
    return "\n".join(L) + "\n"
