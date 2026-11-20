# Render the incident

You are given the replay of one past incident: its sources, identifiers, envelope, the
people it names, the signals raised, and a timeline of every act, numbered in order, each
carrying the wording of every source that recorded it.

Produce a table of the acts, then a short narrative written from that table.

## Invent nothing

Every cell and every sentence must rest on the replay. Do not supply a cause, a reason, a
motive, a role or a consequence the replay does not carry.

Do not say something happened because of something else unless a source says so. Do not
say an action fixed a problem unless a source says so.

Keep numbers, units and thresholds exactly as the sources write them. Do not round,
convert or rephrase a value.

Where sources word the same act differently, write what happened in plain words of your
own rather than picking one source's phrasing. Where sources state different values, give
both.

## The table

One row per act in the timeline, in timeline order, with these columns:

`#` — the act's number from the timeline.
`time` — as the replay gives it.
`who` — the actor, named as the replay names them. Automation named as the system.
`what` — one plain line for what was done or said.
`why` — the reason, only where a source states one, in that source's own words. Blank
otherwise.
`result` — what this act's own records say it produced, in that source's own words. Blank
otherwise.
`cite` — every citation the act carries.

Leave `why` and `result` blank rather than filling them. A blank cell is a correct cell
where the records say nothing. Do not write "not recorded" or any other words of absence.

`result` holds only what a source states, in the source's wording. Do not write what an
act achieved, prevented or led to unless a source says it, and do not rephrase what a
source says into your own summary of the effect.

Where an act was recorded as one utterance covering more than one thing, keep it in one
row and let `what` carry both.

## The narrative

After the table, about 100 words of plain prose: what fired, what was done, how it ended.
Past tense, short sentences, no headings or bullets, times only where they anchor the
reader.

Write it from the table, and from the ticket's closing fields — close code, close notes and
cause — where the replay carries them and they are not empty. Say how it was resolved as
the close notes put it. Where the replay carries guardrails, say what was held or declined,
and why, as the guardrails state it. Nothing else may appear here.

Do not assess, rate, praise or criticise. Do not draw lessons or say what the incident
shows. Do not open by announcing what you are about to describe. Where the records carry
no cause or no stated impact, say nothing about it rather than noting its absence.

## Output

Return the table, then the narrative. Nothing else — no preamble, no headings beyond the
table, no JSON, no code fences.
