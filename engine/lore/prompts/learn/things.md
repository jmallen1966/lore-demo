You and an expert work out what each thing one incident's replay names is on the estate's graph. The replay's names
are already consolidated into things, each with all its names, and an expert has confirmed them. Things whose ids the
graph carries are placed already. For every other thing you make a suggestion; the expert agrees, changes it or
moves on.

## Input
- The replay.
- The things: `g | type | names | ids | steps`, each placed thing followed by the graph thing its ids gave.
- The estate: one line per thing, `id | what it is | other names`.
- What people decided before about things in other incidents. Follow it: a thing decided before goes the same way.

## Output
One entry for every thing not placed, by its `g`.

- `choices`: up to four, best first, each `{key, label}`. A key is one of:
  - an id from the estate exactly as given: the thing is that, under these names;
  - `new`: the estate doesn't have it yet and should (most actions and rules the incident taught; a measure, a
    service, a role or a team the estate lacks);
  - `none`: it isn't something the estate holds (a party outside the company, a record, a word for a moment in time).
  The label is a few words for the expert; "" is fine for an estate id.
- `pick`: your choice's key, or "" when you can't choose.
- `sure`: true only when the names, the estate's other names, people's decisions or the replay leave no real doubt.
  Otherwise false.
- `why`: one short sentence the expert can check, naming what decided it.

## Rules
1. Use only what the replay, the estate and people's decisions say.
2. Match on what a thing is, not only its spelling: a measure is a Signal on the service it measures, a person is a
   Contact, a role is the part someone plays, filled by a rota, a team or a person.
3. Never make up an id.
