import asyncio

import structlog
from qdrant_client import AsyncQdrantClient
from qdrant_client.http.exceptions import UnexpectedResponse
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    MatchAny,
    MatchValue,
    Modifier,
    PointStruct,
    QueryRequest,
    SparseIndexParams,
    SparseVector,
    SparseVectorParams,
    VectorParams,
)

from docingest.config import settings

logger = structlog.get_logger()

# Name of the BM25 sparse vector. The dense vector stays unnamed (the default "")
# so collections created before hybrid search keep working unchanged.
SPARSE_VECTOR_NAME = "bm25"

TENANT_COLLECTION_PREFIX = "tenant_"

_client: AsyncQdrantClient | None = None


def tenant_collection_name(tenant_id: str) -> str:
    return f"{TENANT_COLLECTION_PREFIX}{tenant_id}"


async def get_qdrant() -> AsyncQdrantClient:
    global _client
    if _client is None:
        _client = AsyncQdrantClient(host=settings.qdrant_host, port=settings.qdrant_port)
    return _client


async def close_qdrant() -> None:
    global _client
    if _client:
        await _client.close()
        _client = None
    _known_collections.clear()
    _sparse_collections.clear()


_known_collections: set[str] = set()
# Collections confirmed to have the sparse vector config. Only positives are cached:
# a legacy collection may be re-created with sparse support by the re-index script.
_sparse_collections: set[str] = set()
_collection_lock = asyncio.Lock()


async def collection_exists(client: AsyncQdrantClient, tenant_id: str) -> bool:
    """Return True if the tenant's Qdrant collection exists.

    Uses the module-level _known_collections cache to avoid redundant RPCs.
    """
    name = tenant_collection_name(tenant_id)
    if name in _known_collections:
        return True
    collections = await client.get_collections()
    existing = {c.name for c in collections.collections}
    _known_collections.update(existing)
    return name in existing


async def ensure_collection(client: AsyncQdrantClient, tenant_id: str) -> None:
    name = tenant_collection_name(tenant_id)
    if name in _known_collections:
        return
    async with _collection_lock:
        # Re-check after acquiring lock
        if name in _known_collections:
            return
        collections = await client.get_collections()
        existing = {c.name for c in collections.collections}
        _known_collections.update(existing)
        if name not in existing:
            await create_collection_by_name(
                client, name, sparse=settings.hybrid_search_enabled
            )
            _known_collections.add(name)


async def create_collection_by_name(
    client: AsyncQdrantClient, name: str, *, sparse: bool
) -> None:
    """Create a chunk collection with the canonical config.

    The dense vector is unnamed; ``sparse=True`` adds the BM25 sparse vector with
    server-side IDF. A concurrent create by another replica (409 / "already
    exists") is treated as success. Does not touch the module caches.
    """
    sparse_config = None
    if sparse:
        sparse_config = {
            SPARSE_VECTOR_NAME: SparseVectorParams(
                modifier=Modifier.IDF,
                index=SparseIndexParams(on_disk=True),
            )
        }
    try:
        await client.create_collection(
            collection_name=name,
            vectors_config=VectorParams(
                size=settings.embedding_dimensions,
                distance=Distance.COSINE,
                on_disk=True,
            ),
            sparse_vectors_config=sparse_config,
            on_disk_payload=True,
            optimizers_config={"indexing_threshold": 20000},
        )
    except UnexpectedResponse as exc:
        if exc.status_code == 409 or (exc.content and b"already exists" in exc.content):
            logger.info(
                "collection_already_exists",
                collection=name,
                msg="created by another replica; treating as success",
            )
        else:
            raise


async def collection_supports_sparse(client: AsyncQdrantClient, tenant_id: str) -> bool:
    """Return True if the tenant's collection has the BM25 sparse vector configured.

    Collections created before hybrid search was enabled lack it and must be
    re-indexed (``scripts/reindex_hybrid.py``) before sparse/hybrid queries work.
    """
    return await collection_name_supports_sparse(client, tenant_collection_name(tenant_id))


async def collection_name_supports_sparse(client: AsyncQdrantClient, name: str) -> bool:
    """Like ``collection_supports_sparse`` but takes a raw collection name."""
    if name in _sparse_collections:
        return True
    info = await client.get_collection(name)
    sparse = info.config.params.sparse_vectors or {}
    if SPARSE_VECTOR_NAME in sparse:
        _sparse_collections.add(name)
        return True
    return False


async def upsert_chunks(
    client: AsyncQdrantClient,
    tenant_id: str,
    points: list[PointStruct],
    batch_size: int = 100,
) -> None:
    name = tenant_collection_name(tenant_id)
    if len(points) <= batch_size:
        await client.upsert(collection_name=name, points=points)
    else:
        for i in range(0, len(points), batch_size):
            await client.upsert(collection_name=name, points=points[i : i + batch_size])


async def delete_doc_chunks(
    client: AsyncQdrantClient,
    tenant_id: str,
    doc_id: str,
) -> None:
    await client.delete(
        collection_name=tenant_collection_name(tenant_id),
        points_selector=Filter(
            must=[FieldCondition(key="doc_id", match=MatchValue(value=doc_id))]
        ),
    )


async def get_doc_chunks(
    client: AsyncQdrantClient,
    tenant_id: str,
    doc_id: str,
) -> list:
    """Scroll through all chunks for a doc_id in a tenant collection."""
    name = tenant_collection_name(tenant_id)
    all_points = []
    offset = None

    while True:
        points, next_offset = await client.scroll(
            collection_name=name,
            scroll_filter=Filter(
                must=[FieldCondition(key="doc_id", match=MatchValue(value=doc_id))]
            ),
            limit=100,
            offset=offset,
            with_payload=True,
            with_vectors=False,
        )
        all_points.extend(points)
        if next_offset is None:
            break
        offset = next_offset

    return all_points


def _build_filter(filters: dict | None) -> Filter | None:
    if not filters:
        return None
    conditions = []
    for key, value in filters.items():
        if isinstance(value, list):
            conditions.append(FieldCondition(key=key, match=MatchAny(any=value)))
        else:
            conditions.append(FieldCondition(key=key, match=MatchValue(value=value)))
    return Filter(must=conditions)


async def search_chunks(
    client: AsyncQdrantClient,
    tenant_id: str,
    query_vector: list[float],
    limit: int = 10,
    filters: dict | None = None,
) -> list:
    response = await client.query_points(
        collection_name=tenant_collection_name(tenant_id),
        query=query_vector,
        limit=limit,
        query_filter=_build_filter(filters),
        with_payload=True,
    )
    return response.points


async def search_sparse(
    client: AsyncQdrantClient,
    tenant_id: str,
    query_vector: SparseVector,
    limit: int = 10,
    filters: dict | None = None,
) -> list:
    """BM25 retrieval against the tenant's sparse vector."""
    response = await client.query_points(
        collection_name=tenant_collection_name(tenant_id),
        query=query_vector,
        using=SPARSE_VECTOR_NAME,
        limit=limit,
        query_filter=_build_filter(filters),
        with_payload=True,
    )
    return response.points


async def search_hybrid(
    client: AsyncQdrantClient,
    tenant_id: str,
    dense_vector: list[float],
    sparse_vector: SparseVector,
    limit: int = 10,
    filters: dict | None = None,
) -> tuple[list, list]:
    """Run dense and sparse retrieval in one round-trip.

    Returns ``(dense_points, sparse_points)``, each in rank order. Fusion is done
    by the caller so the dense/sparse weighting (``hybrid_alpha``) can be applied.
    """
    qdrant_filter = _build_filter(filters)
    dense_resp, sparse_resp = await client.query_batch_points(
        collection_name=tenant_collection_name(tenant_id),
        requests=[
            QueryRequest(
                query=dense_vector, limit=limit, filter=qdrant_filter, with_payload=True
            ),
            QueryRequest(
                query=sparse_vector,
                using=SPARSE_VECTOR_NAME,
                limit=limit,
                filter=qdrant_filter,
                with_payload=True,
            ),
        ],
    )
    return dense_resp.points, sparse_resp.points


async def delete_collection(client: AsyncQdrantClient, tenant_id: str) -> None:
    name = tenant_collection_name(tenant_id)
    collections = await client.get_collections()
    if name in [c.name for c in collections.collections]:
        await client.delete_collection(name)
    _known_collections.discard(name)
    _sparse_collections.discard(name)
