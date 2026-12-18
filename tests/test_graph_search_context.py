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
from pydantic import ValidationError

from docingest.api.routes.graph import GraphSearchRequest, graph_search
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


# ---------------------------------------------------------------------------
# Route
# ---------------------------------------------------------------------------


def _tenant() -> dict:
    return {"tenant_id": TENANT, "key_id": "test-key"}


@pytest.fixture()
def graph_on(monkeypatch):
    monkeypatch.setattr("docingest.api.routes.graph.settings.graph_rag_enabled", True)
    monkeypatch.setattr("docingest.api.routes.graph.embed_query", lambda text: (QUERY, 3))


async def test_route_default_unchanged(db, graph_on):
    await _four(db)
    resp = await graph_search(tenant=_tenant(), request=GraphSearchRequest(query="q"), db=db)
    assert [r.title for r in resp.results] == ["A", "B", "C", "D"]
    assert resp.total_communities == 4
    for r in resp.results:
        assert r.members == []
        assert r.entity_count == len(r.entity_ids)


async def test_route_filter_matches_uses_setting(db, graph_on, monkeypatch):
    monkeypatch.setattr("docingest.api.routes.graph.settings.graph_search_min_score", 0.65)
    await _four(db)
    resp = await graph_search(
        tenant=_tenant(),
        request=GraphSearchRequest(query="q", limit=3, filter_matches=True),
        db=db,
    )
    # A has 2 entities, C is nested under B, D scores below 0.65
    assert [r.title for r in resp.results] == ["B"]


async def test_route_min_score_override(db, graph_on):
    await _four(db)
    resp = await graph_search(
        tenant=_tenant(),
        request=GraphSearchRequest(query="q", filter_matches=True, min_score=0.95),
        db=db,
    )
    assert resp.results == []
    assert resp.total_communities > 0


async def _insert_entity(db, name, n_docs, n_chunks, tenant=TENANT) -> str:
    now = datetime.now(UTC)
    res = await db.entities.insert_one(
        {
            "tenant_id": tenant,
            "name": name,
            "entity_type": "organization",
            "doc_ids": [f"d{i}" for i in range(n_docs)],
            "chunk_ids": [f"c{i}" for i in range(n_chunks)],
            "mention_count": 999,
            "created_at": now,
            "updated_at": now,
        }
    )
    return str(res.inserted_id)


async def test_route_members_preview(db, graph_on):
    ids = []
    for i, n in enumerate(range(10, 0, -1)):
        if n == 5:
            ids.append(await _insert_entity(db, "Five-b", 5, 2))
            ids.append(await _insert_entity(db, "Five-a", 5, 7))
            continue
        ids.append(await _insert_entity(db, f"E{i}", n, n))
    # 10 loop iterations produce 11 entities (the tie adds one)
    ids.append(await _insert_entity(db, "foreign", 99, 99, tenant=OTHER_TENANT))
    await _insert_community(db, "Big", 0.9, entity_ids=ids)
    resp = await graph_search(
        tenant=_tenant(),
        request=GraphSearchRequest(
            query="q", limit=3, filter_matches=True, member_limit=8, min_score=0.0
        ),
        db=db,
    )
    match = resp.results[0]
    assert match.entity_count == 12
    assert len(match.members) == 8
    names = [m.name for m in match.members]
    assert "foreign" not in names
    counts = [(m.document_count, m.passage_count) for m in match.members]
    assert counts == sorted(counts, reverse=True)
    five = [m for m in match.members if m.document_count == 5]
    assert [m.name for m in five] == ["Five-a", "Five-b"]
    assert set(match.members[0].model_dump()) == {
        "id",
        "name",
        "entity_type",
        "document_count",
        "passage_count",
    }


async def test_route_members_one_query(db, graph_on, monkeypatch):
    from docingest.api.routes import graph as graph_routes

    calls = []
    original = graph_routes.get_entities_by_ids

    async def counting(*args, **kwargs):
        calls.append(1)
        return await original(*args, **kwargs)

    monkeypatch.setattr("docingest.api.routes.graph.get_entities_by_ids", counting)
    for i in range(3):
        eid = await _insert_entity(db, f"e{i}", 1, 1)
        await _insert_community(db, f"C{i}", 0.9 - i * 0.1, entity_ids=[eid])
    resp = await graph_search(
        tenant=_tenant(),
        request=GraphSearchRequest(query="q", limit=3, member_limit=8),
        db=db,
    )
    assert len(resp.results) == 3
    assert len(calls) == 1


async def test_route_empty_tenant(db, graph_on):
    resp = await graph_search(
        tenant=_tenant(),
        request=GraphSearchRequest(query="q", filter_matches=True),
        db=db,
    )
    assert resp.results == []
    assert resp.total_communities == 0


def test_request_validation():
    with pytest.raises(ValidationError):
        GraphSearchRequest(query="x", member_limit=21)
    with pytest.raises(ValidationError):
        GraphSearchRequest(query="x", min_score=1.5)
