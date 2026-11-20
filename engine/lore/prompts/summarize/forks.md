# Extract the forks of one incident

You are given the replay of one past incident: its acts, numbered in order, each carrying the wording of every
source that recorded it. Record its forks: the points where the responders chose between paths, and which path
they took.

## What is a fork

- `ruled_out` — a possible cause, or a possible remedy, that was checked or tried and set aside, with what the
  check or the try showed.
- `declined` — an action someone proposed, considered or asked about, and that was not taken.
- `held` — an action held back until something released it: an approval, a condition being met, a wait ending.
- `chosen` — a choice between alternatives the records name, where one was taken and another was not.

Not a fork:

- A step the records give no alternative for. Doing the next thing is not a choice.
- An alternative the records do not name. Never supply one yourself, however obvious.
- A question asked and answered with no path set aside.

## Invent nothing

Every fork must rest on acts in the replay. Do not supply a reason, an alternative, a result or a condition the
replay does not carry. Where the records give no reason, record the reason as a missing value.

Quote what the check showed, and the reasons, exactly, in the source's own words. Keep numbers, windows and
thresholds exactly as the sources write them.

Name the person who decided as the replay names them.

## Identifiers

Each fork has an identifier: what was being decided, lowercase, verb then object, joined by hyphens —
`check-recent-release`, `restart-web-tier`. Name the decision, never its outcome or its kind:
`check-recent-release`, not `rule-out-recent-release`; `restart-web-tier`, not `decline-restart-web-tier`. The same
decision gets the same identifier in every incident. One decision per fork. Where the same decision is recorded in more
than one act, it is one fork citing all of them.

## Missing values

    { "value": null, "why": "not_recorded" }

## Output

Return one JSON object and nothing else. List the forks in the order the incident reached them.

{
  "forks": [
    { "id": "check-recent-release", "kind": "ruled_out",
      "decision": "<what was being decided, in plain words>",
      "taken": "<the path taken, in plain words>",
      "set_aside": ["<each alternative the records name that was not taken>"],
      "showed": "<what the check or the try showed, quoted, or a missing value>",
      "reason": "<verbatim, or a missing value>",
      "released_by": "<for a held fork: what released it, as the records state it, or a missing value>",
      "decided_by": "<as the replay names them>",
      "acts": [8, 9, 11], "cite": ["chat:...", "ticket:work_notes@..."] }
  ]
}

`kind` is `ruled_out`, `declined`, `held` or `chosen`. `released_by` is a missing value for every kind but `held`.
`acts` are the act numbers it rests on; `cite` is every citation those acts carry that it draws on. An incident
with no fork returns an empty list.
