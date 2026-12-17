"""Tests for search_mode (vector / bm25 / hybrid) on POST /v1/search.

Calls the route handler directly against qdrant-client's in-memory mode. MongoDB,
quota, usage, embeddings and the reranker are faked so no services are needed.
"""

from __future__ import annotations

import pytest
from fastapi import HTTPException
from qdrant_client import AsyncQdrantClient
from qdrant_client.models import PointStruct, SparseVector

from docingest.api.routes import search as route
from docingest.config import settings
from docingest.db import qdrant as qdb

TENANT = {"tenant_id": "t1", "key_id": "k"}
DIM = 4

# Point 1 is the dense nearest neighbour of the query; point 2 holds the query
# keyword (term 42); point 3 matches neither.
DENSE_QUERY = [1.0, 0.0, 0.0, 0.0]
KEYWORD = SparseVector(indices=[42], values=[1.0])


@pytest.fixture
async def qdrant(monkeypatch):
    monkeypatch.setattr(settings, "embedding_dimensions", DIM)
    monkeypatch.setattr(settings, "hybrid_search_enabled", True)
    qdb._known_collections.clear()
    qdb._sparse_collections.clear()
    client = AsyncQdrantClient(location=":memory:")

    async def _get_qdrant():
        return client

    async def _noop(*args, **kwargs):
        return None

    usage: list = []

    async def _record_usage(*args, **kwargs):
        usage.append(args)

    monkeypatch.setattr(route, "get_qdrant", _get_qdrant)
    monkeypatch.setattr(route, "get_db", _noop)
    monkeypatch.setattr(route, "enforce_quota", _noop)
    monkeypatch.setattr(route, "record_usage", _record_usage)
    monkeypatch.setattr(route, "embed_query", lambda q: (DENSE_QUERY, 3))
    monkeypatch.setattr(route, "embed_sparse_query", lambda q: KEYWORD)
    client.usage = usage
    yield client
    await client.close()
    qdb._known_collections.clear()
    qdb._sparse_collections.clear()


async def _seed(client, *, sparse: bool = True) -> None:
    await qdb.create_collection_by_name(client, "tenant_t1", sparse=sparse)

    def point(pid, dense, terms, content_type="pdf"):
        vector = {"": dense}
        if sparse and terms:
            vector[qdb.SPARSE_VECTOR_NAME] = SparseVector(
                indices=terms, values=[1.0] * len(terms)
            )
        return PointStruct(
            id=pid,
            vector=vector if sparse else dense,
            payload={
                "doc_id": f"d{pid}",
                "chunk_text": f"chunk {pid}",
                "chunk_index": 0,
                "content_type": content_type,
            },
        )

    await client.upsert(
        "tenant_t1",
        points=[
            point(1, [1.0, 0.0, 0.0, 0.0], [7]),
            point(2, [0.0, 1.0, 0.0, 0.0], [42], content_type="html"),
            point(3, [0.0, 0.0, 1.0, 0.0], [9]),
        ],
        wait=True,
    )


async def _search(**kwargs):
    request = route.SearchRequest(query="q", rerank=False, **kwargs)
    return await route.semantic_search(tenant=TENANT, request=request)


async def test_vector_mode_is_default_and_unchanged(qdrant):
    await _seed(qdrant)
    res = await _search(limit=1)
    assert res.search_mode == "vector"
    assert [r.doc_id for r in res.results] == ["d1"]
    assert res.query_tokens == 3
    assert len(qdrant.usage) == 1


async def test_bm25_mode_returns_keyword_match_only(qdrant):
    await _seed(qdrant)
    res = await _search(search_mode="bm25")
    assert res.search_mode == "bm25"
    assert [r.doc_id for r in res.results] == ["d2"]


async def test_hybrid_mode_fuses_both_lists(qdrant):
    await _seed(qdrant)
    res = await _search(search_mode="hybrid", limit=3)
    ids = [r.doc_id for r in res.results]
    # d2 is first in BM25 and also in the dense list, so it outranks d1 (dense only).
    assert ids[:2] == ["d2", "d1"]
    assert all(0.0 < r.score <= 1.0 for r in res.results)


async def test_hybrid_alpha_one_is_dense_ranking(qdrant):
    await _seed(qdrant)
    res = await _search(search_mode="hybrid", hybrid_alpha=1.0, limit=3)
    assert [r.doc_id for r in res.results][0] == "d1"


async def test_hybrid_mode_applies_filters(qdrant):
    await _seed(qdrant)
    res = await _search(
        search_mode="hybrid", filters=route.SearchFilters(content_type=["pdf"]), limit=5
    )
    assert "d2" not in [r.doc_id for r in res.results]


async def test_rerank_receives_fused_candidates(qdrant, monkeypatch):
    await _seed(qdrant)
    seen = {}

    async def fake_rerank(query, results, top_k):
        seen["ids"] = [r.doc_id for r in results]
        return list(reversed(results))

    monkeypatch.setattr(route, "rerank", fake_rerank)
    request = route.SearchRequest(query="q", search_mode="hybrid", limit=1)
    res = await route.semantic_search(tenant=TENANT, request=request)
    assert seen["ids"][0] == "d2"
    assert len(res.results) == 1


@pytest.mark.parametrize("mode", ["bm25", "hybrid"])
async def test_sparse_modes_forbidden_when_disabled(qdrant, monkeypatch, mode):
    monkeypatch.setattr(settings, "hybrid_search_enabled", False)
    with pytest.raises(HTTPException) as exc:
        await _search(search_mode=mode)
    assert exc.value.status_code == 403
    assert qdrant.usage == []


async def test_sparse_mode_on_legacy_collection_is_conflict(qdrant):
    await _seed(qdrant, sparse=False)
    with pytest.raises(HTTPException) as exc:
        await _search(search_mode="hybrid")
    assert exc.value.status_code == 409
    assert "reindex_hybrid" in exc.value.detail


async def test_sparse_mode_without_collection_returns_empty(qdrant):
    res = await _search(search_mode="bm25")
    assert res.results == []


def test_hybrid_alpha_is_validated():
    with pytest.raises(ValueError):
        route.SearchRequest(query="q", hybrid_alpha=1.5)


@pytest.mark.parametrize("enabled", [True, False])
async def test_search_config_reflects_settings(monkeypatch, enabled):
    monkeypatch.setattr(settings, "hybrid_search_enabled", enabled)
    monkeypatch.setattr(settings, "hybrid_alpha", 0.4)
    config = await route.search_config(tenant=TENANT)
    assert config.hybrid_enabled is enabled
    assert config.hybrid_alpha == 0.4
