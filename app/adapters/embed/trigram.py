"""A lexical Embedder in code: a text as the bag of its character trigrams, hashed into a fixed dimension, as a unit
vector. Two names that share most of their letters in order score high, payments-api against payments api svc, and
unrelated names score near zero. It calls nothing, costs nothing and is the same on every run, so it is the
embedder the tests use and the one a deployment starts on; a model's embeddings, which know that a gateway and an
API are alike, are another adapter under the same port, chosen by the owner."""
from __future__ import annotations

import hashlib
import math
import re
from collections.abc import Sequence

from app.core.ports.vector import Embedding

NAME = "trigram"


def _fold(text: str) -> str:
    """Lower case, letters and digits, one space between words: what two sources are likely to agree on."""
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text.lower()).split())


def _grams(text: str) -> list[str]:
    padded = f" {_fold(text)} "
    return [padded[i:i + 3] for i in range(len(padded) - 2)] if len(padded) >= 3 else [padded]


class TrigramEmbedder:
    def __init__(self, dimension: int = 1024):
        self._dimension = dimension

    def describe(self) -> Embedding:
        return Embedding(name=NAME, dimension=self._dimension)

    def embed(self, texts: Sequence[str]) -> list[tuple[float, ...]]:
        out = []
        for text in texts:
            v = [0.0] * self._dimension
            for g in _grams(text):
                h = hashlib.blake2b(g.encode(), digest_size=4).digest()
                v[int.from_bytes(h, "big") % self._dimension] += 1.0
            norm = math.sqrt(sum(x * x for x in v)) or 1.0
            out.append(tuple(x / norm for x in v))
        return out
