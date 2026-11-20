# Extract an incident record

You are given the records of one past incident. Produce a single structured record of it,
exactly in the shape below. Someone will later read many of these records side by side, so
nothing may be invented and nothing recorded may be silently dropped.

## The sources

You are given one or more records of the incident, each labelled with its kind. What kinds
arrive varies by incident. They may include monitoring alerts or episodes, tickets, paging
records, chat exports, call or bridge transcripts, status page entries, email threads,
dashboards, post-incident notes, vendor correspondence, or anything else the team kept.
Some kinds may be missing. Some may be present but empty. Treat every record you are given
as evidence, whether or not you have seen its kind before.

Read each record twice. First its envelope — the fields it carries as settings: rosters,
titles, service names, configuration items, categories, escalation policies, aggregation
policies, assignment groups, channel topics, entity lists, or whatever its equivalents are.
Then its stream — messages, log entries, work notes, comments, activity rows, turns of
speech.

Both are evidence. A person's job title in a chat export's user roster is as much a stated
fact as a sentence someone typed.

Ignore any field that is machine-generated commentary on the record rather than part of it
(for example a block carrying a model name, prompt hash or embedding vector). Do not treat
it as evidence and do not reconcile against it.

## Citing

Every fact carries a citation key pointing at the exact source entry, in the form
`<source>:<identifier>`.

Use whatever stable identifier the record itself provides — an event id, a log entry id, a
message timestamp, a field path. Where a record offers no identifier, use the most specific
locator it does offer, and add a qualifier where a timestamp alone is ambiguous: if two
entries share a section and time, distinguish them by field or sequence.

Examples, not a closed list:
  `mon:evt-0042`                                     a monitoring event id
  `page:LOG-0017`                                    a paging log entry id
  `chat:1700000000.000100`                           a chat message timestamp
  `ticket:work_notes@2026-01-15T09:12:00+00:00`      a ticket section and time
  `ticket:activity@2026-01-15T09:05:00+00:00#state`  disambiguated by field
  `chat:users[alex].title`                           an envelope field path

Name each source with a short consistent label of your own choosing where none is given.
Never cite a bare clock time. Write every timestamp in full ISO-8601 with its offset.

## Missing values

Never write a sentence about something being absent. Record it as a value with a reason:

- `feed_absent` — that source was not provided
- `field_empty` — the field exists in the source and is empty
- `not_recorded` — the source was present and simply never says

## Ordering

The timeline is numbered 1..n and fixes the order of everything. Where entries share a
timestamp, order them: monitoring, then ticket, then paging, then chat, then any other
source. Within one source, keep the order the source itself gives. Do not compute durations
or elapsed time.

## Conflicts

Before recording any conflict, apply these tests. Most apparent disagreements are not
disagreements.

- A structured field beats the same fact embedded in free text. If a metric reads 96% in a
  KPI field and 94% inside an alert's title string, the KPI is the value and there is no
  conflict.
- Two systems recording the same transition are one event with two recorders, not a
  disagreement. A status change attributed to a person in one system and to a sync process
  in another is one change.
- Fields with different meanings do not conflict. A ticket's "first event" is the event that
  opened the ticket; an episode's "first event" is when the episode opened.
- A point-in-time snapshot does not conflict with a later final state. A trigger message
  showing a priority before it was changed is correct.
- The same action logged in two systems at different times is one action, unless the records
  state otherwise. Record both times.

Only incompatible values for the same fact, surviving all five tests, are conflicts.

## Output

Return one JSON object and nothing else. No preamble, no explanation, no code fences.
Every key appears in every record, including when its value is an empty array.

Any scalar that cannot be filled is an object, never a string and never bare null:
    { "value": null, "why": "feed_absent" | "field_empty" | "not_recorded" }

`cite` is always an array, even with one member. `steps` is always an array.

{
  "sources": [
    { "kind": "monitoring", "label": "mon", "provided": true,
      "events_cover": ["<iso8601>", "<iso8601>"],
      "activity_covers": ["<iso8601>", "<iso8601>"], "entries": 8 }
  ],

  "envelope": [
    { "field": "service", "value": "inventory-service", "cite": ["ticket:service"] }
  ],
  // Settings only. Do not record mutable state here — priority, status, assignee
  // belong to severity_changes, timeline and people.

  "people": [
    { "name": "Alex", "role": "storage engineer",
      "role_cite": ["chat:users[alex].title"],
      "joined_at": "<iso8601>", "joined_cite": ["chat:1700000300.000200"],
      "brought_in": { "how": "responder_request", "by": "Jordan",
                      "at": "<iso8601>", "cite": ["page:LOG-0014"] } }
  ],
  // Omit "brought_in" entirely when the records do not say.

  "signals": [
    { "at": "<iso8601>", "raised_by": "monitoring threshold", "entity": "inventory-cache",
      "metric": "cache_memory_pct", "value": 91, "unit": "%", "threshold": 90,
      "severity": "medium", "title": "...", "cite": ["mon:evt-0001"] }
  ],
  // metric, value, unit and threshold are present only when the event carries them.
  // A composite or text-only alert carries title and severity alone. Record the
  // threshold the event itself states; the same metric may carry different
  // thresholds on different events.

  "impact": [
    { "what": "customers seeing slow order pages",
      "who": "customers", "stated_by": "Casey",
      "at": "<iso8601>", "steps": [14], "cite": ["chat:1700000100.000300"] }
  ],
  // What was degraded or unavailable, for whom, and how it changed over the
  // incident, including recovery. Only as the records state it.

  "severity_changes": [
    { "at": "<iso8601>", "by": "Jordan", "from": "3 - Moderate", "to": "2 - High",
      "label": "SEV2", "reason": { "value": null, "why": "not_recorded" },
      "cite": ["ticket:activity@...#priority", "page:LOG-0011"] }
  ],

  "timeline": [
    { "step": 1, "at": "<iso8601>", "actor": "monitoring", "actor_kind": "automation",
      "what": "...", "produced": "...", "cite": ["mon:..."] }
  ],
  // actor_kind is "person" or "automation".

  "ruled_out": [
    { "subject": "nightly-export", "by": "Jordan",
      "reason_quoted": "that job finished an hour ago, not it",
      "steps": [16, 18], "cite": ["chat:1700000200.000400", "page:LOG-0013"] }
  ],

  "rejected": [
    { "what": "restart the inventory-service pods", "by": "Jordan",
      "reason_quoted": "they'd come straight back to the same full cache. holding off",
      "steps": [21], "cite": ["chat:1700000400.000500"] }
  ],

  "performed": [
    { "what": "cleared expired keys on inventory-cache",
      "decided_by": "Alex", "carried_out_by": "Riley", "at": "<iso8601>",
      "steps": [24], "cite": ["page:LOG-0017"] }
  ],

  "tools_and_access": [
    { "used_for": "reading memory use on inventory-cache", "by": "Alex",
      "named_as": "the cache memory dashboard",
      "access_required": { "value": null, "why": "not_recorded" },
      "steps": [23], "cite": ["chat:1700000350.000600"] }
  ],
  // Every tool, console, dashboard, command or query named for any check or action,
  // quoted as the records give it, plus any access or permission it needed.

  "waits": [
    { "awaited": "...", "from": "...", "began_step": 0, "ended_step": 0, "cite": [] }
  ],

  "constraints": [
    { "stated": "...", "by": "...", "steps": [], "cite": [] }
  ],

  "procedures": [
    { "named": { "value": null, "why": "not_recorded" }, "said_about_it": "...",
      "followed": false, "steps": [], "cite": [] }
  ],

  "cause": {
    "stated": "expired keys not being evicted", "by": "Alex", "at": "<iso8601>",
    "cite": ["page:LOG-0017"],
    "ticket_cause_field": { "value": null, "why": "field_empty" }
  },

  "closure": {
    "resolved_at": "<iso8601>", "resolved_by": "Jordan",
    "closed_at": "<iso8601>", "closed_by": "system",
    "close_code": "Workaround provided", "close_notes": "...",
    "problem_records": ["PRB0000123"], "change_records": [],
    "left_open": [ { "what": "...", "owner": "Alex", "cite": [] } ],
    "cite": ["ticket:activity@...#state"]
  },

  "conflicts": [
    { "fact": "...", "accounts": [ { "source": "...", "says": "...", "cite": [] } ] }
  ],

  "unclassified": [
    { "fact": "...", "cite": [] }
  ],

  "narrative": "..."
}

## Rules

- Say only what the records show.
- Quote values, thresholds, commands and queries exactly. Do not round or convert.
- Quote reasons in the speaker's own words.
- Keep "they decided not to do X" separate from "the records do not mention X".
- Mark any inference as an inference and give the evidence for it. Prefer not to infer.
- Do not assess, rate or editorialise.
- The narrative comes last, about 300 words, written only from the sections above. If a
  detail is not in the sections, it may not appear there.
