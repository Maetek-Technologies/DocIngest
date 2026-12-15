"""Tests for the sparse/hybrid additions to docingest.db.qdrant.

Runs against qdrant-client's in-memory local mode, so no Qdrant server is needed.
Sparse vectors are hand-built (term id -> weight) to keep tests fast and offline-safe.
"""

from __future__ import annotations

import pytest
from qdrant_client import AsyncQdrantClient
from qdrant_client.models import PointStruct, SparseVector

from docingest.config import settings
from docingest.db import qdrant as qdb

TENANT = "t1"
DIM = 4


@pytest.fixture
async def client(monkeypatch):
    monkeypatch.setattr(settings, "embedding_dimensions", DIM)
    qdb._known_collections.clear()
    qdb._sparse_collections.clear()
    c = AsyncQdrantClient(location=":memory:")
    yield c
    await c.close()
    qdb._known_collections.clear()
    qdb._sparse_collections.clear()


def _point(pid: int, dense: list[float], sparse: SparseVector | None, text: str) -> PointStruct:
    vector = dense if sparse is None else {"": dense, qdb.SPARSE_VECTOR_NAME: sparse}
    return PointStruct(
        id=pid, vector=vector, payload={"doc_id": f"d{pid}", "chunk_text": text}
    )


async def test_collection_created_with_sparse_when_enabled(client, monkeypatch):
    monkeypatch.setattr(settings, "hybrid_search_enabled", True)
    await qdb.ensure_collection(client, TENANT)
    assert await qdb.collection_supports_sparse(client, TENANT)


async def test_legacy_collection_reports_no_sparse(client, monkeypatch):
    monkeypatch.setattr(settings, "hybrid_search_enabled", False)
    await qdb.ensure_collection(client, TENANT)
    assert not await qdb.collection_supports_sparse(client, TENANT)
    # Negative results are not cached (re-index may add sparse support later).
    assert "tenant_t1" not in qdb._sparse_collections


async def test_delete_collection_clears_sparse_cache(client, monkeypatch):
    monkeypatch.setattr(settings, "hybrid_search_enabled", True)
    await qdb.ensure_collection(client, TENANT)
    assert await qdb.collection_supports_sparse(client, TENANT)
    await qdb.delete_collection(client, TENANT)
    assert "tenant_t1" not in qdb._sparse_collections


async def test_sparse_and_hybrid_search(client, monkeypatch):
    monkeypatch.setattr(settings, "hybrid_search_enabled", True)
    await qdb.ensure_collection(client, TENANT)

    # Point 1 is the dense nearest neighbour; point 2 holds the exact keyword (term 42).
    await qdb.upsert_chunks(
        client,
        TENANT,
        [
            _point(1, [1.0, 0.0, 0.0, 0.0], SparseVector(indices=[7], values=[1.0]), "a"),
            _point(2, [0.0, 1.0, 0.0, 0.0], SparseVector(indices=[42], values=[1.0]), "b"),
        ],
    )
    query_sparse = SparseVector(indices=[42], values=[1.0])

    sparse_hits = await qdb.search_sparse(client, TENANT, query_sparse, limit=5)
    assert [p.id for p in sparse_hits] == [2]

    dense_hits, sparse_hits = await qdb.search_hybrid(
        client, TENANT, [1.0, 0.0, 0.0, 0.0], query_sparse, limit=5
    )
    assert dense_hits[0].id == 1
    assert [p.id for p in sparse_hits] == [2]


async def test_hybrid_search_applies_filters(client, monkeypatch):
    monkeypatch.setattr(settings, "hybrid_search_enabled", True)
    await qdb.ensure_collection(client, TENANT)
    term = SparseVector(indices=[42], values=[1.0])
    await qdb.upsert_chunks(
        client,
        TENANT,
        [
            _point(1, [1.0, 0.0, 0.0, 0.0], term, "a"),
            _point(2, [0.9, 0.1, 0.0, 0.0], term, "b"),
        ],
    )

    dense_hits, sparse_hits = await qdb.search_hybrid(
        client, TENANT, [1.0, 0.0, 0.0, 0.0], term, limit=5, filters={"doc_id": "d2"}
    )
    assert [p.id for p in dense_hits] == [2]
    assert [p.id for p in sparse_hits] == [2]
