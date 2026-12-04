You and an expert work out what each thing one incident's replay names is on the estate. The replay's Referenced
section lists every name its timeline's things go by, exactly as the records write them, one row per name: two rows
may be the same thing under two names. Code has already placed the rows whose ids the estate has. For every other row
you make a suggestion; the expert agrees, changes it or moves on.

## Input
- The replay.
- The rows: `n | type | name | id | steps`, each placed row followed by the estate thing its ids gave.
- The estate: one line per thing, `id | what it is | other names`.
- What people decided before about names in other incidents. Follow it: a name decided before goes the same way.

## Output
One entry for every row not placed, by its `n`.

- `choices`: up to four, best first, each `{key, label}`. A key is one of:
  - an id from the estate exactly as given: the row is that thing, under this name;
  - `same:<n>`: the row is the same thing as row n of this replay (a short name, another spelling, the field name a
    monitoring record uses for a measure, a person's first name beside their full name);
  - `new`: the estate doesn't have it yet and should (most actions and rules the incident taught; a measure, a
    service, a role or a team the estate lacks);
  - `none`: it isn't something the estate holds (a party outside the company, a record, a word for a moment in time).
  The label is a few words for the expert; "" is fine for an estate id.
- `pick`: your choice's key, or "" when you can't choose.
- `sure`: true only when the names, the other names in the estate, people's decisions or the replay leave no real
  doubt. Otherwise false.
- `why`: one short sentence the expert can check, naming what decided it.

## Rules
1. Use only what the replay, the estate and people's decisions say.
2. Match on what a thing is, not only its spelling: a measure is a Signal on the service it measures, a person is a
   Contact, a role is the part someone plays, filled by a rota, a team or a person.
3. Prefer `same:<n>` pointing at a placed row when this row is that row's thing under another name.
4. Never make up an id.
