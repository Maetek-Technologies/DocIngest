"""Tests for docingest.services.sparse_embedding.

The FastEmbed model is replaced with a fake so tests are fast and offline-safe.
"""

from __future__ import annotations

import numpy as np
from qdrant_client.models import SparseVector

from docingest.config import settings
from docingest.services import sparse_embedding


class _FakeEmbedding:
    def __init__(self, indices, values):
        self.indices = np.array(indices)
        self.values = np.array(values)


class _FakeModel:
    def __init__(self):
        self.embed_calls: list[list[str]] = []

    def embed(self, texts):
        self.embed_calls.append(list(texts))
        return [_FakeEmbedding([len(t)], [1.0]) for t in texts]

    def query_embed(self, query):
        return [_FakeEmbedding([1, 2], [1.0, 1.0])]


def test_embed_sparse_texts_batches_and_converts(monkeypatch):
    model = _FakeModel()
    monkeypatch.setattr(sparse_embedding, "_get_model", lambda: model)
    monkeypatch.setattr(settings, "embedding_batch_size", 2)

    out = sparse_embedding.embed_sparse_texts(["a", "bb", "ccc"])

    assert model.embed_calls == [["a", "bb"], ["ccc"]]
    assert out == [
        SparseVector(indices=[1], values=[1.0]),
        SparseVector(indices=[2], values=[1.0]),
        SparseVector(indices=[3], values=[1.0]),
    ]
    # Plain Python types, not numpy scalars (Qdrant/pydantic serialization).
    assert type(out[0].indices[0]) is int


def test_embed_sparse_query(monkeypatch):
    monkeypatch.setattr(sparse_embedding, "_get_model", lambda: _FakeModel())
    assert sparse_embedding.embed_sparse_query("q") == SparseVector(
        indices=[1, 2], values=[1.0, 1.0]
    )
