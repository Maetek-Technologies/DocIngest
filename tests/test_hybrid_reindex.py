"""Tests for docingest.services.hybrid_reindex.

Runs against qdrant-client's in-memory local mode with a fake sparse embedder.
"""

from __future__ import annotations

import pytest
from qdrant_client import AsyncQdrantClient
from qdrant_client.models import PointStruct, SparseVector

from docingest.config import settings
from docingest.db import qdrant as qdb
from docingest.services import hybrid_reindex as hr

TENANT = "t1"
NAME = "tenant_t1"
TEMP = "tenant_t1__hybrid_reindex"
DIM = 4


def fake_embed(texts: list[str]) -> list[SparseVector]:
    """One term per text: term id = len(text)."""
    return [SparseVector(indices=[len(t)], values=[1.0]) for t in texts]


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


def _dense(i: int) -> list[float]:
    v = [0.0] * DIM
    v[i % DIM] = 1.0
    return v


async def _legacy_collection(client, n: int = 5) -> None:
    await qdb.create_collection_by_name(client, NAME, sparse=False)
    await client.upsert(
        NAME,
        points=[
            PointStruct(
                id=i,
                vector=_dense(i),
                payload={"doc_id": f"d{i}", "chunk_text": "x" * (i + 1)},
            )
            for i in range(n)
        ],
        wait=True,
    )


async def _names(client) -> set[str]:
    return {c.name for c in (await client.get_collections()).collections}


async def test_reindex_adds_sparse_and_preserves_points(client):
    await _legacy_collection(client, n=5)

    result = await hr.reindex_tenant(client, TENANT, batch_size=2, embed_fn=fake_embed)

    assert result == hr.ReindexResult(TENANT, "reindexed", 5)
    assert await _names(client) == {NAME}
    qdb._sparse_collections.clear()
    assert await qdb.collection_supports_sparse(client, TENANT)

    records, _ = await client.scroll(NAME, limit=10, with_payload=True, with_vectors=True)
    by_id = {r.id: r for r in records}
    assert sorted(by_id) == [0, 1, 2, 3, 4]
    assert by_id[2].payload == {"doc_id": "d2", "chunk_text": "xxx"}
    assert by_id[2].vector[""] == _dense(2)

    # chunk_text "xxx" -> term 3 under the fake embedder.
    hits = await qdb.search_sparse(client, TENANT, SparseVector(indices=[3], values=[1.0]))
    assert [h.id for h in hits] == [2]


async def test_skips_hybrid_and_missing(client):
    assert (await hr.reindex_tenant(client, TENANT, embed_fn=fake_embed)).outcome == "missing"

    await qdb.create_collection_by_name(client, NAME, sparse=True)
    result = await hr.reindex_tenant(client, TENANT, embed_fn=fake_embed)
    assert result.outcome == "already_hybrid"


async def test_point_without_text_keeps_dense_only(client):
    await qdb.create_collection_by_name(client, NAME, sparse=False)
    await client.upsert(
        NAME,
        points=[
            PointStruct(id=1, vector=_dense(1), payload={"chunk_text": "  "}),
            PointStruct(id=2, vector=_dense(2), payload={"chunk_text": "ab"}),
        ],
        wait=True,
    )

    result = await hr.reindex_tenant(client, TENANT, embed_fn=fake_embed)

    assert result.points == 2
    records, _ = await client.scroll(NAME, with_vectors=True)
    vectors = {r.id: r.vector for r in records}
    assert qdb.SPARSE_VECTOR_NAME not in vectors[1]
    assert qdb.SPARSE_VECTOR_NAME in vectors[2]


async def test_stale_partial_temp_is_rebuilt(client):
    await _legacy_collection(client, n=3)
    # Simulate a crash mid-build: temp exists but holds only one point.
    await qdb.create_collection_by_name(client, TEMP, sparse=True)
    await client.upsert(TEMP, points=[PointStruct(id=99, vector={"": _dense(0)})], wait=True)

    assert await hr.plan_tenant(client, TENANT) == "build"
    result = await hr.reindex_tenant(client, TENANT, embed_fn=fake_embed)

    assert result == hr.ReindexResult(TENANT, "reindexed", 3)
    records, _ = await client.scroll(NAME)
    assert sorted(r.id for r in records) == [0, 1, 2]
    assert await _names(client) == {NAME}


async def test_resumes_swap_after_original_dropped(client):
    await _legacy_collection(client, n=3)
    # Simulate a crash right after the original was dropped in the swap phase.
    await qdb.create_collection_by_name(client, TEMP, sparse=True)
    await hr._copy_points(client, NAME, TEMP, batch_size=10, embed_fn=fake_embed)
    await client.delete_collection(NAME)

    assert await hr.plan_tenant(client, TENANT) == "resumed"
    result = await hr.reindex_tenant(client, TENANT, embed_fn=fake_embed)

    assert result == hr.ReindexResult(TENANT, "resumed", 3)
    assert await _names(client) == {NAME}
    assert await qdb.collection_supports_sparse(client, TENANT)


async def test_list_candidates_includes_orphaned_temp(client):
    await qdb.create_collection_by_name(client, "tenant_a", sparse=False)
    await qdb.create_collection_by_name(client, "tenant_b__hybrid_reindex", sparse=True)
    await qdb.create_collection_by_name(client, "unrelated", sparse=False)

    assert await hr.list_reindex_candidates(client) == ["a", "b"]
