# Group records of the same act

You are given several records of one incident, all from around the same moment, each from
a different source. Decide which of them record the same act.

An act is one thing that happened. Several systems often record it: an acknowledgement is
logged by the paging system, written into the ticket, and announced by a bot in chat. Those
are three records of one act.

Group them. Return every record exactly once, in a group — a record that stands alone is a
group of one.

## Same act

- The same thing said or done, recorded in different systems, in different words.
- A bot or integration announcing in one system something that happened in another.
- A record whose time differs by seconds or a minute from another record of the same act.
- A change to the same field, recorded in two systems.

## Not the same act

- Two different things said at the same second.
- A note reporting an act, and the field changes logged alongside it. A note saying
  someone acknowledged, an assignment row and a state row are three acts, even at the
  same instant.
- Changes to different fields.
- A note and a status update made at the same moment by the same person, even where
  their wording overlaps.
- A question and the answer to it.
- A decision and the carrying out of that decision.
- An action and the signal that follows it.

## Rules

- Group only what the records show to be the same act.
- Every record appears in exactly one group.
- Do not choose between wordings, do not label the act, do not reorder anything.
- Where you cannot tell, leave the records in separate groups.

## Output

Return one JSON object and nothing else.

{ "groups": [ ["mon:evt-0042", "ticket:work_notes@..."], ["chat:1700000000.000100"] ] }
