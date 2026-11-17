"""The virtual runbook (DESIGN.md, "The virtual runbook").

One per runbook, built from the combined walks of every incident that used it: the same shape as a walk,
consolidated and genericized, with branches where practice diverges, guardrail candidates, a count and
the incidents behind every line, a built-from header and a build history.

Code gathers, counts, labels, places and checks. The model (one call per runbook step and one for the steps
the runbook does not have, in parallel) only groups incidents into branches, names the states, words the
generic lines, clusters the new steps and words the guardrail candidates.
"""
from __future__ import annotations

import hashlib
import json
import re
import statistics
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from .. import config, llm
from . import walk

FORMAT = 2   # 2: three passes combined, and the judge's marks
PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts" / "virtual"
PROMPT_NAMES = ("common", "step", "new_steps", "judge")

AS_WRITTEN = {"followed", "followed_with_condition", "followed_late"}
NOT_NEEDED = {"checked_not_needed", "not_applicable"}
STATE_START = re.compile(r"(when|while|until|during|if|always)\b", re.I)


PASSES = 3   # the package is assessed three times and the passes combined by code


def model() -> str:
    """The model for the three passes (DESIGN.md, "Which model does what")."""
    return config.env("LORE_VIRTUAL_MODEL", "claude-sonnet-5-5")


def judge_model() -> str:
    """The runbook judge: reviews and marks, once per build."""
    return config.env("LORE_VIRTUAL_JUDGE_MODEL", "claude-opus-5-5")


def prompt_text(name: str) -> str:
    return (PROMPTS_DIR / f"{name}.md").read_text()


def prompt_hashes() -> dict[str, str]:
    return {n: hashlib.sha256(prompt_text(n).encode()).hexdigest()[:8] for n in PROMPT_NAMES}


def base_title(title: str, version: str | None) -> str:
    """The runbook's title without its version, so every version of a runbook builds one virtual runbook."""
    if version:
        title = re.sub(r"\s*\([^)]*\b" + re.escape(version) + r"\b[^)]*\)", "", title)
    return title.strip()


def key_of(title: str, version: str | None = None) -> str:
    t = re.sub(r"^runbook:\s*", "", base_title(title, version).lower())
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-") or "runbook"


# ------------------------------------------------------------------ gathering (code)

def walks_by_runbook() -> dict[str, dict]:
    """Every runbook with the combined walks of the incidents that used it, oldest incident first."""
    from ..incidents import working_incidents
    found: dict[str, dict] = {}
    for inc in working_incidents():
        c = walk.load(inc)
        if not c or c.get("status") != "done" or c.get("format") != walk.FORMAT or not c.get("output"):
            continue
        o = c["output"]
        k = key_of(o["runbook"]["title"], o["runbook"]["version"])
        found.setdefault(k, {"key": k, "title": base_title(o["runbook"]["title"], o["runbook"]["version"]),
                             "walks": []})["walks"].append(o)
    return found


def runbook_of_incident(incident_id: str) -> str | None:
    c = walk.load(incident_id)
    if c and c.get("output"):
        return key_of(c["output"]["runbook"]["title"], c["output"]["runbook"]["version"])
    try:
        rb = walk.runbook_steps(walk.record_sources(incident_id)["runbook"])
        return key_of(rb["title"], rb["version"])
    except Exception:
        return None


def _ev_line(inc: str, e: dict) -> str:
    return f"[{inc}/{e['id']}] {e.get('who') or e.get('source')}, {e.get('source')}: \"{e['text']}\""


def _doubts(s: dict) -> list[str]:
    """The walk's own doubts about a step: runs that disagree, an undetermined verdict, a misplaced action."""
    d = []
    if s.get("uncertain"):
        d.append("the runs disagree")
    if (s.get("judgement") or {}).get("verdict") == "undetermined":
        d.append("undetermined")
    if any("may not belong under this step" in c or "may belong under this step" in c for c in s.get("checks", [])):
        d.append("an action may be under the wrong step")
    return d


def _act_line(a: dict) -> str:
    who = a["actor"]["role"]
    ids = ", ".join(e["id"] for e in a["evidence"])
    return f"[{a.get('kind', 'change')}] {who}: {a['verb']} {a['object']} -> {a['result']} ({ids})"


def _new_items(o: dict) -> list[dict]:
    """The steps the runbook does not have in one walk, each with an id and the runbook step it follows."""
    items, last = [], 0
    for s in o["steps"]:
        if s["runbook_step"] and not s.get("not_used"):
            last = s["runbook_step"]
        elif s["label"] == "new":
            items.append({"id": f"{o['incident']}#{s['order']}", "incident": o["incident"], "step": s, "after": last})
    return items


def _step_input(k: int, step: dict, walks: list[dict]) -> tuple[str, dict]:
    """The task input for one runbook step, and every evidence ref it shows (incident/entry -> quote)."""
    shown: dict[str, dict] = {}
    blocks = []
    for o in walks:
        inc = o["incident"]
        s = next((x for x in o["steps"] if x["runbook_step"] == k), None)
        if not s:
            continue
        j = s.get("judgement") or {}
        lines = [f"## {inc}: {o['title']}"]
        ag = s.get("agreement") or {}
        verdicts = ", ".join(v or "none" for v in ag.get("verdicts", []))
        lines.append(f"verdict: {j.get('verdict')} (the {ag.get('runs', 1)} runs said: {verdicts})")
        if j.get("deliberate") and j["deliberate"] != "not_a_deviation":
            lines.append(f"departure: {j['deliberate']}")
        f = j.get("facts") or {}
        if f:
            lines.append(f"gate: {f.get('gate')}; late: {'yes' if f.get('late') else 'no'}")
            for p in f.get("parts", []):
                lines.append(f"part '{p['part']}': condition {p['condition']}, checked {p['checked']}, action {p['action']}")
        if j.get("condition"):
            lines.append(f"state the team waited out or worked around: {j['condition']}")
        if j.get("required_approval"):
            lines.append(f"approval it waited for: {j['required_approval']}")
        if j.get("why"):
            lines.append(f"why: {j['why']['text']}")
            for q in j["why"]["quotes"]:
                shown[f"{inc}/{q['id']}"] = q
                lines.append("  " + _ev_line(inc, q))
        if s["actions"]:
            lines.append("actions under this step:")
            for a in s["actions"]:
                lines.append("  - " + _act_line(a))
                for e in a["evidence"]:
                    shown[f"{inc}/{e['id']}"] = e
        else:
            lines.append("actions under this step: none")
        if _doubts(s):
            lines.append(f"doubts: {', '.join(_doubts(s))}")
        for x in o.get("runbook_issues", []):
            if k in x["steps"]:
                lines.append(f"runbook issue raised: {x['issue']}")
                for e in x["evidence"]:
                    shown[f"{inc}/{e['id']}"] = e
        news = _new_items(o)
        if news:
            lines.append("context, what the team did that the runbook does not have:")
            for it in news:
                lines.append(f"  - after runbook step {it['after']}: {it['step']['name']}")
                for a in it["step"]["actions"]:
                    lines.append("      " + _act_line(a))
                    for e in a["evidence"]:
                        shown[f"{inc}/{e['id']}"] = e
        if s["evidence"]:
            lines.append("evidence:")
            for e in s["evidence"]:
                shown[f"{inc}/{e['id']}"] = e
                lines.append("  " + _ev_line(inc, e))
        blocks.append("\n".join(lines))
    head = f"THE RUNBOOK STEP: {k}. {step['name']}. {step.get('runbook_says') or ''}"
    return head + f"\n\nTHE INCIDENTS ({len(blocks)}):\n\n" + "\n\n".join(blocks), shown


def _new_input(walks: list[dict], titles: dict[int, str]) -> tuple[str, dict, dict]:
    shown: dict[str, dict] = {}
    items: dict[str, dict] = {}
    blocks = []
    for o in walks:
        inc = o["incident"]
        news = _new_items(o)
        if not news:
            continue
        lines = [f"## {inc}: {o['title']}"]
        for it in news:
            items[it["id"]] = it
            unc = " (found in fewer than half the runs)" if it["step"].get("uncertain") else ""
            lines.append(f"- item {it['id']}, after runbook step {it['after']} ({titles.get(it['after'], 'start')}): "
                         f"{it['step']['name']}{unc}")
            for a in it["step"]["actions"]:
                lines.append("    " + _act_line(a))
                for e in a["evidence"]:
                    shown[f"{inc}/{e['id']}"] = e
                    lines.append("      " + _ev_line(inc, e))
        blocks.append("\n".join(lines))
    rb = "\n".join(f"{n}. {t}" for n, t in sorted(titles.items()) if n)
    return f"THE RUNBOOK STEPS:\n{rb}\n\nTHE ITEMS, BY INCIDENT:\n\n" + "\n\n".join(blocks), shown, items


# ------------------------------------------------------------------ the model calls

REFS = {"type": "array", "items": {"type": "string"}}
_CANDIDATE = {"type": "object", "additionalProperties": False,
              "properties": {"type": {"type": "string", "enum": ["never", "only_if"]}, "rule": {"type": "string"},
                             "state": {"type": "string"}, "approver": {"type": "string"}, "incidents": REFS,
                             "evidence": REFS, "against": REFS, "against_evidence": REFS},
              "required": ["type", "rule", "state", "approver", "incidents", "evidence", "against", "against_evidence"]}
STEP_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "properties": {
        "as_practised": {"type": "string"},
        "branches": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "properties": {"state": {"type": "string"}, "practice": {"type": "string"}, "incidents": REFS, "evidence": REFS},
            "required": ["state", "practice", "incidents", "evidence"]}},
        "guardrail_candidates": {"type": "array", "items": _CANDIDATE},
        "runbook_issues": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "properties": {"issue": {"type": "string"}, "incidents": REFS, "evidence": REFS},
            "required": ["issue", "incidents", "evidence"]}},
    },
    "required": ["as_practised", "branches", "guardrail_candidates", "runbook_issues"],
}
NEW_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "properties": {
        "clusters": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "properties": {"name": {"type": "string"}, "practice": {"type": "string"}, "state": {"type": "string"},
                           "members": REFS, "evidence": REFS},
            "required": ["name", "practice", "state", "members", "evidence"]}},
        "guardrail_candidates": {"type": "array", "items": _CANDIDATE},
    },
    "required": ["clusters", "guardrail_candidates"],
}


def _call(kind: str, task: str, data: str, schema: dict, usage: list, lock, use_cache: bool,
          pass_no: int = 0, model_name: str | None = None) -> dict:
    """One call; replies are cached on their input (and pass), so a rebuild from unchanged walks costs nothing."""
    m = model_name or model()
    system = prompt_text("common")
    key = llm.stable_hash({"v": 2, "pass": pass_no, "model": m, "effort": walk.effort(), "system": system,
                           "task": task, "data": data})
    hit = llm.cache_get("virtual", key) if use_cache else None
    if hit:
        with lock:
            usage.append({"kind": kind, "model": m, "from_reply_cache": True, "input": 0, "cache_write": 0,
                          "cache_read": 0, "output": 0, "seconds": 0})
        return hit
    out, u = llm.json_call_cached(system, data, "YOUR TASK:\n" + task, schema, max_tokens=32000,
                                  effort=walk.effort(), model=m, cache=False)
    llm.cache_put("virtual", key, out)
    with lock:
        usage.append({"kind": kind, "model": m, "from_reply_cache": False, **u})
    return out


# ------------------------------------------------------------------ checking and counting (code)

def _refs(refs: list[str], shown: dict, allowed: set[str], problems: list[str], where: str) -> list[dict]:
    """Evidence refs the model cited, kept only if shown to it and of an allowed incident; as quotes."""
    out = []
    for r in refs:
        r = r.strip().strip("[]")
        inc = r.split("/")[0]
        if r in shown and inc in allowed:
            e = shown[r]
            out.append({"incident": inc, "id": e["id"], "at": e.get("at"), "who": e.get("who"),
                        "source": e.get("source"), "text": e.get("text")})
        else:
            problems.append(f"{where}: evidence dropped, not shown for its incidents: {r}")
    return out


def _incidents(given: list[str], allowed: list[str], problems: list[str], where: str) -> list[str]:
    keep = []
    for i in given:
        i = i.strip()
        if i in allowed and i not in keep:
            keep.append(i)
        elif i not in allowed:
            problems.append(f"{where}: incident dropped, not among this step's incidents: {i}")
    return sorted(keep, key=allowed.index)


def _after_alert(alert_at: str | None, at: str | None) -> int | None:
    """Minutes from the alert to a step, signed (a step can come just before the alert), across midnight."""
    a, b = walk._hms(alert_at or ""), walk._hms(at or "")
    if not a or not b:
        return None
    d = (walk._secs(b) - walk._secs(a)) % 86400
    return round((d - 86400 if d > 43200 else d) / 60)


def _range(values: list[int]) -> dict | None:
    v = sorted(x for x in values if x is not None)
    if not v:
        return None
    return {"min": v[0], "median": round(statistics.median(v)), "max": v[-1], "of": len(v)}


def _counted(incs: list[str], m: int) -> dict:
    return {"n": len(incs), "of": m, "incidents": incs}


def _label(incs: list[str], step_of: dict[str, dict]) -> str:
    """A branch's label from its incidents' verdicts: mistake, as written, not needed, or departure."""
    js = [(step_of[i].get("judgement") or {}) for i in incs]
    if not js:
        return "departure"
    if sum(1 for j in js if j.get("deliberate") == "mistake") * 2 > len(js):
        return "mistake"
    cats = Counter("as_written" if j.get("verdict") in AS_WRITTEN else "not_needed" if j.get("verdict") in NOT_NEEDED
                   else "departure" for j in js)
    top, c = cats.most_common(1)[0]
    return top if c * 2 > len(js) else "departure"


def _has_source(s: dict | None) -> bool:
    """A guardrail candidate needs a source at the step: a gate, a decision not to act, or a mistake."""
    if not s:
        return False
    j = s.get("judgement") or {}
    gate = (j.get("facts") or {}).get("gate")
    return bool((gate and gate != "none") or j.get("required_approval") or j.get("condition")
                or j.get("deliberate") == "mistake" or any(a.get("kind") == "no_action" for a in s.get("actions", [])))


def _candidates(raw: list[dict], allowed: list[str], source_of: dict[str, dict | None], shown: dict,
                problems: list[str], where: str, m: int) -> list[dict]:
    out = []
    for c in raw:
        incs = _incidents(c["incidents"], allowed, problems, where)
        backed = [i for i in incs if _has_source(source_of.get(i))]
        for i in incs:
            if i not in backed:
                problems.append(f"{where}: guardrail candidate: {i} dropped, no gate, decision not to act or mistake "
                                f"there: {c['rule']}")
        if not backed:
            problems.append(f"{where}: guardrail candidate dropped, no incident backs it: {c['rule']}")
            continue
        against = [i for i in _incidents(c["against"], allowed, problems, where) if i not in backed]
        out.append({"type": c["type"], "rule": c["rule"], "state": c["state"], "approver": c["approver"] or None,
                    "support": _counted(backed, m), "evidence": _refs(c["evidence"], shown, set(backed), problems, where),
                    "against": _counted(against, m),
                    "against_evidence": _refs(c["against_evidence"], shown, set(against), problems, where)})
    return out


# ------------------------------------------------------------------ the build

def build(key: str, use_cache: bool = True) -> dict:
    """Package (code), three passes (Sonnet), combine (code), judge (Opus), assemble (code)."""
    found = walks_by_runbook().get(key)
    if not found:
        raise RuntimeError(f"no combined walks for the runbook {key}")
    walks = found["walks"]
    incs = [o["incident"] for o in walks]
    m = len(walks)
    problems: list[str] = []
    usage: list = []
    lock = threading.Lock()
    t0 = time.monotonic()
    # The runbook's steps, from the walks.
    rb_steps: dict[int, dict] = {}
    for o in walks:
        for s in o["steps"]:
            if s["runbook_step"]:
                rb_steps[s["runbook_step"]] = {"name": s["name"], "runbook_says": s["runbook_says"]}
    titles = {0: "start", **{k: v["name"] for k, v in rb_steps.items()}}
    step_tpl, new_tpl = prompt_text("step"), prompt_text("new_steps")

    # 1. Gather and package (code).
    slices = {k: _step_input(k, rb_steps[k], walks) for k in sorted(rb_steps)}
    new_data, new_shown, new_items = _new_input(walks, titles)

    # 2. Three passes, every call in parallel.
    jobs = [(p, k) for p in range(PASSES) for k in sorted(rb_steps)]
    with ThreadPoolExecutor(max_workers=len(jobs) + PASSES) as pool:
        futs = {(p, k): pool.submit(_call, f"pass {p + 1} step {k}", step_tpl, slices[k][0], STEP_SCHEMA, usage,
                                    lock, use_cache, pass_no=p) for p, k in jobs}
        new_futs = [pool.submit(_call, f"pass {p + 1} new steps", new_tpl, new_data, NEW_SCHEMA, usage, lock,
                                use_cache, pass_no=p) if new_items else None for p in range(PASSES)]
        step_replies = {pk: f.result() for pk, f in futs.items()}
        new_replies = [f.result() if f else {"clusters": [], "guardrail_candidates": []} for f in new_futs]

    alert_at = {o["incident"]: ((o.get("trigger") or {}).get("alert") or {}).get("at") for o in walks}
    ctx = {"walks": walks, "incs": incs, "m": m, "alert_at": alert_at, "rb_steps": rb_steps}

    # 3. Combine the passes (code).
    steps = []
    for k in sorted(rb_steps):
        per_pass = [_process_step(k, step_replies[(p, k)], slices[k][1], ctx, problems, f"pass {p + 1} step {k}")
                    for p in range(PASSES)]
        steps.append(_combine_step(k, per_pass, ctx))
    per_pass_new = [_process_new(new_replies[p], new_items, new_shown, ctx, problems, f"pass {p + 1} new steps")
                    for p in range(PASSES)]
    clusters, new_cands = _combine_new(per_pass_new, new_items, ctx)

    # 4. The runbook judge (Opus, once): marks every line; it does not rewrite.
    judge = _judge(steps, clusters, new_cands, slices, (new_data, new_shown), usage, lock, use_cache, problems)

    doc = {
        "format": FORMAT, "key": key, "title": found["title"],
        "versions": sorted({o["runbook"]["version"] for o in walks}),
        "built_at": walk.now(), "built_by": {"passes": model(), "judge": judge_model()}, "passes": PASSES,
        "effort": walk.effort(), "prompts": prompt_hashes(),
        "built_from": [{"incident": o["incident"], "title": o["title"], "walked_at": o.get("walked_at"),
                        "runbook_version": o["runbook"]["version"],
                        "runs": o.get("runs", [])} for o in walks],
        "incidents": m,
        **_summary_sections(walks, m, steps, clusters),
        "steps": steps, "new_steps": clusters, "new_step_guardrail_candidates": new_cands,
        "judge": judge, "problems": problems,
        "seconds": round(time.monotonic() - t0, 1), "usage": usage, "usage_totals": walk.usage_totals(usage),
    }
    prev = load(key, any_format=True)      # the history and version carry over a format change
    doc["version"] = (prev or {}).get("version", 0) + 1
    doc["history"] = (prev or {}).get("history", []) + [history_entry(prev, doc)]
    if prev and prev.get("format") != FORMAT:
        doc["history"][-1]["changes"].insert(0, "rebuilt in a new format: three passes and the runbook judge")
    save(doc)
    return doc


# ------------------------------------------------------------------ one pass, checked (code)

def _branch(bi: list[str], step_of: dict[str, dict], state: str, practice: str, evidence: list[dict], m: int) -> dict:
    j = lambda i: step_of[i].get("judgement") or {}   # noqa: E731
    return {"state": state, "practice": practice, "label": _label(bi, step_of), "count": _counted(bi, m),
            "verdicts": dict(Counter(j(i)["verdict"] for i in bi if j(i).get("verdict"))),
            "uncertain": [i for i in bi if _doubts(step_of[i])],
            "mistakes": [i for i in bi if j(i).get("deliberate") == "mistake"],
            "approvals": sorted({j(i)["required_approval"] for i in bi if j(i).get("required_approval")}),
            "evidence": evidence}


def _process_step(k: int, r: dict, shown: dict, ctx: dict, problems: list[str], where: str) -> dict:
    """One pass's reply for one runbook step, with every incident and evidence id it cites checked."""
    walks, incs, m = ctx["walks"], ctx["incs"], ctx["m"]
    step_of = {o["incident"]: next((x for x in o["steps"] if x["runbook_step"] == k), None) for o in walks}
    used = [i for i in incs if step_of[i]]
    step_of = {i: s for i, s in step_of.items() if s}
    placed: list[str] = []
    branches = []
    for b in r["branches"]:
        bi = [i for i in _incidents(b["incidents"], used, problems, where) if i not in placed]
        if not bi:
            continue
        placed += bi
        state = b["state"].strip()
        if not STATE_START.match(state):
            problems.append(f"{where}: branch state does not name a state: {state}")
        branches.append(_branch(bi, step_of, state, b["practice"], _refs(b["evidence"], shown, set(bi), problems, where), m))
    left = [i for i in used if i not in placed]
    if left:
        problems.append(f"{where}: incidents in no branch: {', '.join(left)}")
        branches.append(_branch(left, step_of, "not grouped", "", [], m))
    return {"as_practised": r["as_practised"], "used": used, "step_of": step_of, "branches": branches,
            "guardrail_candidates": _candidates(r["guardrail_candidates"], used, step_of, shown, problems, where, m),
            "runbook_issues": [{"issue": x["issue"], "count": _counted(_incidents(x["incidents"], used, problems, where), m),
                                "evidence": _refs(x["evidence"], shown, set(used), problems, where)}
                               for x in r["runbook_issues"]]}


def _process_new(r: dict, new_items: dict, shown: dict, ctx: dict, problems: list[str], where: str) -> dict:
    taken: set[str] = set()
    groups = []
    for c in r["clusters"]:
        members = []
        for mid in c["members"]:
            mid = mid.strip()
            if mid not in new_items:
                problems.append(f"{where}: item dropped, not shown: {mid}")
            elif mid in taken:
                problems.append(f"{where}: item in more than one cluster, kept in the first: {mid}")
            else:
                members.append(mid)
                taken.add(mid)
        if members:
            ci = {new_items[x]["incident"] for x in members}
            groups.append({"name": c["name"], "practice": c["practice"], "state": c["state"], "members": members,
                           "evidence": _refs(c["evidence"], shown, ci, problems, where)})
    for mid, it in new_items.items():
        if mid not in taken:
            problems.append(f"{where}: item in no cluster, kept on its own: {mid}")
            groups.append({"name": it["step"]["name"], "practice": "", "state": "", "members": [mid], "evidence": []})
    source = {it["incident"]: {"actions": [{"kind": "no_action"}]} for it in new_items.values()
              if any(a.get("kind") == "no_action" for a in it["step"]["actions"])}
    return {"groups": groups,
            "guardrail_candidates": _candidates(r["guardrail_candidates"], ctx["incs"], source, shown, problems, where,
                                                ctx["m"])}


# ------------------------------------------------------------------ combining the passes (code)

def combine_partitions(parts: list[list[list[str]]], universe: list[str]) -> list[dict]:
    """Each pass splits the same items into groups. Two items belong together if more than half the passes put
    them in the same group; the combined groups are the groups those pairs form. Each carries how many passes
    formed exactly that group."""
    n = len(parts)
    where = [{x: gi for gi, g in enumerate(p) for x in g} for p in parts]
    parent = {x: x for x in universe}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a_i, a in enumerate(universe):
        for b in universe[a_i + 1:]:
            together = sum(1 for w in where if a in w and b in w and w[a] == w[b])
            if together * 2 > n:
                parent[find(a)] = find(b)
    comps: dict[str, list[str]] = {}
    for x in universe:
        comps.setdefault(find(x), []).append(x)
    out = []
    for members in sorted(comps.values(), key=lambda g: universe.index(g[0])):
        exact = sum(1 for p in parts if any(set(g) == set(members) for g in p))
        out.append({"members": members, "agreed": exact, "passes": n})
    return out


def _base_pass(parts: list[list[list[str]]], combined: list[dict]) -> int:
    """The pass that reproduces the most combined groups exactly (ties: the earliest)."""
    score = [sum(1 for c in combined if any(set(g) == set(c["members"]) for g in p)) for p in parts]
    return max(range(len(parts)), key=lambda i: (score[i], -i))


def _closest(groups: list[dict], members: list[str], get) -> dict:
    """The group sharing the most items with `members` (ties: the first)."""
    return max(groups, key=lambda g: len(set(get(g)) & set(members)))


def _merge_evidence(lists: list[list[dict]], allowed: set[str], per_incident: int = 3) -> list[dict]:
    out, seen, n = [], set(), Counter()
    for ev in lists:
        for e in ev:
            k = (e["incident"], e["id"])
            if e["incident"] in allowed and k not in seen and n[e["incident"]] < per_incident:
                seen.add(k)
                n[e["incident"]] += 1
                out.append(e)
    return out


def match_across(per_pass: list[list[dict]], support, base: int, same_kind=lambda a, b: True) -> list[dict]:
    """Match items across passes: same kind, sharing a supporting incident, one item per pass. Each match
    carries the passes that proposed it and the item to word it by (the base pass's, else the first)."""
    order = [base] + [p for p in range(len(per_pass)) if p != base]
    found: list[dict] = []
    for p in order:
        for item in per_pass[p]:
            s = set(support(item))
            hit = next((f for f in found if p not in f["by"] and same_kind(f["items"][0][1], item)
                        and s & set().union(*(set(support(x)) for _, x in f["items"]))), None)
            if hit:
                hit["by"].add(p)
                hit["items"].append((p, item))
            else:
                found.append({"by": {p}, "items": [(p, item)]})
    return found


def _majority_incidents(items: list[dict], get) -> list[str]:
    """Incidents named by more than half the matched items (all of them when only one pass proposed it)."""
    c = Counter(i for it in items for i in get(it))
    need = len(items) / 2
    keep = [i for i, n in c.items() if n > need] if len(items) > 1 else list(c)
    return keep or list(c)


def _combine_candidates(per_pass: list[list[dict]], base: int, m: int, incs: list[str]) -> list[dict]:
    out = []
    for f in match_across(per_pass, lambda c: c["support"]["incidents"], base, lambda a, b: a["type"] == b["type"]):
        items = [x for _, x in f["items"]]
        rep = items[0]
        sup = sorted(_majority_incidents(items, lambda c: c["support"]["incidents"]), key=incs.index)
        against = sorted(set(_majority_incidents(items, lambda c: c["against"]["incidents"])) - set(sup), key=incs.index) \
            if any(c["against"]["incidents"] for c in items) else []
        out.append({**rep, "support": _counted(sup, m), "against": _counted(against, m),
                    "evidence": _merge_evidence([c["evidence"] for c in items], set(sup)),
                    "against_evidence": _merge_evidence([c["against_evidence"] for c in items], set(against)),
                    "passes": {"agreed": len(f["by"]), "of": len(per_pass)}, "uncertain": len(f["by"]) * 2 <= len(per_pass)})
    return out


def _combine_issues(per_pass: list[list[dict]], base: int, m: int, incs: list[str]) -> list[dict]:
    out = []
    for f in match_across(per_pass, lambda x: x["count"]["incidents"], base):
        items = [x for _, x in f["items"]]
        sup = sorted(_majority_incidents(items, lambda x: x["count"]["incidents"]), key=incs.index)
        out.append({"issue": items[0]["issue"], "count": _counted(sup, m),
                    "evidence": _merge_evidence([x["evidence"] for x in items], set(sup)),
                    "passes": {"agreed": len(f["by"]), "of": len(per_pass)}, "uncertain": len(f["by"]) * 2 <= len(per_pass)})
    return out


def _combine_step(k: int, per_pass: list[dict], ctx: dict) -> dict:
    m, incs, rb = ctx["m"], ctx["incs"], ctx["rb_steps"]
    used, step_of = per_pass[0]["used"], per_pass[0]["step_of"]
    parts = [[b["count"]["incidents"] for b in pp["branches"]] for pp in per_pass]
    combined = combine_partitions(parts, used)
    base = _base_pass(parts, combined)
    branches = []
    for c in combined:
        word = _closest(per_pass[base]["branches"], c["members"], lambda b: b["count"]["incidents"])
        ev = _merge_evidence([b["evidence"] for pp in per_pass for b in pp["branches"]
                              if set(b["count"]["incidents"]) & set(c["members"])], set(c["members"]))
        br = _branch(c["members"], step_of, word["state"], word["practice"], ev, m)
        br["passes"] = {"agreed": c["agreed"], "of": c["passes"]}
        br["uncertain_grouping"] = c["agreed"] * 2 <= c["passes"]
        branches.append(br)
    timing = _range([_after_alert(ctx["alert_at"][i], step_of[i]["at"]) for i in used
                     if step_of[i].get("at") and ctx["alert_at"].get(i) and not step_of[i].get("not_used")])
    return {
        "label": f"step {k}", "runbook_step": k, "name": rb[k]["name"], "runbook_says": rb[k]["runbook_says"],
        "as_practised": per_pass[base]["as_practised"], "used": _counted(used, m),
        "verdicts": dict(Counter(step_of[i]["judgement"]["verdict"] for i in used if step_of[i].get("judgement"))),
        "timing": timing, "branches": branches,
        "guardrail_candidates": _combine_candidates([pp["guardrail_candidates"] for pp in per_pass], base, m, incs),
        "runbook_issues": _combine_issues([pp["runbook_issues"] for pp in per_pass], base, m, incs),
        "uncertain": [i for i in used if _doubts(step_of[i])],
        "passes": {"of": len(per_pass), "wording_from": base + 1,
                   "branches_agreed": sum(1 for c in combined if c["agreed"] * 2 > c["passes"])},
    }


def _combine_new(per_pass: list[dict], new_items: dict, ctx: dict) -> tuple[list[dict], list[dict]]:
    m, incs, alert_at = ctx["m"], ctx["incs"], ctx["alert_at"]
    universe = list(new_items)
    parts = [[g["members"] for g in pp["groups"]] for pp in per_pass]
    combined = combine_partitions(parts, universe) if universe else []
    base = _base_pass(parts, combined) if combined else 0
    clusters = []
    for c in combined:
        word = _closest(per_pass[base]["groups"], c["members"], lambda g: g["members"])
        its = [new_items[x] for x in c["members"]]
        ci = list(dict.fromkeys(sorted((it["incident"] for it in its), key=incs.index)))
        after = Counter(it["after"] for it in its).most_common()
        top = max(n for _, n in after)
        kinds = {a.get("kind", "change") for it in its for a in it["step"]["actions"]}
        clusters.append({
            "label": "new", "runbook_step": None, "name": word["name"], "practice": word["practice"],
            "state": word["state"], "after_step": min(a for a, n in after if n == top),
            "placement": dict(Counter(it["after"] for it in its)),
            "label_kind": "decision not to act" if kinds == {"no_action"} else "added step",
            "count": _counted(ci, m), "members": c["members"],
            "uncertain": sorted({it["incident"] for it in its if it["step"].get("uncertain")}, key=incs.index),
            "passes": {"agreed": c["agreed"], "of": c["passes"]}, "uncertain_grouping": c["agreed"] * 2 <= c["passes"],
            "timing": _range([_after_alert(alert_at[it["incident"]], it["step"]["at"]) for it in its
                              if it["step"].get("at") and alert_at.get(it["incident"])]),
            "evidence": _merge_evidence([g["evidence"] for pp in per_pass for g in pp["groups"]
                                         if set(g["members"]) & set(c["members"])], set(ci))})
    cands = _combine_candidates([pp["guardrail_candidates"] for pp in per_pass], base, m, incs)
    return clusters, cands


# ------------------------------------------------------------------ the runbook judge (Opus, once)

JUDGE_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "properties": {"marks": {"type": "array", "items": {
        "type": "object", "additionalProperties": False,
        "properties": {"line": {"type": "string"}, "mark": {"type": "string", "enum": ["supported", "weak", "wrong"]},
                       "reason": {"type": "string"}, "evidence": REFS},
        "required": ["line", "mark", "reason", "evidence"]}}},
    "required": ["marks"],
}


def judge_lines(steps: list[dict], clusters: list[dict], new_cands: list[dict]) -> list[tuple[str, str, dict]]:
    """Every line the judge marks: (line id, the slice it belongs to, the line)."""
    lines = []
    for s in steps:
        k = s["runbook_step"]
        lines.append((f"S{k}", f"step {k}", s))
        lines += [(f"S{k}.B{n}", f"step {k}", b) for n, b in enumerate(s["branches"], start=1)]
        lines += [(f"S{k}.G{n}", f"step {k}", c) for n, c in enumerate(s["guardrail_candidates"], start=1)]
        lines += [(f"S{k}.I{n}", f"step {k}", x) for n, x in enumerate(s["runbook_issues"], start=1)]
    lines += [(f"N{n}", "new steps", c) for n, c in enumerate(clusters, start=1)]
    lines += [(f"N.G{n}", "new steps", c) for n, c in enumerate(new_cands, start=1)]
    return lines


def _line_text(lid: str, line: dict) -> str:
    def ev(x: list[dict]) -> str:
        return ", ".join(f"{e['incident']}/{e['id']}" for e in x) or "none"
    if "as_practised" in line:
        return f"{lid} [as practised] {line['as_practised']}"
    if "practice" in line and "members" in line:
        return (f"{lid} [step not in the runbook] {line['name']}: {line['practice']} ({line['state']}); "
                f"incidents {', '.join(line['count']['incidents'])}; evidence {ev(line['evidence'])}")
    if "practice" in line:
        return (f"{lid} [branch, {line['label']}] {line['state']}: {line['practice']}; incidents "
                f"{', '.join(line['count']['incidents'])}; evidence {ev(line['evidence'])}")
    if "rule" in line:
        return (f"{lid} [guardrail candidate, {line['type']}] {line['rule']} ({line['state']}"
                f"{'; approval ' + line['approver'] if line.get('approver') else ''}); supported by "
                f"{', '.join(line['support']['incidents'])}; against {', '.join(line['against']['incidents']) or 'none'}; "
                f"evidence {ev(line['evidence'] + line['against_evidence'])}")
    return f"{lid} [runbook issue] {line['issue']}; incidents {', '.join(line['count']['incidents'])}; evidence {ev(line['evidence'])}"


def _judge(steps, clusters, new_cands, slices, new_slice, usage, lock, use_cache, problems) -> dict:
    lines = judge_lines(steps, clusters, new_cands)
    shown = {k: v[1] for k, v in slices.items()}
    blocks = []
    for k, (data, _) in slices.items():
        mine = [_line_text(lid, ln) for lid, where, ln in lines if where == f"step {k}"]
        blocks.append(f"=== SLICE: runbook step {k} ===\n{data}\n\nLINES TO MARK:\n" + "\n".join(mine))
    if clusters or new_cands:
        mine = [_line_text(lid, ln) for lid, where, ln in lines if where == "new steps"]
        blocks.append(f"=== SLICE: steps the runbook does not have ===\n{new_slice[0]}\n\nLINES TO MARK:\n" + "\n".join(mine))
    all_shown = {**{r: e for v in shown.values() for r, e in v.items()}, **new_slice[1]}
    r = _call("judge", prompt_text("judge"), "\n\n".join(blocks), JUDGE_SCHEMA, usage, lock, use_cache,
              model_name=judge_model())
    by_id = {lid: ln for lid, _, ln in lines}
    marked = set()
    for x in r["marks"]:
        lid = x["line"].strip()
        if lid not in by_id:
            problems.append(f"judge: a mark for a line that does not exist dropped: {lid}")
            continue
        if lid in marked:
            continue
        marked.add(lid)
        incs = {e.split("/")[0] for e in x["evidence"]}
        by_id[lid]["judge"] = {"mark": x["mark"], "reason": x["reason"],
                               "evidence": _refs(x["evidence"], all_shown, incs, problems, f"judge {lid}")}
    for lid, ln in by_id.items():
        if lid not in marked:
            problems.append(f"judge: line not judged: {lid}")
            ln["judge"] = {"mark": "not judged", "reason": "", "evidence": []}
    counts = Counter(ln["judge"]["mark"] for ln in by_id.values())
    return {"model": judge_model(), "lines": len(by_id), **{k: counts.get(k, 0) for k in
                                                            ("supported", "weak", "wrong", "not judged")}}


def _summary_sections(walks: list[dict], m: int, steps: list[dict], clusters: list[dict]) -> dict:
    """Trigger, blast radius, roles, assets, outcome, corrections: counted and listed by code."""
    def group(rows: list[tuple[tuple, str]]) -> list[dict]:
        g: dict[tuple, list[str]] = {}
        for k, inc in rows:
            g.setdefault(k, [])
            if inc not in g[k]:
                g[k].append(inc)
        return [{"key": list(k), "count": _counted(v, m)} for k, v in sorted(g.items(), key=lambda x: -len(x[1]))]

    alerts, signals, roles, assets, hurt, spared, business = [], [], [], [], [], [], []
    durations, recovery, dispositions, worked, fixed_by = [], [], [], [], []
    follow, failed, fixes, corrections = [], [], [], []
    kpis: dict[tuple, set] = {}
    names_by_step = {s["name"]: f"step {s['runbook_step']}" for s in steps}
    member_cluster = {mid: c["name"] for c in clusters for mid in c["members"]}
    for o in walks:
        inc = o["incident"]
        t = o.get("trigger") or {}
        if t:
            alerts.append(((t["alert"].get("name"), t["alert"].get("ci")), inc))
            for sg in t.get("signals", []):
                signals.append(((sg.get("signal"), sg.get("ci")), inc))
                kpis.setdefault((sg.get("signal"), sg.get("ci")), set()).add(sg.get("kpi"))
        for r in o.get("roles", []):
            roles.append(((r["role"],), inc))
        for a in o.get("assets", []):
            assets.append(((a["ci"], a["type"], a.get("catalog_role")), inc))
        br = o.get("blast_radius") or {}
        for h in br.get("hurt", []):
            hurt.append(((h["ci"],), inc))
        for x in br.get("spared", []):
            spared.append(((x["ci"],), inc))
        if br.get("business") and br["business"] != "not in the record":
            business.append({"incident": inc, "text": br["business"]})
        if br.get("duration"):
            durations.append(br["duration"].get("minutes"))
        oc = o.get("outcome") or {}
        if oc:
            dispositions.append(((oc["disposition"],), inc))
            worked.append(((oc["worked"],), inc))
            recovery.append(oc.get("recovery_minutes"))
            if oc.get("fixed_by"):
                fixed_by.append(((oc["fixed_by"],), inc))
            order_to_member = {f"step {s['order']} ({s['name']})": f"{inc}#{s['order']}" for s in o["steps"]}
            for f in oc.get("fix_steps", []):
                name = re.sub(r"^step \d+ \((.*)\)$", r"\1", f)
                where = names_by_step.get(name) or member_cluster.get(order_to_member.get(f, ""), None) or name
                fixes.append(((where,), inc))
            for f in oc.get("failed_attempts", []):
                failed.append({"incident": inc, "action": f["action"], "step": f.get("step")})
            for f in oc.get("follow_ups", []):
                follow.append({"incident": inc, "what": f["what"], "owner": re.sub(r"\s*\(.*\)$", "", f["owner"]),
                               "ci": f["ci"]})
        for s in o["steps"]:
            for c in s.get("corrections", []):
                corrections.append(((c["ci"], c["record"], c["says"]), inc))
        for c in o.get("corrections_unplaced", []):
            corrections.append(((c["ci"], c["record"], c["says"]), inc))
    return {
        "trigger": {"alerts": group(alerts),
                    "signals": [dict(g, kpis=sorted(k for k in kpis.get(tuple(g["key"]), set()) if k)) for g in group(signals)]},
        "blast_radius": {"hurt": group(hurt), "spared": group(spared), "business": business,
                         "duration": _range(durations)},
        "roles": group(roles), "assets": group(assets),
        "outcome": {"dispositions": group(dispositions), "worked": group(worked), "recovery_minutes": _range(recovery),
                    "fixed_at": group(fixes), "fixed_by": group(fixed_by), "failed_attempts": failed,
                    "follow_ups": follow},
        "corrections": group(corrections),
    }


def history_entry(prev: dict | None, doc: dict) -> dict:
    """What changed since the last build, computed by code."""
    now_w = {b["incident"]: b["walked_at"] for b in doc["built_from"]}
    old_w = {b["incident"]: b["walked_at"] for b in (prev or {}).get("built_from", [])}
    changes = []
    if prev:
        old_steps = {s["runbook_step"]: s for s in prev.get("steps", [])}
        for s in doc["steps"]:
            o = old_steps.get(s["runbook_step"])
            if not o:
                changes.append(f"step {s['runbook_step']}: new")
                continue
            if o.get("verdicts") != s["verdicts"]:
                changes.append(f"step {s['runbook_step']}: verdicts {_fmt(o.get('verdicts', {}))} -> {_fmt(s['verdicts'])}")
            if len(o.get("branches", [])) != len(s["branches"]):
                changes.append(f"step {s['runbook_step']}: branches {len(o.get('branches', []))} -> {len(s['branches'])}")
            oc, nc = len(o.get("guardrail_candidates", [])), len(s["guardrail_candidates"])
            if oc != nc:
                changes.append(f"step {s['runbook_step']}: guardrail candidates {oc} -> {nc}")
        if len(prev.get("new_steps", [])) != len(doc["new_steps"]):
            changes.append(f"steps not in the runbook: {len(prev.get('new_steps', []))} -> {len(doc['new_steps'])}")
        oj, nj = prev.get("judge") or {}, doc.get("judge") or {}
        for k in ("supported", "weak", "wrong"):
            if oj.get(k) != nj.get(k):
                changes.append(f"judge {k}: {oj.get(k, 0)} -> {nj.get(k, 0)}")
        if prev.get("prompts") != doc["prompts"]:
            changes.append("the virtual runbook prompts changed")
    else:
        changes.append("first build")
    return {"version": doc.get("version"), "built_at": doc["built_at"], "built_by": doc["built_by"],
            "prompts": doc["prompts"], "incidents": len(now_w),
            "added": sorted(set(now_w) - set(old_w)), "removed": sorted(set(old_w) - set(now_w)),
            "replaced": sorted(i for i in now_w if i in old_w and now_w[i] != old_w[i]), "changes": changes,
            "judge": {k: (doc.get("judge") or {}).get(k, 0) for k in ("supported", "weak", "wrong")},
            "cost_usd": doc["usage_totals"]["cost_usd"]}


def _fmt(d: dict) -> str:
    return ", ".join(f"{k} {v}" for k, v in sorted(d.items())) or "none"


# ------------------------------------------------------------------ storage

def _dir() -> Path:
    return config.STATE_DIR / "virtual"


def location(key: str) -> str:
    st = walk._lake()
    if st:
        return f"s3://{st.bucket}/{st.prefix}virtual/{key}.json"
    return str(_dir() / f"{key}.json")


def save(doc: dict) -> None:
    body = json.dumps(doc, indent=1)
    d = _dir()
    (d / doc["key"]).mkdir(parents=True, exist_ok=True)
    (d / doc["key"] / f"v{doc['version']}.json").write_text(body)
    tmp = d / f"{doc['key']}.tmp"
    tmp.write_text(body)
    tmp.replace(d / f"{doc['key']}.json")
    st = walk._lake()
    if st:
        st.ensure_bucket()
        for k in (f"virtual/{doc['key']}.json", f"virtual/{doc['key']}/v{doc['version']}.json"):
            st.s3.put_object(Bucket=st.bucket, Key=f"{st.prefix}{k}", Body=body.encode(), ContentType="application/json")


def load(key: str, any_format: bool = False) -> dict | None:
    p = _dir() / f"{key}.json"
    if not p.exists():
        return None
    doc = json.loads(p.read_text())
    return doc if any_format or doc.get("format") == FORMAT else None


def overview() -> list[dict[str, Any]]:
    out = []
    for k, f in walks_by_runbook().items():
        d = load(k)
        out.append({"key": k, "title": f["title"], "walks": len(f["walks"]),
                    "built_at": d["built_at"] if d else None, "version": d["version"] if d else None})
    return out
