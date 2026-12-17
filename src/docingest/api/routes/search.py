import asyncio
import time
from typing import Any, Literal

import structlog
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from docingest.api.auth import ReadScope
from docingest.config import settings
from docingest.db.mongodb import get_db
from docingest.db.qdrant import (
    collection_exists,
    collection_supports_sparse,
    get_qdrant,
    search_chunks,
    search_hybrid,
    search_sparse,
)
from docingest.db.usage import record_usage
from docingest.models.usage import UsageEventType
from docingest.services.embedding import count_tokens, embed_query
from docingest.services.hybrid_search import fuse_rrf
from docingest.services.quota import enforce_quota
from docingest.services.reranker import rerank
from docingest.services.sparse_embedding import embed_sparse_query

router = APIRouter()
log = structlog.get_logger()

SearchMode = Literal["vector", "bm25", "hybrid"]


class SearchFilters(BaseModel):
    content_type: list[str] | None = None
    source_ref: str | None = None


class SearchRequest(BaseModel):
    query: str
    limit: int = Field(default=10, ge=1, le=100)
    filters: SearchFilters | None = None
    rerank: bool = True
    search_mode: SearchMode = Field(
        default="vector",
        description='"vector" (dense), "bm25" (keyword) or "hybrid" (both, fused with RRF). '
        "bm25 and hybrid require HYBRID_SEARCH_ENABLED.",
    )
    hybrid_alpha: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Hybrid weighting: 0 = all BM25, 1 = all vector. Defaults to HYBRID_ALPHA.",
    )


class SearchResult(BaseModel):
    chunk_text: str
    score: float
    doc_id: str
    source_ref: str
    content_type: str
    heading_chain: list[str]
    chunk_index: int


class SearchResponse(BaseModel):
    results: list[SearchResult]
    query_tokens: int
    search_time_ms: int
    search_mode: SearchMode = "vector"


class SearchConfig(BaseModel):
    hybrid_enabled: bool
    hybrid_alpha: float


@router.get("/search/config")
async def search_config(tenant: ReadScope) -> SearchConfig:
    """Whether bm25/hybrid modes are available, and the default ``hybrid_alpha``."""
    return SearchConfig(
        hybrid_enabled=settings.hybrid_search_enabled,
        hybrid_alpha=settings.hybrid_alpha,
    )


@router.post("/search")
async def semantic_search(tenant: ReadScope, request: SearchRequest):
    start = time.monotonic()
    tenant_id = tenant["tenant_id"]

    if request.search_mode != "vector" and not settings.hybrid_search_enabled:
        raise HTTPException(status_code=403, detail="Hybrid search is not enabled")

    db = await get_db()
    await enforce_quota(db, tenant_id, UsageEventType.SEARCH)

    # Retrieve more candidates when reranking
    retrieve_limit = request.limit * 3 if request.rerank else request.limit

    # Build Qdrant filters
    qdrant_filters = {}
    if request.filters:
        if request.filters.content_type:
            qdrant_filters["content_type"] = request.filters.content_type
        if request.filters.source_ref:
            qdrant_filters["source_ref"] = request.filters.source_ref

    scored, token_count = await _retrieve(
        tenant_id, request, retrieve_limit, qdrant_filters or None
    )

    results = [
        SearchResult(
            chunk_text=r.payload["chunk_text"],
            score=score,
            doc_id=r.payload["doc_id"],
            source_ref=r.payload.get("source_ref", ""),
            content_type=r.payload.get("content_type", ""),
            heading_chain=r.payload.get("heading_chain", []),
            chunk_index=r.payload.get("chunk_index", 0),
        )
        for r, score in scored
    ]

    if request.rerank and results:
        results = await rerank(request.query, results, request.limit)

    elapsed_ms = int((time.monotonic() - start) * 1000)

    await record_usage(db, tenant_id, UsageEventType.SEARCH, org_id=tenant.get("org_id"))

    return SearchResponse(
        results=results[: request.limit],
        query_tokens=token_count,
        search_time_ms=elapsed_ms,
        search_mode=request.search_mode,
    )


async def _retrieve(
    tenant_id: str, request: SearchRequest, limit: int, filters: dict | None
) -> tuple[list[tuple[Any, float]], int]:
    """Run retrieval for the requested mode. Returns ``((point, score) list, query_tokens)``."""
    loop = asyncio.get_running_loop()
    qdrant = await get_qdrant()

    if request.search_mode == "vector":
        query_vector, token_count = await loop.run_in_executor(None, embed_query, request.query)
        hits = await search_chunks(qdrant, tenant_id, query_vector, limit, filters)
        return [(h, h.score) for h in hits], token_count

    # bm25 / hybrid need the tenant's collection to carry the sparse vector.
    token_count = count_tokens(request.query)
    if not await collection_exists(qdrant, tenant_id):
        return [], token_count
    if not await collection_supports_sparse(qdrant, tenant_id):
        raise HTTPException(
            status_code=409,
            detail=(
                "This tenant's index has no BM25 vectors yet; it must be re-indexed "
                "(scripts/reindex_hybrid.py) before bm25 or hybrid search can be used"
            ),
        )

    if request.search_mode == "bm25":
        sparse_vector = await loop.run_in_executor(None, embed_sparse_query, request.query)
        hits = await search_sparse(qdrant, tenant_id, sparse_vector, limit, filters)
        return [(h, h.score) for h in hits], token_count

    (dense_vector, token_count), sparse_vector = await asyncio.gather(
        loop.run_in_executor(None, embed_query, request.query),
        loop.run_in_executor(None, embed_sparse_query, request.query),
    )
    dense_hits, sparse_hits = await search_hybrid(
        qdrant, tenant_id, dense_vector, sparse_vector, limit, filters
    )
    alpha = settings.hybrid_alpha if request.hybrid_alpha is None else request.hybrid_alpha
    fused = fuse_rrf(dense_hits, sparse_hits, alpha=alpha, k=settings.hybrid_rrf_k, limit=limit)
    return fused, token_count
