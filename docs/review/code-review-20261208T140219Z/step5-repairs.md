# Step 5: code that repairs the model's answer

The rule: code ingests, checks, stores, merges and tallies; a judgement is the model's or a person's; a check flags,
it never fixes. Four places were named by the reviewers. Read on 2026-12-08, after steps 1–4.

**Built 2026-12-08** as proposed below, the two chains having gone: `gateway.ask(..., check=)`, `estate_build._problems`
and the flags in `match`, `references._problems` and `_things` (replacing `_repair`).

## What the real lake holds today

Five incidents, each with `replay.md`. No `graph.json`, no `replay.json`, no `similarity.json`. One runbook.

So two of the four places sit in code that cannot run on the current data:

- `source_extract.run` (extract → merge → group → guardrails → forks → render → statement). `incident_graph.pull`
  replaced it: one call writes `replay.md`. Nothing calls `run` but its tests. The forks sort and the whole
  `similarity` module (step 4 moved it; its `restate` would have crashed on an undefined name until then) live here.
- `runbook_merge` (the Capture tab). `queue`, `match`, `merge` all start from `graph.json`, which nothing writes since
  the incident graph went. For today's incidents every match raises "no graph yet". The screen still loads
  because `/api/merge` lists the queue and the one runbook.

**Ruling needed before building anything here:** are these two chains coming back (a replay.json pipeline; a merge
that reads something other than graph.json), or do they go the way of step 1? If they go, two of the four repairs go
with them and step 5 is two small changes. If they stay, they are rebuilt on the shape below when they are rebuilt.

## The four places

### 1. `source_extract.forks`: the model is asked to order the forks, then code sorts them

`prompts/summarize/forks.md` ends "List the forks in the order the incident reached them"; the code then sorts by
the first act each fork rests on. Both do the same work; when they differ, the model's order is thrown away without
a word. Order by first act is a fact derived from the model's own labels (`acts`), so it is code's to compute. The
honest version is one of the two, not both: the sort stays, the sentence comes out of the prompt (your words; your
edit). Moot if the pipeline goes.

### 2. `runbook_merge.match`: three silent overrides of the model's match

After the model says which runbook node each incident node is, code: forces the Trigger onto the runbook's Trigger;
nulls a `runbook_node` whose type differs from the incident node's or which the model used twice; writes a row
"not matched" for an incident node the model skipped. The record keeps only the result; the model's answer and the
reason it was set aside are gone, and the person approving the merge never sees that a match was dropped.

The Trigger rule is the runbook's shape (one Trigger per runbook), so code's. The other two are checks that became
fixes. Moot if the merge goes; if it stays, it takes the shape below.

### 3. `estate_build.match`: already the right shape, with three silent corners

This is the model for the rest: the model matches the open records, code checks (every id once, only open ids, joins
only to standing groups), re-asks once with the problems listed, and what is still unplaced is stored
`sure: False, reason: "the AI didn't place it", by: "code"` for the person. Three corners still fix silently after
the retry: an id in two groups (the first group keeps it), a join to a key that does not exist (becomes a new group,
reason unchanged), a join a person had forbidden (un-joined, reason unchanged). Each should set `sure: False` and
say why in `reason`, so it lands in "Needs you" like the others. Small.

### 4. `references._repair`: mostly flags, one fix, and no retry

Step 1 of the references ("ids to graph") is by code by design: names whose ids land on one graph thing are one
thing. `_repair` enforces that fact over the model's grouping, which is code applying a code-made fact, the same as
"existing groups stand" in the estate. Then it flags: names the model mixed across two graph things become their own
group `sure: False`; names the model left out become singletons `sure: False, why: "left out by the AI"`. Those are
flags in the rule's sense.

The fix: when the model's group holds one graph-placed name plus others, code joins the others onto the graph
thing's group and takes the model's `sure` and `why` as that group's. The model's judgement is adopted without being
asked about the join as such. And unlike the estate there is no retry: a problem goes straight to the person.

## Proposal: one shape, in the gateway, used by every synthesis step

`gateway.ask(job, task, ..., check=fn)`: when `check(reply)` returns problems, the task is sent once more with
"## Your last answer was wrong" and the problems, as `estate_build.match` does by hand today; the second reply is
returned with its problems, never a third call. Then, in each module:

- **estate_build.match**: move its retry loop onto `check=`; the three silent corners set `sure: False` with the
  problem in `reason`. Behaviour otherwise unchanged.
- **references.make_groups**: `check=` with the four problems (a row twice, a row left out, a group mixing two graph
  things, a graph-placed row grouped with others); then the groups are stored as the model gave them, the ids groups
  standing, every remaining problem on its group as `sure: False, why: <problem>`. `_repair`'s join-onto-the-graph-thing
  goes: a model group that still straddles a graph-placed name after the retry is kept as the model's group, flagged,
  for the person to agree or move names (the screen already does both).
- **runbook_merge.match** and **the forks sort**: only if their chains stay. The match would keep each row's model
  answer as `said` beside the applied `runbook_node`, with `problem` when they differ, after one retry.

Cost: one extra model call on a wrong first answer, which the estate already pays. What changes on the graph: nothing
by itself; what changes on the screens: a few more unsure rows that were being settled by code.

Not in this step: `references._thing_type` picking a type by majority vote (a label for the list, not a decision),
`estate_build.decide`'s long boolean (readability, step 6 if anywhere).
