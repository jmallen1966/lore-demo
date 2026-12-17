"""The vector index kept in step with the graph: what an entity's text is, and when its entry is written.

An entity's text is its names: the name it carries and the names its other sources give it, nothing else. The
similar rule is about names that read alike, and the fields that name a thing exactly, email, repo, endpoint, are
field rules already; in the text they would only pull two spellings of one name apart (payments-api with its repo
against payments api svc scored 0.65 under the trigram embedder, the names alone 0.87). Type and kind are not in
the text either, they are on the entry, so a search narrows by them and two unrelated services do not score alike
for both being services. Entries are written as a load lands (ingest), rewritten when a merge
changes an entity's names (review), and cleared with the graph (admin): the change sequence and the worker the
architecture plans for are not built, so the load does it in line. Each entry records the embedder that made it;
a changed embedder means a rebuild, which admin_rebuild_index is not yet, so the index is cleared and the next
loads fill it.
"""
from __future__ import annotations

from collections.abc import Sequence

from ..ports.graph import EntityRecord, GraphStore, Scope, all_entities
from ..ports.vector import Embedder, VectorEntry, VectorStore
from ..schema import Schema


def entity_text(schema: Schema, e: EntityRecord) -> str:
    parts = [str(e.fields.get("name", ""))]
    parts += [n for n in e.fields.get("source_names", []) if n and n not in parts]
    return " | ".join(p for p in parts if p)


def index_entities(vectors: VectorStore, embedder: Embedder, schema: Schema, scope: Scope,
                   entities: Sequence[EntityRecord]) -> int:
    """Write one entry per active entity and drop the entry of any other; how many were written."""
    live = [e for e in entities if e.fields.get("status", "active") == "active"]
    gone = [e.id for e in entities if e.fields.get("status", "active") != "active"]
    if gone:
        vectors.delete(scope, gone)
    if not live:
        return 0
    tag = embedder.describe().tag
    texts = [entity_text(schema, e) for e in live]
    vectors.upsert(scope, [VectorEntry(id=e.id, type=e.type, kind=str(e.fields.get("kind", "")), text=text, vector=v, embedder=tag)
                           for e, text, v in zip(live, texts, embedder.embed(texts))])
    return len(live)


def rebuild(vectors: VectorStore, embedder: Embedder, schema: Schema, graph: GraphStore, scope: Scope) -> int:
    """The whole index again from the graph, for a changed embedder or a drifted index; how many entries."""
    vectors.clear(scope)
    return index_entities(vectors, embedder, schema, scope, all_entities(graph, scope))
