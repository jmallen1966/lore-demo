# The virtual runbook: decisions and the evidence behind them

The current design is in `DESIGN.md` ("The virtual runbook") and, in full, in the prompts
(`engine/lore/prompts/runbook/write.md`, `audit.md`). This records why it is that way, decided 2026-11-17
over a dozen builds and five reviews (an outside reviewer and independent agents). Outputs cited are in
`examples/`.

## Why it reads like a runbook

The first design defined each section by what it **contains** and every line by its evidence (done in,
declined in, not mentioned in, citations). The result was an evidence ledger in runbook order: steps were
90-word paragraphs of four incidents' timings with the instruction as an afterthought, nine people were
named as actors, and four incidents with four causes became four one-incident "branches". Nothing defined
what a step **reads like**, so the model treated every field as a slot to fill.

So the runbook (short, imperative, read and acted on) is kept apart from the reasons behind it (for the
comparison, the review and the rules).

## The decisions

| Decision | Why |
|---|---|
| No people's names, dates or clock times of past events; names allowed only in the open questions; never in a gate | A runbook names roles. The open questions are the interview agenda, so the interviewer needs to know whom to ask. Gates become rules people approve, and a rule names a role. |
| A role not stated is "a responder"; "(assumed)" only where the records imply it, never as an approver | An assumed role reads like a recorded one; an assumed approver flowing into a guardrail is the worst outcome. |
| A number stays only if a future responder would act on it | Thresholds, waits and windows are conditions; how long something took in a past incident is not. |
| A step: one imperative sentence and a count, then only How, Before, Expect, Varied when they have something to say | A fixed short form stops the slot-filling; "not recorded" only for How, where the gap is worth seeing. |
| Checks first, then "Do not" steps, then the decision, then actions | A responder exits at the decision; the declines are the temptations during diagnosis. Checks may be reordered (every one still happened); actions and gates never move past each other. |
| A branch needs a stated condition, in the brief's words; otherwise a precedent, however many incidents took it | Incident count produced false branches and lost conditions. A padded condition ("and the error rate is low") was invented. |
| The decision step lists what responders saw for each precedent | Gives the responder something at the hardest step without inventing an "If"; the review can promote an observation to a condition. |
| Gates are whole (window, state, approval, wait) and of three kinds: only if; never, stated as a rule; declined, not a rule | These feed guardrails. "Never" needs a general prohibition or a recorded lesson; a one-off instruction ("do X, not Y") is a decline. |
| Two chained passes: write, then audit | One prompt of about forty rules fixed the rules targeted and broke others on each build. Writing and auditing are different jobs; the audit goes back to the brief and lists where the runbook does not match it. |
| No third pass that rewrites the runbook | It would be an author with no auditor. Invention is prevented in the writer; omissions are quick for the review. If invention recurs, a revise pass that may only delete. |
| Appendix A gives the why, without tags | Judging what could be automated is a later step. |
| Appendix D includes coverage by phase | Lets the comparison tell "no one took this step" from "the records don't show". |

## The models

**Write and audit**, from the same brief and prompts:

| | Sonnet / Sonnet | Sonnet / Opus | Opus / Opus | **Opus / Sonnet** |
|---|---|---|---|---|
| Runbook a responder reads | a one-incident "Do not", a gate window dropped, an invented shared step, a name | same | clean; better steps and Expect lines | **same as Opus / Opus** |
| Audit: names, times | many | none | none | some, then fixed by rule (none in gates) |
| Gate kinds right | yes | no | no | yes |
| Cost | lowest | medium | highest | medium |

The faults that reach a responder come from the writer, and Opus fixed in one build every writer fault
Sonnet repeated across three; Opus auditing was no better where it mattered. (Outputs v6 to v9.)

**The brief** (Opus, from the same Sonnet incident summaries, v12 against v13): the Opus brief kept each
incident's own sequence and the speakers and details the Sonnet brief dropped, and the runbook built from
it carried facts no earlier one had (a standby-in-sync check before failover, the alert thresholds, a stated
reason). One call per group.

**The incident summaries** stay on Sonnet: `summary-model-test.md`.

## Ways of working that came out of it

- **No prompt rule to fix a single output.** Two rules added for one misclassified gate moved the boundary
  each time. Fix only patterns seen across groups or builds; leave case-level errors to the audit and the
  review.
- **Judge against a checklist of known issues,** and blind where models compete. One build per pairing is
  a signal, not a verdict.

## Open

- **Generality:** everything was tuned on one group of four incidents with four causes. Build other groups
  unchanged before tuning further.
- **Scale:** at a hundred incidents, precedents and incident lists will need caps (show the most distinct
  precedents in full; give a count and a few identifiers). Not needed yet.
- **Not taken:** a code check that each count matches its incident list (it would be code counting).
