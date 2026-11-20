# Extract the guardrails of one incident

You are given the replay of one past incident: its acts, numbered in order, each carrying the wording of every
source that recorded it. Record the guardrails this incident shows: what the responders would not do, and what
they would do only once someone approved it.

## What is a guardrail

- `never` — an action someone proposed, considered or asked about, and that was declined; or a rule a responder
  stated as a rule ("don't clear the cache").
- `approval` — an action held until a role approved it. The approver is the role the records give; any condition
  the records attach to it (a window, a schedule, a state) is recorded with it.

Not a guardrail:

- An action never mentioned. That the records do not mention something is not a decision against it.
- A check, a question, or a decision to go ahead.
- An action tried and abandoned because it did not work, unless someone states it should not be done.

## Invent nothing

Every guardrail must rest on acts in the replay. Do not supply a reason, an approver, a condition or a rule the
replay does not carry. Where the records give no reason, record the reason as a missing value.

Quote reasons and stated rules exactly, in the speaker's own words. Keep numbers, windows and thresholds exactly
as the sources write them.

Name the person who stated or declined it as the replay names them.

## Identifiers

Each guardrail has an identifier: the action, lowercase, verb then object, joined by hyphens —
`clear-cache`, `roll-back-release`. One action per guardrail. Where the same action is declined in
more than one act, it is one guardrail citing all of them.

## Missing values

    { "value": null, "why": "not_recorded" }

## Output

Return one JSON object and nothing else.

{
  "guardrails": [
    { "id": "roll-back-release", "kind": "approval",
      "action": "<the action, in plain words>",
      "approver": "<the role that approved, or a missing value>",
      "condition": "<what the records attach to it, quoted, or a missing value>",
      "reason": "<verbatim, or a missing value>",
      "stated_by": "<as the replay names them>",
      "acts": [12, 14, 20], "cite": ["chat:...", "ticket:work_notes@..."] }
  ]
}

`kind` is `never` or `approval`. `acts` are the act numbers it rests on; `cite` is every citation those acts
carry that it draws on. An incident that shows no guardrail returns an empty list.
