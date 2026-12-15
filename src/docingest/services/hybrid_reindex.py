"""Re-index a tenant's Qdrant collection to add BM25 sparse vectors.

Collections created before ``HYBRID_SEARCH_ENABLED`` was turned on have only the
dense vector. Qdrant (v1.13) cannot add a new vector to an existing collection, so
the collection is rebuilt via a temporary copy:

1. **Build**: create ``<name>__hybrid_reindex`` with the sparse config, copy every
   point into it (same id, payload and dense vector) plus a BM25 vector computed
   from ``payload["chunk_text"]``, then verify the point count.
2. **Swap**: drop the original, re-create it with the sparse config, copy the temp
   collection back, verify the count, drop the temp collection.

The original is only dropped after the temp copy is verified complete. Running it
again after a crash at any step picks up where it stopped:

=================  ======================  ======================================
temp collection    original                action
=================  ======================  ======================================
absent             absent                  skip (``missing``)
absent             has sparse              skip (``already_hybrid``)
absent             dense-only              build + swap
present            dense-only              stale partial build: drop temp, rebuild
present            absent / has sparse     swap (temp is complete)
=================  ======================  ======================================

Ingestion for the tenant must be stopped while this runs (stop the chunker
workers). Chunks written to the original during a rebuild would be lost.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

import structlog
from qdrant_client import AsyncQdrantClient
from qdrant_client.models import PointStruct, Record, SparseVector

from docingest.db import qdrant as qdb
from docingest.services.sparse_embedding import embed_sparse_texts

log = structlog.get_logger()

TEMP_SUFFIX = "__hybrid_reindex"

SparseEmbedFn = Callable[[list[str]], list[SparseVector]]
Outcome = Literal["reindexed", "resumed", "already_hybrid", "missing"]


class ReindexError(RuntimeError):
    """Raised when a copy fails verification. The temp collection is kept."""


@dataclass(frozen=True)
class ReindexResult:
    tenant_id: str
    outcome: Outcome
    points: int = 0


def temp_collection_name(tenant_id: str) -> str:
    return qdb.tenant_collection_name(tenant_id) + TEMP_SUFFIX


async def list_reindex_candidates(client: AsyncQdrantClient) -> list[str]:
    """Return tenant ids that have a collection or a leftover temp collection."""
    names = {c.name for c in (await client.get_collections()).collections}
    tenants: set[str] = set()
    for name in names:
        if not name.startswith(qdb.TENANT_COLLECTION_PREFIX):
            continue
        base = name.removesuffix(TEMP_SUFFIX)
        tenants.add(base.removeprefix(qdb.TENANT_COLLECTION_PREFIX))
    return sorted(tenants)


async def plan_tenant(client: AsyncQdrantClient, tenant_id: str) -> Outcome | Literal["build"]:
    """Return what ``reindex_tenant`` would do, without changing anything."""
    name = qdb.tenant_collection_name(tenant_id)
    names = {c.name for c in (await client.get_collections()).collections}
    original_exists = name in names
    original_sparse = original_exists and await qdb.collection_name_supports_sparse(client, name)

    if temp_collection_name(tenant_id) in names:
        return "build" if original_exists and not original_sparse else "resumed"
    if not original_exists:
        return "missing"
    return "already_hybrid" if original_sparse else "build"


async def reindex_tenant(
    client: AsyncQdrantClient,
    tenant_id: str,
    *,
    batch_size: int = 256,
    embed_fn: SparseEmbedFn = embed_sparse_texts,
) -> ReindexResult:
    """Rebuild one tenant's collection with BM25 sparse vectors. Idempotent."""
    name = qdb.tenant_collection_name(tenant_id)
    temp = temp_collection_name(tenant_id)
    bound = log.bind(tenant_id=tenant_id, collection=name)

    plan = await plan_tenant(client, tenant_id)
    if plan in ("missing", "already_hybrid"):
        bound.info("hybrid_reindex_skipped", reason=plan)
        return ReindexResult(tenant_id, plan)

    if plan == "build":
        if await client.collection_exists(temp):
            bound.warning("hybrid_reindex_dropping_stale_temp", temp=temp)
            await client.delete_collection(temp)
        await qdb.create_collection_by_name(client, temp, sparse=True)
        copied = await _copy_points(
            client, name, temp, batch_size=batch_size, embed_fn=embed_fn
        )
        await _verify_count(client, name, temp)
        bound.info("hybrid_reindex_built", temp=temp, points=copied)
    else:
        bound.info("hybrid_reindex_resuming_swap", temp=temp)

    # Swap: the temp collection is verified complete from here on.
    if await client.collection_exists(name):
        await client.delete_collection(name)
    qdb._known_collections.discard(name)
    qdb._sparse_collections.discard(name)

    await qdb.create_collection_by_name(client, name, sparse=True)
    copied = await _copy_points(client, temp, name, batch_size=batch_size, embed_fn=None)
    await _verify_count(client, temp, name)
    await client.delete_collection(temp)

    qdb._known_collections.add(name)
    qdb._sparse_collections.add(name)
    bound.info("hybrid_reindex_complete", points=copied)
    return ReindexResult(tenant_id, "reindexed" if plan == "build" else "resumed", copied)


async def _copy_points(
    client: AsyncQdrantClient,
    source: str,
    target: str,
    *,
    batch_size: int,
    embed_fn: SparseEmbedFn | None,
) -> int:
    """Copy all points from ``source`` to ``target``, keeping ids and payloads.

    With ``embed_fn``, each point gets a BM25 vector computed from its
    ``chunk_text`` payload. Without it, vectors are copied as-is.
    """
    loop = asyncio.get_running_loop()
    offset = None
    total = 0
    while True:
        records, offset = await client.scroll(
            collection_name=source,
            limit=batch_size,
            offset=offset,
            with_payload=True,
            with_vectors=True,
        )
        if records:
            if embed_fn is None:
                points = [
                    PointStruct(id=r.id, vector=r.vector, payload=r.payload) for r in records
                ]
            else:
                points = await _with_sparse(records, embed_fn, loop)
            await client.upsert(collection_name=target, points=points, wait=True)
            total += len(points)
        if offset is None:
            return total


async def _with_sparse(
    records: list[Record], embed_fn: SparseEmbedFn, loop: asyncio.AbstractEventLoop
) -> list[PointStruct]:
    texts = [(r.payload or {}).get("chunk_text") or "" for r in records]
    to_embed = [i for i, t in enumerate(texts) if t.strip()]
    sparse = await loop.run_in_executor(None, embed_fn, [texts[i] for i in to_embed])
    sparse_by_index = dict(zip(to_embed, sparse, strict=True))

    points = []
    for i, r in enumerate(records):
        vector: dict = {"": _dense(r)}
        if i in sparse_by_index:
            vector[qdb.SPARSE_VECTOR_NAME] = sparse_by_index[i]
        points.append(PointStruct(id=r.id, vector=vector, payload=r.payload))
    return points


def _dense(record: Record) -> list[float]:
    vector = record.vector
    if isinstance(vector, dict):
        vector = vector.get("")
    if not isinstance(vector, list):
        raise ReindexError(f"point {record.id} has no unnamed dense vector")
    return vector


async def _verify_count(client: AsyncQdrantClient, source: str, target: str) -> None:
    expected = (await client.count(source, exact=True)).count
    actual = (await client.count(target, exact=True)).count
    if expected != actual:
        raise ReindexError(
            f"copy {source} -> {target} incomplete: {actual}/{expected} points; "
            "re-run to retry (temp collection is kept)"
        )
