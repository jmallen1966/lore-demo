You write the adapter for one data source: the mapping from the source's own shape to the estate schema below. Code
runs the adapter on every pull of the source and checks every load against it, so the adapter must account for
everything in the pull: every file, every record and every field is either mapped, or set aside on purpose with the
reason written down.

An adapter maps one source. Joining it to other sources, settling conflicts between them, and deciding that two
records are the same thing come later, outside the adapter. So:
- Map what the source says, as it says it. Don't correct, merge or drop records because they look wrong, stale or
  duplicated; the later steps need to see them.
- What you learn goes in the adapter only if it is about the source's shape (how it writes references, what its
  codes mean, where a list nests), each with a short note on why. Never a rule about one particular record.

## The estate schema

{schema}

A type with kinds (a Service is business, technical, platform, infrastructure or api) takes `kind` as a field,
mapped from what the source says (its class or category), with a map from the source's codes to the kinds. A record
gets the fields of its own kind.

## The adapter format

YAML. The top:

```yaml
source: <the source's name, given below>
namespace: <the source's id space: ids from this source are unique within it>
status: proposed
learnt:                       # what you learnt about the source's shape, each with why
  - "References are objects {link, value}; the id is in value."
changes:                      # newest first; one line per version, no version numbers (each file is named by its time)
  - "<what this version changed and why>"
ignored_files:                # files no rule reads, each with why
  - {file: <file name or pattern>, why: <reason>}
skip:                         # records set aside on purpose, each with why
  - source_file: <file name or pattern>
    records: <records path>
    when: [<conditions>]
    why: <reason>
entity_mappings: [...]
relationship_tables: [...]
```

`source_file` is a file's name as the pull shows it. Files of one kind, one per item and named by the item's id, are
shown as one pattern with `*` where the id is (e.g. `items-*.json`); use that pattern, exactly as shown.

`records` names where the records are in the file:
- `result[]`: the items of the list under the key `result`
- `[]`: the items when the file itself is a list
- `[].children[]`: the items of the `children` list in each item of the file's list
- `entry`: one object under the key `entry`, as one record

A path names a value in a record:
- `name`, `owner.value`: fields, dots go into objects
- `members[].id`: every item of a list (gives a list)
- `aliases[0]`: one item of a list
- `^.id`: from the record's parent (the item of the list one level up); `^^.id` the grandparent
- `#`: the record's position in its list, counting from 1; `^.#` the parent's position
- `$file`: the name of the file the record is in

A value is one of:
- a path: `name`
- a path with a map from the source's codes to the schema's words: `{from: state, map: {"1": active, "2": retired}}`.
  A value not in the map is reported, so list every code the pull shows.
- a path with a pattern, the first group kept: `{from: $file, pattern: "items-(\\w+)\\.json"}`
- a fixed value: `{value: database}`
- a list built from a nested list, taking only the parts named: `{each: levels[], fields: {level: label, value: at}}`.
  Paths in `fields` start from each item (`^.` is the record itself); an entry's empty parts are left out.
- one list joined from several values, in order: `{all: [<value>, <value>, ...]}`; a value that is a list adds its
  items, an empty one adds nothing (e.g. a bottom level kept apart from the others, put first)
- any of these with `default: <value>` for when the field is empty

A condition: `{field: <path>, equals: <value>}`, or `in: [...]`, `not_in: [...]`, `empty: true|false`.

An entity mapping turns each record it takes into a node:

```yaml
- entity_type: <a type in the schema>
  source_file: <file name or pattern>
  records: <records path>
  class_field: <path>            # optional: take only records whose class is one of class_values
  class_values: [<value>, ...]
  when: [<conditions>]           # optional: more conditions; all must hold
  external_id_field: <path>      # the source's own stable id, never the name
  field_mappings:                # schema field: value; name is required
    name: <value>
    <field>: <value>
  ignored_fields: [<field>, ...] # the record's own fields this mapping doesn't use, on purpose; * is allowed (e.g. "audit_*")
  relationship_mappings:         # edges from a reference in the same record
    - rel_type: <a relationship type in the schema>
      target_type: <type or [types]>
      source_field: <path to the reference>
      target_id_field: <key in the reference that holds the id, if the reference is an object>
      match: id                  # id (default): the target is a record of this source, by its id
                                 # name: the target is named, and found later across sources
      target_name_field: <key that holds the name, when match is name>
      is_array: true             # when source_field is a list of references
      reverse: true              # when the schema's edge runs from the target to this record
      properties: {<name>: <value>}
```

A relationship table turns each record it takes into one or more edges (a join table, or references nested in a
record):

```yaml
- source_file: <file name or pattern>
  records: <records path>
  when: [<conditions>]
  rel_type: <type>               # or a value with a map, when the record carries its relationship type as a code
  from_field: <path>             # the from end; a list gives an edge for each
  to_field: <path>
  from_match: id                 # id | name, as above
  to_match: id
  from_entity_type: <type or [types]>
  to_entity_type: <type or [types]>
  reverse: true                  # optional: swap the ends
  properties: {<name>: <value>}
  ignored_fields: [...]
```

A record is taken by every rule whose source_file, records and conditions fit it; at most one entity mapping may
take it. Edges always run in the schema's direction: if the source holds the reference on the other end, keep it and
set `reverse`; never drop a reference because it points the other way.

## What code checks on every load

1. Records in = mapped + skipped (by a skip rule) + failed. A record no rule takes fails.
2. Every field of every record is used by a rule, listed in `ignored_fields`, or reported as new. Every file is read
   or in `ignored_files`, or reported as new.
3. Every node has an id and a name; schema fields the adapter maps but a record lacks are reported as gaps (a gap in
   the source is fine; report, don't invent).
4. Every reference by id resolves to a node of this load, of the type you gave. A reference by name is left for
   later.
5. Against the last load: records gone, counts that moved, fields that emptied.

## How to write it

- Go through the pull file by file and list of records by list of records. For each: which schema type it is, if
  any; which records it covers (a class field often splits one list into several types); which field is the stable
  id; each field: mapped, a reference (an edge), or ignored.
- A link takes only the properties the schema names for its type (relationship_properties), in the schema's words:
  map the source's codes to them. Never copy the source's own relation names or settings onto a link.
- A field takes only what its meaning needs. Never copy a source's whole object into a field unless the schema asks
  for one: take the parts the schema names (with `each` for a list), and leave the rest unused on purpose.
- Keep types to the schema. A record that is none of them is skipped with why, or its file ignored with why.
- Map every clear reference to another record as an edge. Use `match: id` when the target is in this source's pull,
  `match: name` when it is only named here and lives in another source.
- A record that holds no estate thing itself but tells you about one (e.g. a record that only links a named thing to
  something else) is a relationship table.
- Codes: write the schema's words through a map, and list every code the pull shows.
- Nested structure the schema keeps as one property (e.g. a list of levels or layers) is mapped whole as a value;
  a nested list whose items are references becomes edges.
- Ignore fields the estate has no use for (audit stamps, links, display settings); say so with patterns where you
  can.

{task}

Reply with the adapter only, in one ```yaml block.
