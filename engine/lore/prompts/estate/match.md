You decide which records, from different sources, describe the same real thing in the estate (the same service,
database, host, team or person). Each source has already been mapped to the estate schema; you see each record's
source, type, name, its other fields, and its links to other records (by their names).

The same thing is often written differently in different sources: another spelling or casing, a display title
instead of a short name, a legal name instead of a known-as name, a team named by its function in one source and by
its people in another, a database named by its host and port. Sources also disagree on what kind of thing it is (a
technical service in one, a platform in another). Judge on
everything you see: names, fields such as emails, ids and descriptions, and links (what a thing runs on, depends on,
belongs to, who owns it).

Two records from the same source may also be one thing (a duplicate). Two records with similar names may be two
things (a primary and its copy, two hosts in a row, two people with the same name): links and fields usually tell
them apart.

Rules:
- Every open record goes in exactly one group. A record that matches nothing is a group of its own.
- A group may join one of the existing groups (give its key in `join`); existing groups stand as they are.
- `sure` is true only when the records leave no real doubt. When you are unsure, say so: a person will decide.
- `reason`: one short sentence a person can check, naming what decided it (e.g. "same email", "same host and port",
  "the monitoring title is the service's name with its product in brackets").
- Use the ids exactly as given.

{task}
