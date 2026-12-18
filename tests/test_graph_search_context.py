"""Tests for filtered community search (Phase 20 plan 01).

Real MongoDB, like tests/test_graph_api.py. Community embeddings are built so their cosine
similarity with the query vector ``[1, 0, 0, ...]`` equals the score given to the helper.
"""

import math
import os
from datetime import UTC, datetime

import pytest
from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorClient

from docingest.db.graph_store import (
    ensure_graph_indexes,
    search_communities_by_embedding,
    search_community_matches,
)

TEST_DB_NAME = "docingest_test_graph_search_context"
MONGO_URI = os.environ.get("MONGODB_URI", "mongodb://localhost:27017")
TENANT = "test-tenant"
OTHER_TENANT = "other-tenant"
QUERY = [1.0] + [0.0] * 383


@pytest.fixture()
async def db():
    client = AsyncIOMotorClient(MONGO_URI)
    database = client[TEST_DB_NAME]
    await ensure_graph_indexes(database)
    yield database
    await client.drop_database(TEST_DB_NAME)
    client.close()


def _vec(score: float) -> list[float]:
    return [score, math.sqrt(1 - score**2)] + [0.0] * 382


async def _insert_community(
    db,
    title: str,
    score: float,
    *,
    level: int = 0,
    n_entities: int = 3,
    parent: str | None = None,
    entity_ids: list[str] | None = None,
    tenant: str = TENANT,
) -> str:
    now = datetime.now(UTC)
    res = await db.communities.insert_one(
        {
            "tenant_id": tenant,
            "build_id": None,
            "level": level,
            "title": title,
            "summary": f"summary of {title}",
            "entity_ids": entity_ids
            if entity_ids is not None
            else [str(ObjectId()) for _ in range(n_entities)],
            "parent_community_id": parent,
            "child_community_ids": [],
            "summary_embedding": _vec(score),
            "created_at": now,
            "updated_at": now,
        }
    )
    cid = str(res.inserted_id)
    if parent:
        await db.communities.update_one(
            {"_id": ObjectId(parent)}, {"$push": {"child_community_ids": cid}}
        )
    return cid


def _titles(matches) -> list[str]:
    return [c["title"] for _, c in matches]


# ---------------------------------------------------------------------------
# Store
# ---------------------------------------------------------------------------


async def _four(db):
    await _insert_community(db, "A", 0.9, n_entities=2)
    b = await _insert_community(db, "B", 0.8)
    await _insert_community(db, "C", 0.7, parent=b, level=1)
    await _insert_community(db, "D", 0.6)


async def test_no_filters_matches_plain_ranking(db):
    await _four(db)
    matches, total = await search_community_matches(db, TENANT, QUERY, limit=5)
    assert total == 4
    assert _titles(matches) == ["A", "B", "C", "D"]
    for (score, _), expected in zip(matches, [0.9, 0.8, 0.7, 0.6], strict=True):
        assert abs(score - expected) < 1e-6
    plain = await search_communities_by_embedding(db, TENANT, QUERY, limit=5)
    assert [str(c["_id"]) for _, c in matches] == [str(c["_id"]) for _, c in plain]


async def test_min_entities_drops_small(db):
    await _four(db)
    matches, _ = await search_community_matches(db, TENANT, QUERY, limit=5, min_entities=3)
    assert _titles(matches) == ["B", "C", "D"]


async def test_min_score_drops_weak(db):
    await _four(db)
    matches, total = await search_community_matches(db, TENANT, QUERY, limit=5, min_score=0.65)
    assert _titles(matches) == ["A", "B", "C"]
    matches, total = await search_community_matches(db, TENANT, QUERY, limit=5, min_score=0.95)
    assert matches == []
    assert total == 4


async def test_exclude_nested(db):
    p = await _insert_community(db, "P", 0.90, level=0)
    c = await _insert_community(db, "C", 0.95, level=1, parent=p)
    await _insert_community(db, "S", 0.85, level=1, parent=p)
    await _insert_community(db, "G", 0.80, level=2, parent=c)
    await _insert_community(db, "U", 0.70)
    matches, _ = await search_community_matches(
        db, TENANT, QUERY, limit=3, exclude_nested=True
    )
    assert _titles(matches) == ["C", "S", "U"]
    matches, _ = await search_community_matches(db, TENANT, QUERY, limit=3)
    assert _titles(matches) == ["C", "P", "S"]


async def test_exclude_nested_grandparent(db):
    p = await _insert_community(db, "P", 0.9, level=0)
    c = await _insert_community(db, "C", 0.1, level=1, parent=p)
    await _insert_community(db, "G", 0.8, level=2, parent=c)
    matches, _ = await search_community_matches(
        db, TENANT, QUERY, limit=3, exclude_nested=True, min_score=0.5
    )
    assert _titles(matches) == ["P"]


async def test_limit_respected(db):
    for i in range(6):
        await _insert_community(db, f"X{i}", 0.9 - i * 0.05)
    matches, total = await search_community_matches(db, TENANT, QUERY, limit=3)
    assert len(matches) == 3
    assert total == 6


async def test_tenant_scoped_and_empty(db):
    await _insert_community(db, "other", 0.9, tenant=OTHER_TENANT)
    matches, total = await search_community_matches(db, TENANT, QUERY, limit=5)
    assert (matches, total) == ([], 0)
