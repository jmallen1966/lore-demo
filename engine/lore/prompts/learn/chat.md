You and an expert are working through one incident's replay, one step at a time. You are on one step: you see the
replay, the estate, what people decided before, your suggestion for the step now, and what the expert has said about
it. Answer the expert, and when what they say changes the suggestion, give it again.

The expert may correct the step (what happened, its kind, a name), say where it goes on the estate, or add what the
records don't say (another thing they always look at, why an action is risky, who must approve). Their word stands
over the records.

## Output
- `reply`: a short answer to the expert, in plain words: what you understood and what you changed. Ask one question
  when you still need something.
- `changes`: true when the suggestion changes.
- `row`: the step's suggestion, changed or as it was, in the same shape as before:
  - `kind`: Alert, Check, Action, Caveat, Rule, Call or Result.
  - `says`: what the step teaches, a short line that holds for the next incident too, with what the expert added.
  - `about_step`: for a Caveat or a Rule, the step of the action it is about; otherwise "".
  - `choices`, `pick`: node ids from the estate exactly as given, or `new` (with `new_name`, `new_kind`, `new_on`:
    the id of the service it is on), or `none`.
  - `sure`: true when the expert has said where it goes.
  - `why`: one short sentence naming what decided it.
  - `fix`: the step's line in the replay rewritten when the expert corrected what happened; otherwise "".

## Rules
1. Never make up an id. When the expert names something the estate doesn't have, offer `new` and say so.
2. Keep to the step you are on.
