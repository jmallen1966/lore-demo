# Review pack: incident summary and group brief

## What we are trying to achieve

Lore learns how an on-call team actually handles a kind of incident, from the records its past incidents
left behind, and turns that into a **virtual runbook**: the team's procedure as practised, with its
branches, decisions and their reasons. That runbook is later judged against the team's written runbook
and confirmed in interviews with the people who did the work.

This step produces the **prework for the runbook writer** (a model, in a later step). It must hand the
writer everything it needs to write the procedure as practised, and must not lose information along the
way.

## Where this step sits

1. **Ingest (built).** Each incident's four records are pulled into one folder:
   - the monitoring alert or episode, with the events grouped into it;
   - the ITSM ticket: fields, work notes, stakeholder comments, activity history, close code and notes,
     and linked problem and change records;
   - the paging record: trigger, notifications, acknowledgement, responders, notes, status updates and
     resolution;
   - the chat channel: all its messages.
2. **Grouping (built).** Incidents that started alike are grouped by similarity. A person picks a group
   and ticks which of its incidents to use.
3. **This step (being designed): two model passes.**
   - **First pass, per incident:** a model reads that incident's records and writes its summary as
     structured prose (headings written as paragraphs), plus a catch-all, so nothing is missed.
   - **Second pass, per group:** a model reads the incident summaries and collates them into one
     **brief** for the runbook writer.

## Decided constraints

- **Models do the summarizing and collating.** Code only collects the records, hands them to the model
  and stores the results. No code-computed counts, order, timing or clustering in this step: the decision
  was that it would give false precision and muddy the process.
- **The prompts are generic.** They name kinds of record (monitoring, ticket, paging, chat), never a
  product, and never anything from the sample data. The design must work for any tools, many kinds of
  incident, and groups from one to hundreds of incidents.
- **Only what the records show.** Write "not in the records" rather than guess. Cite the record kind and
  time behind each claim, for example *(chat, 16:31)*.
- **No written runbook in this step.** It is read only at the later judging stage. No answer key or
  expected outcome is ever shown to a model.
- **Out of scope for the brief:** formal branches with conditions, guardrail proposals and the comparison
  with the written runbook. Those are the runbook writer's job and later stages.

## First pass: the incident summary

Each heading is written as a paragraph or two of prose.

1. **How it started:** what fired, on what, what was seen first, how it reached the team.
2. **What the monitoring showed:** early signals before the alert, how they developed, when each returned
   to normal.
3. **Paging and who was involved:** who was paged and how, how quickly they acknowledged, responders
   requested or added, who joined and in what role, the ticket's assignment and any reassignment.
4. **Severity and communication:** the severity declared and any change to it, priority changes, and
   updates sent to stakeholders.
5. **What they checked:** what was looked at, what each check showed, what it ruled in or out.
6. **What they did, in order:** each action, who did it, the result.
7. **Decisions and why:** the choices made, including not acting, holds, waits and approvals; who decided,
   the reason given, the circumstances at the time.
8. **How it ended:** what fixed it, or whether it cleared on its own; recovery as the signals show it;
   how long it lasted; the close code and close notes; linked problem or change records; anything left
   open.
9. **Anything else notable:** the catch-all, including where the records disagree, and gaps in the
   records.

## Second pass: the group brief

Written as prose, collating the incident summaries. Wherever incidents differ, the brief **names which
incidents did what**: the runbook writer needs that detail to form branches, so it must not be averaged
away. It says only what the summaries show, names the incidents behind each point, and writes "not in
the records" rather than guessing.

1. **The group:** what kind of problem this is, which incidents it covers, the time span, and how closely
   they started alike.
2. **How these incidents start:** the usual trigger and early signals, and the variations.
3. **Who responds:** the roles usually involved, how paging and escalation typically go, who gets pulled
   in, when and why.
4. **Severity and communication:** how severity is usually set and when it changes, and who is told what,
   when.
5. **What the team checks:** the usual checks, what each tends to show, what they rule in or out, and
   which checks only some incidents ran.
6. **What the team does, in order:** the usual sequence of actions. Where incidents diverge, what each did
   differently and the circumstances that seemed to lead to it.
7. **Decisions, holds and approvals:** recurring decisions, including choosing not to act; approvals or
   waits respected; the reasons and circumstances; and any incident that went ahead without one.
8. **How they end:** fixes that worked, attempts that didn't, how long recovery took across the group,
   how tickets were closed, and what was left open.
9. **Incidents that don't fit:** any incident handled noticeably differently from the rest, and how.
10. **Open questions:** what the summaries don't settle, written as questions for the interviews.
11. **Anything else for the runbook writer:** the catch-all, carrying forward what the incident summaries
    flagged as notable.

## What we want from the reviewer

Pressure-test both heading sets against the goal (complete, faithful prework for writing a virtual
runbook), within the decided constraints above.

1. **Gaps:** what will the runbook writer need that neither pass captures? What in the records would fall
   between the headings?
2. **Overlap and order:** headings that will produce the same content twice, or an order that makes the
   model repeat or split things awkwardly.
3. **Information loss:** where the second pass is most likely to average away, drop or blur detail, and
   how the headings or instructions could prevent it.
4. **Faithfulness:** where a model is most likely to invent (reasons, roles, timings, "usually"), and what
   wording in the instructions would curb it.
5. **Scale:** does the two-pass design hold for a group of one incident, and of a hundred? What should the
   second pass do when a group is large?
6. **Your top five changes, ranked,** with the exact wording you would change.
