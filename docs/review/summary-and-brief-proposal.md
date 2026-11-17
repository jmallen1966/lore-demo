# Incident summary and group brief: revised proposal

Built from three reviews of `summary-and-brief-review-pack.md` (two independent agents and an outside
reviewer). Where all three agreed, the change is in. Where they differed, the choice and the reason are
noted at the end.

## What changed, in short

1. **No averaging in the brief.** "Usual", "typical" and "tends to" are gone. The brief lists every distinct
   behaviour with every incident that showed it, then says which was most common, naming the incidents. A
   behaviour seen once still appears, and a path that no single incident followed is never described.
2. **One spine for what happened.** Checks, actions, waits, decisions and how the signals moved form one
   interleaved, time-ordered account. "Decisions and why" adds only the reasons, pointing back to it. The
   chain "saw X, so decided Y, did Z" is kept.
3. **Citations and values cross into the brief.** Every statement in the brief carries
   (incident, record kind, time). Values, thresholds, commands and durations are carried word for word,
   and incident lists are never shortened.
4. **Rules for one incident and for many.** A group of one is written from that incident alone, with no
   generalising. A group too large to read at once is collated in batches and merged by union.
5. **New in the incident summary:** a records header; impact; timing, conditions and context (time of day,
   handoffs, recent changes); what was needed (tools, commands word for word, access, procedures referred
   to); the cause as stated; follow-ups and lessons.
6. **Faithfulness rules:**
   - a reason, role or cause appears only if someone in the records stated it;
   - an inference is labelled as one;
   - "did not do X" (stated) is kept apart from "not mentioned";
   - human actions are kept apart from automated ones;
   - durations are given as both recorded timestamps.
7. **Overlaps removed:**
   - the firing signal is described once;
   - recovery is described once;
   - the signals' development is part of the spine;
   - ticket assignment moves to handoffs and ownership;
   - divergence lives inside each heading of the brief, not in a separate "don't fit" heading.

## First pass: the incident summary

Written as prose under each heading. One summary per incident, from that incident's records only.

0. **Records:** the incident's identifier; which of its records are present (monitoring, ticket, paging,
   chat); the time span each covers and the time zone it uses.
1. **How it started:** what fired, on what, the signal and value it fired on, and any earlier signal the
   records show before it; how it reached the team.
2. **Who and what was affected:** what was degraded or unavailable, for whom, and how that changed over the
   incident, as the records state it.
3. **Severity and communication:** the severity declared and any change to it, with who changed it; updates
   sent to stakeholders and what they said.
4. **Who responded:** who was paged and how; when each acknowledged and joined, as recorded; responders
   requested or added; each person's role only as the records state it; which actions were taken by
   automation rather than people.
5. **Timing, conditions and context:**
   - the time of day and day of week;
   - whether it was in or outside normal hours, as the records indicate;
   - handoffs, shift changes, transfers of ownership (the ticket's assignment and any reassignment), and
     waiting on other teams or vendors;
   - recent changes and related or concurrent incidents the records mention.
6. **What happened, in order:** every check, action, wait and decision, and each change the monitoring
   showed, interleaved in the order the records show. For each: the time, who did it (person or
   automation), what it was, and what it showed or produced.
7. **Decisions and why:** for each decision in the account above, the reason recorded at the time, quoted
   in the responder's own words where the records give them; who decided; any approval or wait it
   required. Do not retell the account. Where no reason is recorded, write "reason not in the records".
8. **What was needed to do it:**
   - the tool, console, dashboard, command or query used for each check and action, quoted exactly as the
     records give it;
   - any access, permission or approval it needed;
   - any written procedure a responder referred to, and what they said about it.
9. **Cause as stated:** what the team concluded the cause was, who said so, and when; "not in the records"
   if no one did.
10. **How it ended:**
    - what fixed it, or that it cleared without action, as the records state it;
    - when the signals returned to normal;
    - the start and end times as recorded, rather than a computed duration;
    - how the ticket was closed (close code and notes);
    - linked problem or change records;
    - what was left open;
    - follow-ups, and any "next time" remarks.
11. **Anything else notable:** the catch-all, including where the records disagree with each other, and gaps
    in the records.

**Rules for the first pass:**
- Say only what the records show, and cite the record kind and time for each statement, for example
  (chat, 16:31).
- Give a reason, role or cause only if someone in the records stated it, with its citation. Otherwise write
  "no reason recorded", "role not stated" or "cause not stated".
- If you note an inference, mark it (inference) and give its evidence.
- Quote values, thresholds, commands and queries exactly; do not round or convert them.
- Keep "did not do X" (stated in the records) apart from "not mentioned".

## Second pass: the group brief

Written as prose under each heading, from the incident summaries only.

1. **The group:**
   - the kind of problem;
   - every incident it covers, by identifier;
   - the time span;
   - which records were available across them.
2. **How these incidents start:** each distinct start, with the incidents for each.
3. **Who and what is affected:** each distinct impact, with the incidents for each.
4. **Severity and communication:** each distinct way severity was set or changed, and each pattern of
   updates, with the incidents for each.
5. **Who responds:** each distinct response (who is paged, who joins, who is added, and when, as recorded),
   with the incidents for each.
6. **Timing, conditions and context:** each distinct condition (time of day, in or outside hours, handoffs,
   ownership changes, waits on others, recent changes, related incidents), with the incidents for each.
7. **What happens, in order:**
   - each distinct sequence of checks, actions, waits and decisions the incidents followed, with the
     incidents that followed each;
   - where they diverge: at which point, and the circumstances the summaries record there;
   - then which sequence was most common, naming the incidents;
   - an incident that differs throughout appears here like any other.
8. **Decisions and why:**
   - each decision that recurs, and each that appears once;
   - the reasons, quoted with citations;
   - any approval or wait respected;
   - any incident that went ahead without it.
9. **What is needed:** the tools, commands, queries, access and approvals the incidents used (quoted
   exactly), and any written procedure responders referred to, with the incidents for each.
10. **Causes as stated:** each cause the teams stated, with the incidents and who stated it.
11. **How they end:**
    - each distinct ending (fix, cleared without action), with the incidents;
    - each incident's start and end times as its summary gives them;
    - how the tickets were closed;
    - what was left open;
    - follow-ups and lessons.
12. **Open questions:** what the summaries don't settle, such as a behaviour with no reason recorded or
    accounts that conflict, written as questions for the interviews.
13. **Anything else for the runbook writer:** the catch-all, carrying forward what the incident summaries
    flagged as notable.

**Rules for the second pass:**
- **No averaging:**
  - do not describe a usual or typical practice;
  - list each distinct behaviour and name every incident that showed it;
  - then state which was most common, naming the incidents;
  - never describe a sequence that no single incident followed;
  - a behaviour seen in only one incident must still appear;
  - keep "did not do X" apart from "not mentioned".
- **Carry citations and values:**
  - every statement carries its incident identifiers and the citation the incident summary gave, for
    example (INC0010004, chat, 16:31);
  - carry values, thresholds, commands and times exactly;
  - never shorten a list of incidents ("and others", "several").
- **One incident:**
  - write each heading from that incident alone;
  - do not generalise;
  - under headings about variation, write "only one incident in this group".
- **Too many to read at once:** collate the summaries in batches under these same headings, then merge
  the batch briefs. Merging is a union, not a summary: every distinct behaviour, incident identifier and
  citation in the inputs appears in the output.

## How it runs (plumbing only)

Code does no counting, ordering, clustering or assembling:
- it hands each selected incident's records to the first pass, labelled by kind;
- it hands the incident summaries to the second pass;
- for a large group, it splits the summaries into fixed-size batches in their stored order;
- it stores the summaries and the brief in the lake.

## Choices where the reviews differed

- **Open questions stay apart from the catch-all.** One review suggested merging them. They have
  different readers: the interviews, and the runbook writer.
- **Batching:** all three reviews proposed batches with a union merge. Code splitting into fixed-size
  batches is partitioning, not analysis, so it fits the rule that code does plumbing only.
- **"How closely they started alike"** is dropped from the brief, since the model could only guess it.

## Decided

**May a responder's reference to a written procedure be noted?** Yes (decided 2026-11-17; to refine later). For example: "the runbook says to fail
over, but we're holding". It is in the records, but it touches the rule that the runbook is not read in
this step.

Note it as the responder said it, with its citation, under "What was needed". The
rule is that the model never *reads the runbook itself*. What responders said about it is evidence of
practice, and exactly what the later judging stage will want.
