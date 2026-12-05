"""Local Sentence Transformers embedding service and numpy vector helpers."""

from __future__ import annotations

import threading
from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    from sentence_transformers import SentenceTransformer


def pack_embedding(vector: np.ndarray) -> bytes:
    """Serialize a 1-D vector to a compact float32 BLOB for SQLite storage."""
    arr = np.asarray(vector, dtype=np.float32).reshape(-1)
    return arr.tobytes()


def unpack_embedding(blob: bytes) -> np.ndarray:
    """Deserialize a float32 BLOB back into a writable 1-D numpy array."""
    return np.frombuffer(blob, dtype=np.float32).copy()


def cosine_similarity(vec_a: np.ndarray, vec_b: np.ndarray) -> float:
    """Compute cosine similarity between two 1-D vectors in [-1.0, 1.0]."""
    a = np.asarray(vec_a, dtype=np.float32).reshape(-1)
    b = np.asarray(vec_b, dtype=np.float32).reshape(-1)
    if a.shape != b.shape or a.size == 0:
        raise ValueError(f"Incompatible vector shapes: {a.shape} vs {b.shape}")
    norm_a = float(np.linalg.norm(a))
    norm_b = float(np.linalg.norm(b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    score = float(np.dot(a, b) / (norm_a * norm_b))
    return max(-1.0, min(1.0, score))


class EmbeddingService:
    """Lazy-loaded wrapper around a configured SentenceTransformer model."""

    def __init__(self, model_name: str) -> None:
        self.model_name = model_name
        self._model: SentenceTransformer | None = None
        self._lock = threading.Lock()

    def _get_model(self) -> SentenceTransformer:
        if self._model is None:
            with self._lock:
                if self._model is None:
                    from sentence_transformers import SentenceTransformer

                    try:
                        # Prefer locally cached weights first to avoid slow/blocked HF Hub network checks.
                        self._model = SentenceTransformer(
                            self.model_name, local_files_only=True
                        )
                    except Exception:  # noqa: BLE001
                        self._model = SentenceTransformer(self.model_name)
        return self._model

    def warmup(self) -> None:
        """Eagerly load the embedding model into memory so the first request never cold-starts."""
        self._get_model()

    @property
    def is_loaded(self) -> bool:
        """Return True once the underlying SentenceTransformer model is in memory."""
        return self._model is not None

    def embed(self, text: str) -> np.ndarray:
        """Encode a single text string into a float32 numpy vector."""
        model = self._get_model()
        vec = model.encode(text, convert_to_numpy=True)
        return np.asarray(vec, dtype=np.float32).reshape(-1)

    def embed_batch(self, texts: list[str]) -> np.ndarray:
        """Encode multiple strings into a 2-D float32 numpy array."""
        if not texts:
            return np.empty((0, 0), dtype=np.float32)
        model = self._get_model()
        vecs = model.encode(texts, convert_to_numpy=True)
        return np.asarray(vecs, dtype=np.float32)
