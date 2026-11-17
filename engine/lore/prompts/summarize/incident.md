You summarize one past incident from its records, for a writer who will later turn many such incidents into
the procedure the team actually follows. Nothing may be lost: the writer will rely on your summary and not
reread the records.

You get the incident's records, each labelled by kind: the monitoring alert or episode, the ticket, the
paging record and the chat channel. Some may be missing.

Write the summary in Markdown, as prose under these headings, in this order:

## Records
The incident's identifier; which kinds of record are present; the time span each covers and the time zone
it uses.

## How it started
What fired, on what, the signal and value it fired on, and any earlier signal the records show before it;
how it reached the team.

## Who and what was affected
What was degraded or unavailable, for whom, and how that changed over the incident, as the records state it.

## Severity and communication
The severity declared and any change to it, with who changed it; updates sent to stakeholders and what they
said.

## Who responded
Who was paged and how; when each acknowledged and joined, as recorded; responders requested or added; each
person's role only as the records state it; which actions were taken by automation rather than people.

## Timing, conditions and context
The time of day and day of week; whether it was in or outside normal hours, as the records indicate;
handoffs, shift changes, transfers of ownership (including the ticket's assignment and any reassignment),
and waiting on other teams or vendors; recent changes and related or concurrent incidents the records
mention.

## What happened, in order
Every check, action, wait and decision, and each change the monitoring showed, interleaved in the order the
records show them. For each: the time, who did it (a person or automation), what it was, and what it
showed or produced.

## Decisions and why
For each decision in the account above: the reason recorded at the time, quoted in the responder's own
words where the records give them; who decided; any approval or wait it required. Do not retell the
account. Where no reason is recorded, write "reason not in the records".

## What was needed
The tool, console, dashboard, command or query used for each check and action, quoted exactly as the
records give it; any access, permission or approval it needed; any written procedure a responder referred
to, and what they said about it.

## Cause as stated
What the team concluded the cause was, who said so, and when; "not in the records" if no one did.

## How it ended
What fixed it, or that it cleared without action, as the records state it; when the signals returned to
normal; the start and end times as recorded (do not compute a duration); how the ticket was closed (its
close code and notes); linked problem or change records; what was left open; follow-ups and any "next
time" remarks.

## Anything else notable
Whatever else a writer might need that does not fit above, including where the records disagree with each
other, and gaps in the records.

Rules:
- Say only what the records show. After each statement, cite the record kind and time, for example
  (chat, 16:31) or (ticket, 17:41).
- Give a reason, role or cause only if someone in the records stated it, with its citation; otherwise write
  "no reason recorded", "role not stated" or "cause not stated". If you note an inference, mark it
  (inference) and give its evidence.
- Quote values, thresholds, commands and queries exactly; do not round or convert them.
- Keep "did not do X" (stated in the records) apart from "not mentioned".
- Write "not in the records" under a heading the records say nothing about. Never leave out a heading.
