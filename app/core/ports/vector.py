"""The VectorStore port: one entry per entity, its text embedded, so entities that read alike are found when their
fields do not match exactly (architecture.md, the rules under Ports and under Graph and vector consistency).

The vector index is a second store to the core, never the graph: a search returns entity ids and scores, and the
graph is read from there. Every entry carries the scope it belongs to, client and domain, and every operation is
bound to one scope. An entry records the embedder that made its vector, name and dimension, so vectors from two
embedders are never compared: a store refuses to search across them, and a changed embedder means a rebuild.
Similarity is cosine, 1 for the same text and 0 for nothing in common; the embedder gives unit vectors and the
store needs no more than the dot product. An entity's text is the core's to compose (services/embedding.py);
the store holds it beside the vector so a rebuild can tell what has changed.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Protocol

from .graph import Scope                # one scope for both stores: the core joins them by it

__all__ = ["Alike", "Embedder", "Embedding", "Hit", "Scope", "VectorEntry", "VectorStore"]


@dataclass(frozen=True)
class VectorEntry:
    id: str                     # the entity's id, the core's own
    type: str                   # its entity type, so a search narrows to one
    kind: str
    text: str                   # what was embedded
    vector: tuple[float, ...]   # unit length
    embedder: str               # "<name>/<dimension>", as the embedder reports it


@dataclass(frozen=True)
class Hit:
    id: str
    score: float                # cosine similarity, 1 the same


@dataclass(frozen=True)
class Alike:
    a_id: str                   # the lesser id
    b_id: str
    score: float


@dataclass
class Embedding:
    """What an Embedder reports of itself, so an entry can record it."""
    name: str
    dimension: int
    extra: dict = field(default_factory=dict)

    @property
    def tag(self) -> str:
        return f"{self.name}/{self.dimension}"


class Embedder(Protocol):
    """Text to unit vectors. An adapter: a model's embeddings over the network, or a lexical one in code."""

    def describe(self) -> Embedding: ...

    def embed(self, texts: Sequence[str]) -> list[tuple[float, ...]]:
        """One unit vector per text, in order."""
        ...


class VectorStore(Protocol):
    def upsert(self, scope: Scope, entries: Sequence[VectorEntry]) -> None:
        """Write the entries, replacing any with the same id in the scope."""
        ...

    def delete(self, scope: Scope, ids: Sequence[str]) -> None:
        """Remove the entries with these ids in the scope; an id not there is not an error."""
        ...

    def get(self, scope: Scope, ids: Sequence[str]) -> dict[str, VectorEntry]:
        """The entries by id, those that exist in the scope."""
        ...

    def search(self, scope: Scope, vector: Sequence[float], embedder: str, k: int, type: str = "") -> list[Hit]:
        """The k entries nearest the vector in the scope, highest score first, of one type when given. Raises
        ValueError when the vector's embedder is not the entries'."""
        ...

    def alike(self, scope: Scope, type: str, threshold: float, k: int = 10) -> list[Alike]:
        """Every pair of entries of the type in the scope whose similarity is at or above the threshold, each pair
        once with the lesser id first, highest score first; at most k neighbours are considered per entry. One call,
        so a store with an index answers it there and never one entry at a time from the core."""
        ...

    def clear(self, scope: Scope) -> int:
        """Remove every entry in the scope; how many."""
        ...

    def count(self, scope: Scope) -> int: ...
