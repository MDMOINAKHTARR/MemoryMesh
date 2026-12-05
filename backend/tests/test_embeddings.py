"""Tests for embedding BLOB packing and cosine similarity helpers."""

from __future__ import annotations

import numpy as np
import pytest

from app.llm.embeddings import (
    EmbeddingService,
    cosine_similarity,
    pack_embedding,
    unpack_embedding,
)


def test_pack_and_unpack_embedding_roundtrip() -> None:
    vec = np.array([0.25, -0.5, 1.0, 0.0], dtype=np.float32)
    blob = pack_embedding(vec)
    assert isinstance(blob, bytes)
    assert len(blob) == 4 * 4

    restored = unpack_embedding(blob)
    assert restored.dtype == np.float32
    assert restored.shape == (4,)
    assert np.allclose(restored, vec)


def test_cosine_similarity_cases() -> None:
    a = np.array([1.0, 0.0, 0.0], dtype=np.float32)
    b = np.array([0.0, 1.0, 0.0], dtype=np.float32)
    c = np.array([-1.0, 0.0, 0.0], dtype=np.float32)
    zero = np.zeros(3, dtype=np.float32)

    assert cosine_similarity(a, a) == pytest.approx(1.0, abs=1e-6)
    assert cosine_similarity(a, b) == pytest.approx(0.0, abs=1e-6)
    assert cosine_similarity(a, c) == pytest.approx(-1.0, abs=1e-6)
    assert cosine_similarity(a, zero) == 0.0


def test_cosine_similarity_rejects_mismatched_shapes() -> None:
    a = np.array([1.0, 2.0], dtype=np.float32)
    b = np.array([1.0, 2.0, 3.0], dtype=np.float32)
    with pytest.raises(ValueError):
        cosine_similarity(a, b)


def test_embedding_service_prefers_local_cache_on_warmup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import sentence_transformers

    calls: list[tuple[str, bool | None]] = []

    class FakeModel:
        def encode(self, text: str, convert_to_numpy: bool = True) -> np.ndarray:
            return np.ones(4, dtype=np.float32)

    def fake_st(model_name: str, **kwargs: object) -> FakeModel:
        calls.append((model_name, kwargs.get("local_files_only")))  # type: ignore[arg-type]
        return FakeModel()

    monkeypatch.setattr(sentence_transformers, "SentenceTransformer", fake_st)
    svc = EmbeddingService("all-MiniLM-L6-v2")
    assert svc.is_loaded is False
    svc.warmup()
    assert svc.is_loaded is True
    assert calls == [("all-MiniLM-L6-v2", True)]
