"""A model Embedder: all-MiniLM-L6-v2, a small sentence-embedding model run in process through fastembed (ONNX),
384 dimensions, no network once the model is cached. It knows that a gateway and an API are alike where the
trigram embedder sees only letters, and it is the owner's pick of 2026-12-17. The model is read from the cache
directory LORE_EMBED_CACHE names, or fastembed's own default when blank; a first run with no cache downloads it."""
from __future__ import annotations

import math
from collections.abc import Sequence

from fastembed import TextEmbedding

from app.core.ports.vector import Embedding

MODEL = "sentence-transformers/all-MiniLM-L6-v2"
NAME = "minilm-l6-v2"


class MiniLMEmbedder:
    def __init__(self, cache_dir: str = ""):
        self._model = TextEmbedding(MODEL, cache_dir=cache_dir or None)
        self._dimension = 384

    def describe(self) -> Embedding:
        return Embedding(name=NAME, dimension=self._dimension, extra={"model": MODEL})

    def embed(self, texts: Sequence[str]) -> list[tuple[float, ...]]:
        out = []
        for v in self._model.embed(list(texts)):
            values = [float(x) for x in v]
            norm = math.sqrt(sum(x * x for x in values)) or 1.0
            out.append(tuple(x / norm for x in values))
        return out
