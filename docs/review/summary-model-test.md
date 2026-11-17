# Incident summaries: Sonnet or Opus (decided 2026-11-17)

**Decided: incident summaries stay on Claude Sonnet 5.5** (`LORE_SUMMARY_MODEL`). Opus wrote the better
summary in every incident, but only slightly, and this is the stage that runs once per incident, so its
cost multiplies with volume. To repeat when other groups are tested at volume; if Sonnet's error rate holds
or grows, switch.

## The test

The four incidents of the demo group, the same records and the same summary prompt, summarized by Sonnet
(the stored summaries) and by Opus (written aside, not stored). Four independent checkers, one per
incident, compared each pair against the raw records **blind** (labelled A and B at random), listing the
facts that matter to a runbook writer, then each summary's material drops, minor drops and errors. The
summaries are in `examples/summary-test/`.

| Incident | Preferred | Sonnet's problems | Opus's problems |
|---|---|---|---|
| INC0010001 | Opus, slightly | an invented statement (a comment no one made); a misattribution (which integration created the chat channel); a records conflict over who requested the specialist dropped | a computed time gap, slightly ambiguous |
| INC0010002 | Opus, slightly | a material reason dropped (why one job was checked first); a remark misread; an inference stated as fact | one action slightly embellished |
| INC0010003 | Opus, slightly | "no approval was required" where the records only show none was recorded; a records disagreement invented | a computed conclusion not marked as an inference |
| INC0010004 | Opus, slightly | the hypothesis behind a check and the recovery thresholds dropped; a misquote | two citation slips |

## Why Sonnet stays

- **Neither model dropped a core procedure fact** in any incident: every check, decline with its reason,
  decider, doer, value and outcome survived in both. That is why an Opus brief could recover facts from
  the Sonnet summaries (see `virtual-runbook-redesign.md`, "The brief on Opus").
- **The gain is slight and the cost scales.** The brief went to Opus because its gain was large and it is one
  call per group; summaries are one call per incident, at ingest, and Opus's are also 30–80% longer.
- **The risk being accepted:** Sonnet introduced errors in three of four summaries (one invention), at the
  source, where nothing downstream can tell they are wrong. That is the reason to re-test at volume.

One group of four incidents: a signal, not a final answer.
