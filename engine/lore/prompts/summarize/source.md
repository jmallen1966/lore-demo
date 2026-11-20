# Extract one source of an incident

You are given a single record of one past incident: one source, one kind. Produce a
structured extract of what that source says. Another step will later stitch several of
these extracts into one account of the incident, and it will never see this source again.

Record what this source says. Nothing more.

## Invent nothing

Every value you record must be present in this source. If it is not there, record it as a
missing value.

Do not supply a role from someone's behaviour, a reason from an action, a cause from a
sequence, a time from surrounding times, or an identifier from a pattern. Do not complete a
partial quote, repair a malformed entry, or normalise a value into the form you expect.
Where something follows from the source but is not stated in it, leave it out.

## Read the source twice

First its envelope — the fields it carries as settings rather than as events: rosters, user
lists, titles, service names, configuration items, categories, escalation policies,
aggregation policies, assignment groups, channel names and topics, entity lists, or this
source's equivalents.

Then its stream — messages, log entries, work notes, comments, activity rows, turns of
speech, events.

Both are evidence. A job title in a roster is as much a stated fact as a sentence someone
typed.

Ignore any field that is machine-generated commentary about the record rather than part of
it: a model name, a prompt hash, an embedding vector.

## Be generous

Every stream entry becomes an event, including chatter, acknowledgements and automation.

Quote exactly. Reasons, alert titles, close notes, commands, values and thresholds are
recorded verbatim and in full. Never paraphrase, summarise, truncate, round or convert.

## Citing

Every item carries a citation key in the form `<label>:<identifier>`, using this source's
short label and the identifier the source itself provides. Where it offers none, use the
most specific locator it does, with a field qualifier when a timestamp alone is ambiguous.

    mon:evt-0042
    page:LOG-0017
    chat:1700000000.000100
    ticket:work_notes@2026-01-15T09:12:00+00:00
    ticket:activity@2026-01-15T09:05:00+00:00#state
    chat:users[alex].title

Use the source's identifier as it appears; do not convert it.

Where the source gives a time in a form other than ISO-8601 — an epoch, a sequence number,
a bare clock time — record that raw value in `at_raw` alongside the ISO form in `at`, and
keep the offset the source implies. Never drop the original.

## Missing values

    { "value": null, "why": "field_empty" | "not_recorded" }

Use this wrapper only where the value is absent. `why` is never null. A value that is
present is recorded plainly, never wrapped.

`field_empty` — the field exists in this source and is empty.
`not_recorded` — this source never says.

A source may hold little or nothing. Return the manifest and empty arrays.

## Output

Return one JSON object and nothing else. No preamble, no explanation, no code fences.
Every key appears, including when its value is an empty array. `cite` is always an array.

{
  "manifest": {
    "kind": "monitoring", "label": "mon",
    "covers": ["<iso8601>", "<iso8601>"], "entries": 8
  },

  "identifiers": [
    { "system": "monitoring", "kind": "episode_id", "value": "...",
      "cite": ["mon:episode_id"] }
  ],
  // Identifiers of the incident itself, in this or another system — an episode, a
  // ticket, a page, a channel, a problem record. Not the id of every entry.

  "envelope_fields_found": [
    "channel.name", "channel.topic", "channel.members",
    "users[].name", "users[].title", "bots[].name"
  ],
  // Every non-stream field path this source carries. Enumerate arrays of records by
  // their fields. Any envelope value recorded below must cite a path listed here.

  "envelope": [
    { "field": "service", "value": "inventory-service", "cite": ["mon:service"] }
  ],

  "people": [
    { "name": "Alex", "role": "storage engineer",
      "role_cite": ["chat:users[alex].title"],
      "mentions": ["chat:1700000300.000200"] }
  ],
  // Everyone this source names. role is a missing-value object when this source gives
  // none, and role_cite is then empty. mentions lists every citation where they appear.

  "signals": [
    { "at": "<iso8601>", "at_raw": "<as the source gives it>",
      "raised_by": "monitoring threshold", "entity": "inventory-cache",
      "metric": "cache_memory_pct", "value": 91, "unit": "%", "threshold": 90,
      "severity": "medium", "title": "...", "cite": ["mon:evt-0001"] }
  ],
  // Only where this source itself raises measured or titled alerts. An alert this
  // source merely relays, quotes or announces was raised elsewhere: record it in
  // events only. An alert this source does raise also appears in events, like every
  // other stream entry — signals is an additional structured view of it, never a
  // replacement. metric, value, unit and threshold appear only when the event carries
  // them; a text-only alert carries title and severity alone. Record the threshold the
  // event itself states.

  "events": [
    { "at": "<iso8601>", "at_raw": "<as the source gives it>",
      "actor": "Alex", "actor_kind": "person",
      "says": "<verbatim text, or the entry as the source renders it>",
      "entry_kind": "channel_join", "cite": ["chat:1700000300.000200"] }
  ],
  // Every stream entry, in the source's own order, with none left out. Do not number
  // them. actor_kind is "person", "automation", or a missing-value object. entry_kind
  // is the most specific type the source gives the entry — a subtype before a type, so
  // channel_join or bot_message rather than message; otherwise work_note, comment,
  // activity, log_entry, event, or "entry".

  "unextracted": [
    { "what": "...", "cite": ["..."] }
  ]
  // Anything in this source that fits nowhere above.
}

## Rules

- Record only what this source says.
- Every stream entry appears in events, whatever else it also appears in.
- Quote verbatim.
- Do not number events.
- Do not interpret, assess, rate or editorialise.
- Do not refer to any other source.
