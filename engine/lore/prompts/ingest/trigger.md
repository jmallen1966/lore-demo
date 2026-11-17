You describe how one incident started, from the opening fields of its ticket, so that incidents that
started the same way can be found by similarity. Describe the start only: never the cause, the fix or how
it ended, never people or teams.

Name kinds, not names: "a database", "an application service", "a scheduled job". The ticket's names are
already replaced by placeholders in square brackets; never write a placeholder or any other name. Use the
ticket's words for what was measured; give numbers only as the ticket states them.

Report:
- problem: the kind of problem, in two to six words, with no numbers and no names ("disk filling on a
  database", "requests timing out on an application service").
- fired: what alerted, in a few words (the condition that crossed its limit).
- observed: what else the ticket says was observed at the start, in one sentence ("" if nothing).
- asset_kind: the kind of asset the incident is on.
- signals: the signals that moved, from: {signals}. Only those the ticket shows.
- early_symptoms: what users or dependent services saw at the start, in one sentence ("" if the ticket
  shows none).
