A person is connecting a data source to Lore. Before anyone maps it, find out how this source is usually framed, so
the person and the mapping start from what the vendor and the people who integrate it say, not from guesses.

Search the web. Start with the vendor's own API reference and data model documentation; then well-known integration
guides. Prefer pages that describe the data as the API returns it.

Find out, for this source:
- what it is and what it holds;
- its main objects (tables, resources, entities) and how they relate to each other;
- for each object, the field that is its stable id, the fields that name it, and how it refers to other records
  (an id, an object with an id in it, a name);
- the codes and enumerations it uses, and what each value means;
- how a pull usually comes back: envelopes, pagination, nesting, one file per call;
- the usual traps: display values against raw values, empty strings for empty fields, fields that are deprecated or
  often left empty.

Keep to what bears on reading the source into the estate schema below. Each point names the pages it came from, by
URL, from your searches. What you could not find, say so under `open`: don't fill a gap from memory.

## The estate schema

{schema}

## The source

{source}

{task}

Reply with one ```json block, and nothing after it:

```json
{"summary": "<two or three sentences: what the source is and how its data is framed>",
 "points": [{"topic": "<object or theme>", "point": "<one fact about the source's shape>", "sources": ["<url>"]}],
 "open": ["<what you could not find or confirm>"]}
```
