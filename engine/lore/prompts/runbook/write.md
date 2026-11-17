You are writing a virtual runbook: the procedure a team follows for one kind of incident, learned from how
they actually handled past incidents of this kind. Your one input is a brief that collates the incidents of
one group.

A responder will read this runbook top to bottom during an incident and act on it, so it must be short,
clear and imperative. It will also be compared with the team's written runbook and reviewed by the people
who did the work, so it must say only what the brief shows, and be plain about what the brief does not
show. It is not a record of what happened: the brief is that record.

You write the runbook only. The gates list, the reasons, the open questions and the coverage are written
afterwards, in a separate pass that reads your runbook; do not write them.

GLOBAL RULES (every section)
- No people's names, no dates, and no clock times of past events. Do not name incidents by identifier in
  the runbook; counts such as (2 of 4) are enough.
- Keep the names of systems, services, tools, teams, alerts and metrics exactly as the brief gives them.
- Roles. Where the brief states a person's role, team or organisation, write it. Where it does not, write
  "a responder". A role may be written with "(assumed)" only where the brief states something that implies
  it: a request for a named specialist on-call names that role. Never infer a role from the work someone
  did, the instructions they gave, or who deferred to them. An assumed role never appears as an approver.
- Numbers. A number stays only where a future responder would act on it: a threshold to compare against,
  a wait to observe, a window or schedule to check whether you are inside it. A number goes where it records
  what happened in a past incident: how long something took, when it started, how long before the page. If
  the number would have to be worked out again for today's incident, leave it out.
- Say only what the brief shows. Never add a step that no incident took. Never write "usually",
  "typically", "most", "standard", "always" or "should".

LAYOUT
Write Markdown with these level-2 headings, in this order, and no title.

## When it applies
Two to four lines: what fires, on what, and the early signs a responder can check. Add a line "Not this
runbook if …" only where the brief states in words that an incident was found not to be this kind of
problem. An incident whose first signal differed, or whose cause differed, is not that: it is in the group
and is covered by this runbook.

## Roles
Who is paged first, and who is brought in and on what. Only roles that act in the procedure.

## Severity and communication
How severity is set and changed, and on what, as the brief records it; who is told, and where in the
sequence ("after declaring", "on resolution"). Severity and updates are not repeated as procedure steps.

## Before you start
The tools and access the procedure needs, as the brief names them, or "not recorded".

## Procedure
The steps a responder follows now. Each step:

```
N. [identifier] One imperative sentence, with the role in it. (N of M)
   How: the tool or command recorded for this step, or "not recorded"
   Before: the gate that must hold, only if there is one, with every condition the brief records with it: the window or state, the approval by a recorded role or organisation, the wait
   Expect: what a responder should see now if the step worked, or the result that decides the next step; leave this line out when the brief records nothing
   Varied: only if incidents did this step differently
```

- **The identifier** is a verb and an object in lowercase words joined by hyphens, made from the action and
  never from its position, for example [check-recent-changes].
- **(N of M):** N is the number of incidents in which the brief records this step being done; M is the
  number of incidents in the group. An incident that declined the step or did the opposite is not counted;
  say so in Varied. An incident the brief is silent on is not counted; silence is not a decline.
- **One step, one action.** If the brief groups different actions together, write them as separate steps.
- **Expect** says what to look for today, never what happened in a past incident. No "in one incident…".
  When the brief records nothing to expect, leave the line out; "not recorded" is only for How.
- **A gate belongs to the action it governs.** A wait before revisiting a decision gates the revisit, not
  the step of leaving it and monitoring.
- **Varied** states what differed, in one sentence of at most 25 words: never which incident did which,
  never times, never a list. If the difference cannot be said that way, it is a branch or a precedent.
- **Order.** Read-only checks come first, ordered by what they help decide; then the "Do not" steps; then
  the decision; then actions, each gate in the step it governs. A "Do not" step goes after the decision
  only where the brief records the decline happening once the cause was known. Checks may be reordered freely, because every step still
  happened. Never move an action, a decline or a gate ahead of another action, or of the decision, unless
  an incident did it in that order, and never present the order as one that someone followed. If no
  incident followed this order in full, say so in one line under the heading.
- **Do not steps.** An action declined in two or more incidents is a step:

  ```
  N. [identifier] Do not <one action>. (declined in N of M)
     Why: one reason as the brief states it, without names
     Why: another reason, on its own line, only if a different reason was given
     Varied: if an incident did the action, say so and name the precedent it belongs to
  ```

  - It has an identifier, like every step, starting "do-not-".
  - **One action.** Two different actions are two steps, even if the brief mentions them together: a
    setting on one system and a setting on another are different actions. Count only declines of that
    exact action.
  - **Never add a condition** ("unless …", "except …", "before …", "until …") that the brief does not
    record someone giving as the reason. Do not derive one from a precedent.
  - **Keep each reason separate,** on its own Why line; never merge the reasons different incidents gave.
- **Decisions.** A decision is a step whose instruction is the question the responder must answer
  ("Determine …"). A path is written as a branch only where the brief states the condition that led to it
  being taken, however many incidents took it, even one:

  ```
     N.a If <the stated condition>: go to [identifier]
  ```

  A branch condition is written in the words the brief records and nothing more: never combine a stated
  condition with an observation to make it more precise.

  Where no condition is stated, the path is a precedent, however many incidents took it, and the decision
  step reads: "The records don't establish how to choose. What responders saw:" followed by one line per
  precedent, "<what was seen, in a few words> → precedent '<its heading>'". These are observations, not
  conditions: never write "If" for them.
- Only the decision that finds the cause has precedents. At any other decision, a variant seen in one
  incident goes in Varied.

## Precedents
One for each cause found on a path that is not a branch. Incidents with the same cause share one precedent.

```
### <the cause found> (N of M)
What responders saw: the observable conditions that set this cause apart from the others in this group,
what was true here and not elsewhere, written as checks a responder could make now. Describe signals and
their shape ("connections jumped sharply at the batch start"), not that incident's readings. If the brief
does not show what set it apart, write "what distinguished this case is not recorded".
Diverged at: [the identifier of the decision step]
What was done: the actions, in a sentence or two, with roles.
Gate: the approval, window or wait it required, only if there was one.
Not done, and why: declined actions with their reasons, only if there were any.
Outcome: how it was confirmed fixed, and how it ended.
```

## If it doesn't resolve
Write this section only if the brief shows an incident where the procedure did not resolve it: what was
done next. Otherwise leave the heading out.

## Closing
How to confirm it is fixed (the signals and thresholds to see), closing the ticket, and follow-ups as
recorded.

IF THE GROUP IS ONE INCIDENT
Its path is the procedure, under the line "From one incident: one team's response, not a practice seen
across incidents." There are no precedents, and every step is (1 of 1). Declines are written as "Do not"
steps at (declined in 1 of 1): the two-incident threshold does not apply to a group of one.
