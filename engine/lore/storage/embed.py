"""Text to vector (DESIGN.md, "Ingest"): all-MiniLM-L6-v2 through fastembed, local ONNX, no outside service.

Vectors are unit-normalized, so cosine similarity is a dot product. A deterministic fake gives tests the same
shape (dimension, unit norm) without loading a model.
"""
from __future__ import annotations

import hashlib
import math
import threading

from .. import config

MODEL = "sentence-transformers/all-MiniLM-L6-v2"
DIMENSION = 384
_model = None
_lock = threading.Lock()


def model_name() -> str:
    return config.env("LORE_EMBED_MODEL", MODEL)


def _unit(v: list[float]) -> list[float]:
    n = math.sqrt(sum(x * x for x in v))
    if n == 0:
        raise ValueError("cannot normalize a zero vector")
    return [x / n for x in v]


def embed(texts: list[str]) -> list[list[float]]:
    """One unit-normalized vector per text."""
    global _model
    if any(not t.strip() for t in texts):
        raise ValueError("cannot embed an empty text")
    if config.env("LORE_EMBED_FAKE"):
        return [fake(t) for t in texts]
    with _lock:
        if _model is None:
            from fastembed import TextEmbedding
            _model = TextEmbedding(model_name=model_name(), cache_dir=str(config.STATE_DIR / "models"))
        out = [_unit([float(x) for x in v]) for v in _model.embed(texts)]
    if any(len(v) != DIMENSION for v in out):
        raise ValueError(f"{model_name()} returned vectors of the wrong size")
    return out


def fake(text: str) -> list[float]:
    """Deterministic, unit-normalized, the right size: for tests."""
    h = hashlib.sha256(text.encode()).digest()
    return _unit([((h[i % 32] + i) % 97) / 97 - 0.5 for i in range(DIMENSION)])


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))
