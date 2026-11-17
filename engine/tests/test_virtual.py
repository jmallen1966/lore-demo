"""Three runs combined by code, and the virtual runbook's code checks (DESIGN.md, "The virtual runbook")."""
from lore.rules import virtual
from lore.rules.walk import merge_runs


def ev(i):
    return {"id": i, "at": "10:00:00", "source": "chat", "who": "x", "text": "t"}


def act(*ids, kind="change"):
    return {"at": "10:00:00", "kind": kind, "actor": {"role": "sre", "name": None}, "verb": "v", "object": "o",
            "result": "r", "blast_radius": None, "evidence": [ev(i) for i in ids]}


def rstep(n, verdict, at="10:01:00", acts=()):
    return {"label": f"step {n}", "runbook_step": n, "name": f"S{n}", "runbook_says": "", "at": at,
            "judgement": {"verdict": verdict, "deliberate": "not_a_deviation", "condition": None,
                          "required_approval": None, "why": None, "facts": None},
            "actions": list(acts), "corrections": [], "evidence": [], "checks": []}


def nstep(name, *ids, at="10:05:00"):
    return {"label": "new", "runbook_step": None, "name": name, "runbook_says": None, "at": at, "judgement": None,
            "actions": [act(*ids)], "corrections": [], "evidence": [], "checks": []}


def out(steps, disposition="mitigated"):
    return {"format": 4, "incident": "X-1", "title": "t", "runbook": {"title": "rb", "version": "1"},
            "walked_at": "2026-01-01", "steps": steps, "flags": [], "runbook_issues": [],
            "outcome": {"disposition": disposition, "fix_steps": [], "failed_attempts": []}}


def test_two_of_three_agree_keeps_the_majority():
    m = merge_runs([out([rstep(1, "followed")]), out([rstep(1, "partially_followed")]), out([rstep(1, "followed")])])
    s = next(x for x in m["steps"] if x["runbook_step"] == 1)
    assert s["judgement"]["verdict"] == "followed" and s["agreement"]["agreed"] == 2 and not s["uncertain"]


def test_all_three_differ_is_uncertain_and_flagged():
    m = merge_runs([out([rstep(1, "followed")]), out([rstep(1, "skipped")]), out([rstep(1, "done_differently")])])
    s = next(x for x in m["steps"] if x["runbook_step"] == 1)
    assert s["uncertain"] and any("disagree" in f for f in m["flags"])


def test_new_steps_match_across_runs_by_shared_entries():
    a = out([rstep(1, "followed"), nstep("restart the thing", "E-5")])
    b = out([rstep(1, "followed"), nstep("restarted it", "E-5", "E-6")])
    c = out([rstep(1, "followed"), nstep("something else", "E-9")])
    m = merge_runs([a, b, c])
    news = [s for s in m["steps"] if s["label"] == "new"]
    assert [(s["name"], s["agreement"]["found_in"], s["uncertain"]) for s in news] == \
        [("restart the thing", 2, False), ("something else", 1, True)]


def test_an_action_shown_under_a_step_is_not_shown_again_as_new():
    a = out([rstep(1, "followed", acts=[act("E-5")])])
    b = out([rstep(1, "followed"), nstep("same action, placed elsewhere", "E-5")])
    m = merge_runs([a, b, out([rstep(1, "followed", acts=[act("E-5")])])])
    assert not [s for s in m["steps"] if s["label"] == "new"]


def test_disposition_majority():
    m = merge_runs([out([], "resolved"), out([], "mitigated"), out([], "mitigated")])
    assert m["outcome"]["disposition"] == "mitigated" and m["outcome"]["agreement"]["agreed"] == 2


def test_minutes_after_the_alert_are_signed_and_cross_midnight():
    assert virtual._after_alert("23:58:00", "00:03:00") == 5
    assert virtual._after_alert("10:00:00", "09:58:00") == -2


def test_branch_label_from_verdicts():
    steps = {"A": rstep(1, "followed"), "B": rstep(1, "followed_late"), "C": rstep(1, "skipped"),
             "D": rstep(1, "not_applicable")}
    assert virtual._label(["A", "B"], steps) == "as_written"
    assert virtual._label(["A", "C"], steps) == "departure"
    assert virtual._label(["D"], steps) == "not_needed"
    steps["C"]["judgement"]["deliberate"] = "mistake"
    assert virtual._label(["C"], steps) == "mistake"


def test_a_guardrail_candidate_needs_a_source_at_the_step():
    gated = rstep(5, "followed_with_condition")
    gated["judgement"]["facts"] = {"gate": "approval", "parts": [], "late": False}
    plain = rstep(5, "followed")
    raw = [{"type": "only_if", "rule": "do it only if approved", "state": "while open", "approver": "team",
            "incidents": ["A", "B"], "evidence": ["A/E-1", "B/E-2"], "against": ["B"], "against_evidence": []},
           {"type": "never", "rule": "never do it", "state": "always", "approver": "", "incidents": ["B"],
            "evidence": [], "against": [], "against_evidence": []}]
    problems = []
    shown = {"A/E-1": ev("E-1"), "B/E-2": ev("E-2")}
    got = virtual._candidates(raw, ["A", "B"], {"A": gated, "B": plain}, shown, problems, "step 5", 2)
    assert len(got) == 1 and got[0]["support"]["incidents"] == ["A"] and got[0]["against"]["incidents"] == ["B"]
    assert [e["incident"] for e in got[0]["evidence"]] == ["A"]
    assert any("no incident backs it" in p for p in problems)


def test_refs_not_shown_are_dropped():
    problems = []
    got = virtual._refs(["A/E-1", "A/E-9", "Z/E-1"], {"A/E-1": ev("E-1")}, {"A"}, problems, "w")
    assert [e["id"] for e in got] == ["E-1"] and len(problems) == 2


def test_one_virtual_runbook_per_runbook_whatever_its_version():
    a = virtual.key_of("Runbook: disk full on the web tier (v3, last edited May)", "v3")
    b = virtual.key_of("Runbook: disk full on the web tier (v4, last edited June)", "v4")
    assert a == b == "disk-full-on-the-web-tier"


# ------------------------------------------------------------------ combining the three passes

def test_pairs_two_passes_agree_on_keeps_their_split():
    u = ["A", "B", "C", "D"]
    parts = [[["A", "B"], ["C", "D"]], [["A", "B"], ["C", "D"]], [["A", "B", "C", "D"]]]
    got = virtual.combine_partitions(parts, u)
    assert [(g["members"], g["agreed"]) for g in got] == [(["A", "B"], 2), (["C", "D"], 2)]


def test_no_two_passes_agree_gives_groups_no_pass_formed_exactly():
    u = ["A", "B", "C"]
    parts = [[["A", "B"], ["C"]], [["A"], ["B", "C"]], [["A", "B", "C"]]]
    got = virtual.combine_partitions(parts, u)
    # A-B together in passes 1 and 3, B-C in passes 2 and 3: one group, which only pass 3 formed
    assert [(g["members"], g["agreed"]) for g in got] == [(["A", "B", "C"], 1)]


def test_all_passes_agree():
    parts = [[["A"], ["B", "C"]]] * 3
    got = virtual.combine_partitions(parts, ["A", "B", "C"])
    assert [(g["members"], g["agreed"]) for g in got] == [(["A"], 3), (["B", "C"], 3)]


def test_candidates_match_across_passes_by_type_and_a_shared_incident():
    def cand(t, sup, rule="r"):
        return {"type": t, "rule": rule, "state": "always", "approver": None,
                "support": {"n": len(sup), "of": 4, "incidents": sup}, "evidence": [],
                "against": {"n": 0, "of": 4, "incidents": []}, "against_evidence": []}
    per_pass = [[cand("never", ["A", "B"], "p1")], [cand("never", ["B"], "p2"), cand("only_if", ["A"])], []]
    got = virtual._combine_candidates(per_pass, 0, 4, ["A", "B", "C", "D"])
    never = next(c for c in got if c["type"] == "never")
    assert never["rule"] == "p1" and never["passes"]["agreed"] == 2 and not never["uncertain"]
    assert never["support"]["incidents"] == ["B"]          # named by both passes
    only = next(c for c in got if c["type"] == "only_if")
    assert only["passes"]["agreed"] == 1 and only["uncertain"]
