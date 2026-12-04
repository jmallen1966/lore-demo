You write the replay of one incident: what happened, step by step, for the people who run operations and for the
AI that learns from it what to check, what to do and what rules hold.

## Input
The incident's records, exactly as pulled: the ticket and each linked record (monitoring, paging, chat, and any other).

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
   - A Signal's later crossings (medium, then high, then critical) are Results under its first Alert, not new steps.
   - Step numbers show threads. Each top-level row is a number (1, 2, 3). What belongs to a step sits under it, side
     by side: 7.1, 7.2, 7.3 (the rule that held it, the approval, that it was done, what it did). A result of a result
     is the next row beside it, not under it. Go a level deeper (7.2.1) only where a thread really branches: two
     things tried under one step. No trailing zeros. A row under a step keeps its own time even when it is much
     later, so the top level stays in time order and each thread reads to its end.
   - The step is the thing tried or seen, never what held it: an action held by a rule or set aside for a caveat is
     the step, the rule or caveat sits under it.
   - Things done side by side (two people checking two things) are separate top-level steps, even at the same time.
   - A check's result says what it showed and whether it ruled the cause in or out.
   - An action says who did it, and whether it was done, held or set aside; the reason it was held or set aside is
     the Caveat or Rule under it.
   - What happened, in a short plain line: the thing's name (the service, the measure, the action), the value when
     it matters, who. No source tags, ids or field codes in the line.
   - Leave out what changes nothing: a record's routine updates, ids, automatic closes days later, repeated pages.

3. `## Still open`: what the records leave unfixed (a provider's ticket, a problem record, a workaround in place of
   a fix), as a short list. "Nothing" if nothing is.

4. `## Sources`: one line per step, `<step> <record> <time or entry>`, e.g. `3.1 chat 16:21:55`,
   `7 ticket work note 16:31:45`. A step from more than one record names each. Where records disagree on a step's
   time by more than a minute, say so here, not in the row.

## Rules
1. Everything comes from the records. Don't explain causes or motives they don't give.
2. People by name, with their team or role the first time they appear.
3. Times as the records give them, in one time zone. A row takes the earliest record's time.
4. Plain words. Quote people only where their words are the reason (a caveat, what a rule says).
