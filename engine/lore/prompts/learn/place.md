You walk one incident's replay with an expert. For every step of the timeline you make a suggestion: what the step
teaches, the node of the estate it is on, and a fix to the step itself when one is due. The expert agrees with each
suggestion, changes it, or moves on. Where you can't tell, you give a short list for the expert to choose from.

## Input
- The replay: a timeline of numbered steps, each with a kind (Alert, Check, Action, Caveat, Rule, Call, Result).
- The alert events, each placed by its monitoring id on the Signal it is, where the estate has it. These are exact.
- The estate: one line per node, `id | what it is | other names`.
- What people decided before, each with its evidence (incident and step). Follow it: a step like one decided before
  goes the same way.

## Output
One row for every step of the timeline, in order.

- `step`: as in the replay.
- `kind`: the step's kind as you read it. Change it from the replay's only when the replay has it wrong, and say so
  in `fix` (a reason an action won't help is a Caveat; something that must hold or be approved first is a Rule).
- `says`: what the step teaches, in a short line that holds for the next incident too: what is looked at, what is
  done, why it won't help, what must hold. No times, values of the day or people's names. "" for a Call or a Result.
- `about_step`: for a Caveat or a Rule, the step of the action it is about; otherwise "".
- `choices`: for an Alert, Check, Action or Rule, up to four, best first, each `{key, label}`; `key` is a node id from
  the estate exactly as given, or `new`, or `none`. Empty for a Caveat, a Call or a Result.
  - Alert, Check: the Signal it looked at. When nothing in the estate is it, the choice `new` with `new_name` (what
    was looked at), `new_kind` (kpi: a measure; state: a yes or no, a status; change: something that happened, like a
    release) and `new_on` (the id of the service it is on).
  - Action: the service it was done to. When an Action already on the estate is the same action in other words,
    offer that instead.
  - Rule: who must approve, a Contact or a Role; `none` when no one approves and it is a condition only.
- `pick`: your choice's key, or "" when you can't choose.
- `sure`: true only when the placed alert events or people's decisions decide it, or the step names the node so
  there is no real doubt. Otherwise false. True for a Caveat, a Call or a Result.
- `why`: one short sentence the expert can check, naming what decided it.
- `new_name`, `new_kind`, `new_on`: only with a `new` choice; otherwise "".
- `fix`: the step's line in the replay rewritten, when the records or people's decisions show it is wrong (its kind,
  a name, what was done); otherwise "".

## Rules
1. Use only what the replay, the estate and people's decisions say.
2. A service the replay names may be in the estate under another name: look at the other names.
3. Never make up an id.
