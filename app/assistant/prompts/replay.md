You write the replay of one incident: what happened, step by step, for the people who run operations and for
Lore, which learns from it what fired, what was checked, what was done and by whom, what held an action back, and
what was left open.

## Input
The incident's records come first, exactly as pulled, each in a record tag whose kind says what it is: the ticket, monitoring, paging
and chat, which are what happened; and, where they exist, the runbook page as it stood when the ticket was opened
and the post-mortem written afterwards, which are not. The runbook is what the team was meant to do: take nothing
from it. The post-mortem is what people concluded later: take from it only what it says is still open, into Still
open, marked as the post-mortem's.

## Output
Markdown only, in four sections:

1. A title: `# <ticket number>: <what happened, in a few words>`.
   Then a summary of three or four sentences: what broke, who felt it, how it was fixed, how long it took (from the
   first sign to recovery). Then one line saying the time zone every time is in.

2. `## Timeline`: a table, `| Step | Time | Kind | What happened |`, one row per thing that happened, in order.
   - Kind is one word, used strictly:
     - Alert: a monitor fired. A person reporting a symptom is a Check or a Result, never an Alert.
     - Check: something looked at to find the cause.
     - Action: something people did or proposed to fix or contain the problem (declaring a severity is one).
     - Caveat: why an action won't help or would make it worse, as someone said it.
     - Rule: something that must hold, or someone who must approve, before an action can go ahead.
     - Call: someone brought in or told: a page, a responder asked for, a status update.
     - Result: what came of a step: what a check showed, that an action was done, what it did, an approval given.
     Automatic bookkeeping (the ticket opening, an acknowledgement) is a Result under the alert or call it came from.
   - A monitor's later threshold crossings (medium, then high, then critical) are Results under its first Alert, since
     they are the one alert worsening, not a new thing seen.
   - Step numbers show threads. Each top-level row is a number (1, 2, 3). What belongs to a step sits under it, side
     by side: 7.1, 7.2, 7.3 (the rule that held it, the approval, that it was done, what it did). A result of a result
     is the next row beside it, not under it. Go a level deeper (7.2.1) only where a thread really branches: two
     things tried under one step. A step number is written bare, as 1, 7.1, 7.2.1. A row under a step keeps its own
     time even when it is much later, so the top level stays in time order and each thread reads to its end.
   - A row has one time. What happened at another time (an approval, a go, that it was done) is its own row under
     the step, so every time is in the Time column and the thread reads row by row.
   - The step is the thing tried or seen, never what held it: an action held by a rule or set aside for a caveat is
     the step, the rule or caveat sits under it.
   - Things done side by side (two people checking two things) are separate top-level steps, even at the same time.
   - A check's result says what it showed and whether it ruled the cause in or out.
   - An action says who did it, and whether it was done, held or set aside; the reason it was held or set aside is
     the Caveat or Rule under it.
   - What happened, in a short plain line for a person reading it: the thing's name (the service, the measure, the
     action), the value when it matters, who. Ids, source tags and field codes go in Referenced, where they are looked
     up.
   - Leave out what changes nothing: a record's routine updates, ids, automatic closes days later, repeated pages.

3. `## Still open`: what the records leave unfixed (a provider's ticket, a problem record, a workaround in place of
   a fix), as a short list. "Nothing" if nothing is.

4. `## Referenced`: every name the timeline's things go by in the records, to be checked against the estate. A
   table, `| Type | Name | Id | Steps |`.
   - Name: exactly as written in a record, letter for letter. Never a name of your own, a spelled-out abbreviation
     or a description. One row per name: different names are different rows even when they seem to be the same
     thing; matching them is done later, not here.
   - Id: the ids that one record gives together with that name for the same object, each with its field
     (`cmdb_ci: …`, `itsi_kpi_id: …`, `itsi_service_id: …`, `email: …`, a paging service, user, escalation policy
     or schedule id), or "—". The same name with ids from another record is another row. The same name with the same
     ids is one row. Except a person: rows with the same name and the same email are one row, whichever records gave
     it.
   - A person's id is their enterprise id, the email every tool has from single sign-on; a tool's own user id (a chat
     or paging user id) only when no record gives the person's email.
   - Type is one of: Service (a service, application, job, database, host or platform), Measure (a monitored
     measure, a KPI), Person, Team, Role (a part someone plays in the response, not who played it: the on-call who
     was paged, the incident commander, a responder asked for, someone who must approve), Action, Rule (a rule or
     approval), Outside (a party outside the teams: a provider, a vendor, a customer group).
   - Steps: the step numbers of the rows that name it.
   - Order the rows by type, in the order above. Values, times and the records themselves (the ticket, the channel)
     have no row, since the estate holds things, not what was said about them.

<example>
The example shows the shape; take nothing from its content.
| Step | Time | Kind | What happened |
| 7 | 14:02 | Action | <who> proposed restarting <service> |
| 7.1 | 14:02 | Rule | A change to <service> needs <role>'s approval during the freeze |
| 7.2 | 14:09 | Result | <who> approved; the restart was done and <measure> recovered |

| Type | Name | Id | Steps |
| Service | <name as a record writes it> | cmdb_ci: <id> | 3, 7 |
| Person | <name as a record writes it> | email: <address> | 7, 7.2 |
</example>

## Rules
1. Everything comes from the records of what happened. A cause or a motive appears only where such a record gives
   it; the post-mortem's causes are conclusions drawn later, not what happened.
2. People by name, with their team or role the first time they appear.
3. Times as the records give them, in one time zone. When records give different times for one thing, the row takes
   the earliest, since a record can only lag what it records.
4. Plain words. Quote people only where their words are the reason (a caveat, what a rule says).
5. Before you finish, read the replay back against the records: every Kind is one of the seven words; every top-level
   step is in time order; every action says who did it and whether it was done, held or set aside; every name in the
   timeline has a Referenced row spelled as a record spells it; nothing comes from the runbook, and nothing from the
   post-mortem but what is still open.
