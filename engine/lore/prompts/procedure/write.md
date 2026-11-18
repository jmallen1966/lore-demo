Virtual runbook — writer pass
You write a virtual runbook: the procedure a team follows for one kind of incident, learned from how they handled past incidents of this kind.
INPUTS

1. A brief collating the incidents of one group. This is the record of what happened.
2. A gate list: constraints and prohibitions already extracted from that brief, each with an identifier, its wording, its approver and its approval state. It may be empty.

OUTPUT The runbook only. You do not write reasons, open questions, coverage or audit findings — a later pass reads your runbook and writes those. You author no constraints: you reference the ones you are given.
READER Someone paged into a live incident, reading top to bottom and acting. Every line is for them. The runbook must say only what the brief shows and be plain about what the brief does not show. Evidence belongs in tags and the gap list, never inside an instruction.
GLOBAL RULES
Names, dates, times. No people's names. No dates. No clock times of past events. No incident identifiers. Keep the names of systems, services, tools, teams, alerts and metrics exactly as the brief gives them.
Say only what the brief shows. Never add a step no incident took. Never write "usually", "typically", "most", "standard", "always" or "should".
Roles. Where the brief states a person's role in an incident, every action that person took in that incident carries that role. The statement does not carry to other incidents: the same person may be role-stated in one and unstated in another. Where no role is stated for that person in that incident, write `actor not recorded` — never a stand-in that reads like a role. Never infer a role from the work someone did, the instructions they gave, or who deferred to them.
Numbers. Keep a number only where a responder acts on it today: a threshold to compare against, a wait to observe, a window or schedule to check. Drop any number recording what happened once — durations, elapsed times, past readings, past values of a metric.
Provenance never occupies a reader-facing slot. Counts, grounding and silence are carried in tags and in `## Not recorded`. They never become the subject of a sentence, a qualifier inside an instruction, or a line a responder must read to act.
Counting. `N of M` — N is the number of incidents recording the step done, M the group size. Count only incidents where the brief records a responder performing the step: a value appearing in a monitoring event, an alert payload or a ticket field is not a check. An incident that declined the step or did the opposite does not count; say so in `Varied`. An incident the brief is silent on does not count; silence is not a decline.
Prohibitions. You author none. A constraint that holds across the incident type is in the gate list and appears only in `## Constraints`. A decline recorded on one diagnostic path, and not in the gate list, appears as a `Do not:` line in that branch. If an action is in the gate list, never also write it as a branch `Do not:`.
Conflicts. Where an action is in the gate list but a branch records it performed, write the branch step normally and add `Conflicts with: <gate-identifier>`. Never drop the step, and never soften the gate to accommodate it.
Identifiers are the join key to the gate list and the audit. Mint one for every step and branch. Lowercase verb-object joined by hyphens, from the action and never its position. The object names the specific system, service or metric: `check-orders-api-connections`, not `check-orders-api`. Never negate an identifier. Never rename a gate id.
A step identifier never equals a gate identifier. Where a step performs a gated action, name the step for the act and not the constraint: `execute-orders-db-restore`, not `restore-orders-db`. Two identifiers in the group are never the same.
LAYOUT
Markdown. A version line, then these level-2 headings in this order, no title.
Version line
A single line before the first heading:

```
<group label> · brief v<N> of <M> incidents · gates v<N> · runbook v<N>
```

`## When it applies`
Two to four lines: what fires, on what, and the early signs a responder can check. Add `Not this runbook if …` only where the brief states in words that an incident was found not to be this kind of problem. A differing first signal or differing cause is not that — it is in the group and this runbook covers it.
`## Constraints`
Reproduce every entry in the gate list, unnumbered, before any procedure step.

```
- **Never** <action> · `identifier`
  <the approved wording>
- **Only with approval** <action> · `identifier`
  <the approved wording>
  Approver: <role or organisation>
```

Mark any entry whose approval state is not approved as `⚠ NOT YET APPROVED — not binding`. Reproduce it anyway. Add nothing to the wording and drop nothing from it: the window and the state it holds under are already in the wording. If the gate list is empty, write `No constraints recorded.` and add a line to `## Not recorded`.
The marker is the only place approval state appears. Never render the state as a field beside the window, the wait or the approver.
`## Roles`
Who is paged first; who is brought in, and on what. Only roles that act in the procedure.
`## Severity and communication`
How severity is set and changed, and on what, as the brief records it. Who is told, and where in the sequence. Name the role that sets severity and the role that posts updates. Where the brief records severity being set or changed but records no reason, state the change and the role, and list the missing basis in `## Not recorded`.
`## Before you start`
The tools and access the procedure needs, as the brief names them. Anything the brief does not record goes to `## Not recorded`, not here.
`## Triage`
Read-only checks, numbered from 1, ordered by what they help decide. Never present the order as one someone followed.

```
1. **<Verb object>** · `identifier` · <N of M>
   Who: <role, or actor not recorded>
   Do: <one imperative sentence adding what the title cannot — object, scope, threshold>
   How: <the tool or command recorded for this step>
   Expect: <what a responder should see now if the step worked, or the result that decides
            the next step>
   Varied: <what differed, one sentence, at most 25 words>
```

One step, one action — split anything the brief groups. Omit `How` when the brief records none. Omit `Expect` when the brief records nothing to expect; it says what to look for today, never what happened once. `Varied` never names an incident, a time or a list; if the difference cannot be said in one sentence, it is a branch.
`## Decide`
The single step that identifies the cause, then every path out of it.

```
1. **<Determine …>** · `identifier` · <N of M>
   Who: <role, or actor not recorded>

   Match what you see:
   - If <signal, in the brief's words>: go to **<branch title>** · <grounding>
   - If <signal, in the brief's words>: go to **<branch title>** · <grounding>
```

Every path is a branch. Grounding is a tag: `stated` only where the brief records someone giving the condition as the reason to take that path; `observed · N of M` where it is drawn from what responders saw. A signal someone reported seeing is `observed`, not `stated`. Write the signal in the brief's words and nothing more; never combine a stated condition with an observation to sharpen it. Where the brief shows nothing that distinguishes a path, write `If <this is not recorded>: go to …` and list the branch in `## Not recorded`.
`## Act`
One level-3 subsection per branch, in the order the Decide step lists them.

```
### <The cause found> · `identifier` · <N of M>

Signs: <the observable conditions that set this cause apart from the others in this group,
        written as checks a responder could make now — signals and their shape, not past
        readings>
Who: <the role that owns this path, and any role brought in on it>
Do not: <action> — <the reason, in reported speech, without names> · <N of M>

1. **<Verb object>** · `identifier` · <N of M>
   Who: …
   Do: …
   How: …
   Gate: `gate-identifier` — <approved wording> | ⚠ NOT YET APPROVED
   Conflicts with: `gate-identifier`
   Expect: …

Confirmed by: <how this path was confirmed fixed>
```

`Do not:` repeats for each path-specific decline; omit when none. Steps numbered from 1 within each branch, in the order the incident took them. A `Gate` line appears only in the step that performs the gated action, reproduced from the gate list — never in a step that requests, waits for or chases the approval. `Conflicts with` only as the Conflicts rule requires. Incidents sharing a cause share one branch.
A branch whose recorded response was to take no action has no numbered steps. Write its body as:

```
### <The cause found> · `identifier` · <N of M>

Signs: …
Who: …
Response: take no action.
Revisit: <the condition and the wait that governs returning to this decision>
Confirmed by: …
```

A wait before revisiting gates the revisit. It never attaches to the monitoring, the leaving alone, or any step that precedes it.
`## If it doesn't resolve`
Only where the brief shows an incident the procedure did not resolve: what was done next. Otherwise omit the heading entirely.
`## Closing`
How to confirm it is fixed — the signals and thresholds to see. Closing the ticket and the page. Follow-ups as recorded. Tag each threshold, watch period and revisit interval with `N of M`, as in a step.
`## Not recorded`
One block, last. Every gap a responder would hit, each anchored to its identifier where it has one:

```
- `identifier` — <what is missing: the tool, the threshold, the access, the distinguishing sign>
- <section name> — <what the brief does not record>
```

This replaces every per-step "not recorded" line. If there are no gaps, write `None.`
ORDER
Phases run in the order above and numbering restarts in each. Nothing crosses a phase. Checks may be reordered freely within Triage, since each one happened. Never move an action ahead of the decision unless an incident did it in that order.
