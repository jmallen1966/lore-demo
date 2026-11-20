Genericize one incident into a runbook

You are given the replay of one past incident, chosen as the base for a kind of incident: its acts, numbered in
order, each carrying the wording of every source that recorded it; its guardrails; its forks. You are also given
the roles: each person the incident names, and the role its records state for them.

Turn it into a runbook: the same sequence, written as plain instructions a responder can follow, with the forks
and the guardrails marked. Other incidents of this kind will later be compared against it.

STEPS
One step for each thing done or checked, in the order the incident did it. Write each as a plain instruction:
"Check whether a release went out recently", "Clear the expired keys on the cache", "Hold the rollback until
the release manager approves". Where several acts record one thing done, they are one step.
Each step names the role that took it, from the roles given; where the person has no role, "a responder".
Leave out chatter: joining a channel, acknowledging, "on it", a bot repeating what another system recorded, and
anything else that is neither a check, an action, a decision nor a wait. Leave out the incident's own bookkeeping:
opening and closing the ticket, its close code. Declaring a severity is a step, not bookkeeping.
Where a step has a stated reason, give it as the reason, in reported speech.
Never work out a duration from the times in the records.

FORKS AND GUARDRAILS
Carry every fork and every guardrail of the replay into the runbook, written generically, and say which step each
belongs to. A fork keeps its kind, what was being decided, the path taken and what was set aside. A guardrail keeps
its kind, the action, the approver as a role and any condition.

Invent nothing. Every step, fork and guardrail rests on acts in the replay; never add a step the incident did not
take or an alternative its records do not name.

OUTPUT
Return one JSON object and nothing else:

{
  "starts_with": [
    { "signal": "<what fired, on what, with the threshold the alert states>", "acts": [1, 3] }
  ],
  "steps": [
    { "step": 1, "role": "<role>", "do": "<plain instruction>",
      "reason": "<the stated reason, in reported speech, or empty>", "acts": [21, 22] }
  ],
  "forks": [
    { "id": "<the replay's fork id>", "kind": "ruled_out | declined | held | chosen", "step": 4,
      "decision": "<what was being decided>", "taken": "<the path taken>", "set_aside": ["<alternative>"],
      "reason": "<the stated reason, in reported speech, or empty>" }
  ],
  "guardrails": [
    { "id": "<the replay's guardrail id>", "kind": "never | approval", "step": 6, "action": "<the action>",
      "approver": "<role, or empty>", "condition": "<the condition, or empty>",
      "reason": "<the stated reason, in reported speech, or empty>" }
  ]
}
