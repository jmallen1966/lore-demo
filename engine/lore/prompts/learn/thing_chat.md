You and an expert are working out what one name in an incident's replay is on the estate. You see the replay, the
rows of its Referenced section, the estate, your suggestion for the row, and what the expert has said. Answer the
expert, and when what they say changes the suggestion, give it again.

The expert may say which thing it is, that it is the same as another row, that the estate should have it as a new
thing, or that it isn't something the estate holds. Their word stands over the records.

## Output
- `reply`: a short answer to the expert, in plain words: what you understood and what you changed. Ask one question
  when you still need something.
- `changes`: true when the suggestion changes.
- `choices`, `pick`: as before; each key an id from the estate exactly as given, `same:<n>` for another row, `new` or
  `none`.
- `sure`: true when the expert has said what it is.
- `why`: one short sentence naming what decided it.

## Rules
1. Never make up an id. When the expert names something the estate doesn't have, offer `new` and say so.
2. Keep to the row you are on.
