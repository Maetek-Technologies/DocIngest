"""Tests for build-scoped community storage and atomic replacement (real MongoDB)."""

from __future__ import annotations

import os

import pytest
from motor.motor_asyncio import AsyncIOMotorClient

pytest.importorskip("igraph")
pytest.importorskip("leidenalg")
pytest.importorskip("sklearn")

from docingest.db.graph_store import (  # noqa: E402
    ensure_graph_indexes,
    get_active_community_build_id,
    get_graph_stats,
    list_communities,
    search_communities_by_embedding,
    upsert_community,
    upsert_entity,
    upsert_relationship,
)
from docingest.services import community_detection as cd_mod  # noqa: E402
from docingest.services.community_detection import build_communities  # noqa: E402

MONGO_URI = os.environ.get("MONGODB_URI", "mongodb://localhost:27017")
TEST_DB_NAME = "docingest_test_community_builds"
T = "tenant-cb"
RESOLUTIONS = [0.05, 0.5]


@pytest.fixture()
async def db():
    client = AsyncIOMotorClient(MONGO_URI)
    database = client[TEST_DB_NAME]
    await ensure_graph_indexes(database)
    yield database
    await client.drop_database(TEST_DB_NAME)
    client.close()


@pytest.fixture(autouse=True)
def fakes(monkeypatch):
    async def fake_fetch(tenant_id, chunk_ids, batch_size=100):
        return [
            "Agents plan their work in small steps before acting.",
            "Tools let agents read files and call services safely.",
        ]

    monkeypatch.setattr(cd_mod, "_fetch_chunk_texts", fake_fetch)
    monkeypatch.setattr(cd_mod, "embed_texts", lambda texts: [[0.1] * 384 for _ in texts])


async def _seed_graph(db, tenant: str = T) -> None:
    """Two dense clusters of 4 entities joined by a single edge."""
    ids: list[list[str]] = []
    for c in range(2):
        cluster = [
            await upsert_entity(db, tenant, f"Ent{c}{i}", "concept", "doc1", ["c1"])
            for i in range(4)
        ]
        ids.append(cluster)
        for i in range(4):
            for j in range(i + 1, 4):
                await upsert_relationship(
                    db, tenant, cluster[i], cluster[j], "related", "d", "doc1", ["c1"]
                )
    await upsert_relationship(db, tenant, ids[0][0], ids[1][0], "related", "d", "doc1", ["c1"])


async def _seed_legacy(db, tenant: str = T) -> None:
    for i in range(2):
        await upsert_community(
            db,
            tenant,
            {
                "level": 0,
                "title": f"Legacy {i}",
                "summary": "old",
                "entity_ids": ["a", "b"],
                "summary_embedding": [0.2] * 384,
            },
        )


async def test_build_replaces_legacy_set(db):
    await _seed_graph(db)
    await _seed_legacy(db)
    stats = await build_communities(db, T, "b1", resolutions=RESOLUTIONS)
    assert stats["level_0"] == 1
    assert stats["level_1"] == 2
    docs, total = await list_communities(db, T)
    assert total == stats["total_communities"] == 3
    assert all(d["build_id"] == "b1" for d in docs)
    assert await db.communities.count_documents({"tenant_id": T, "build_id": {"$ne": "b1"}}) == 0


async def test_second_build_does_not_accumulate(db):
    await _seed_graph(db)
    await build_communities(db, T, "b1", resolutions=RESOLUTIONS)
    stats = await build_communities(db, T, "b2", resolutions=RESOLUTIONS)
    assert await db.communities.count_documents({"tenant_id": T}) == stats["total_communities"]
    assert await db.communities.count_documents({"tenant_id": T, "build_id": "b1"}) == 0
    assert await get_active_community_build_id(db, T) == "b2"


async def test_children_reset_each_build(db):
    await _seed_graph(db)
    await build_communities(db, T, "b1", resolutions=RESOLUTIONS)
    await build_communities(db, T, "b2", resolutions=RESOLUTIONS)
    docs = await db.communities.find({"tenant_id": T}).to_list(length=None)
    by_id = {str(d["_id"]): d for d in docs}
    assert all(d["build_id"] == "b2" for d in docs)
    parents = [d for d in docs if d["child_community_ids"]]
    assert parents
    for p in docs:
        expected = {
            str(c["_id"]) for c in docs if c.get("parent_community_id") == str(p["_id"])
        }
        assert set(p["child_community_ids"]) == expected
        assert all(cid in by_id for cid in p["child_community_ids"])


async def test_old_set_visible_while_writing(db, monkeypatch):
    await _seed_graph(db)
    await _seed_legacy(db)
    seen: list[list[str]] = []

    async def spying_fetch(tenant_id, chunk_ids, batch_size=100):
        if not seen:
            docs, _ = await list_communities(db, T)
            seen.append(sorted(d["title"] for d in docs))
        return ["Agents plan their work in small steps before acting."]

    monkeypatch.setattr(cd_mod, "_fetch_chunk_texts", spying_fetch)
    await build_communities(db, T, "b1", resolutions=RESOLUTIONS)
    assert seen == [["Legacy 0", "Legacy 1"]]


async def test_failed_build_keeps_old_set(db, monkeypatch):
    await _seed_graph(db)
    await build_communities(db, T, "b1", resolutions=RESOLUTIONS)
    before, _ = await list_communities(db, T)

    calls = {"n": 0}

    def flaky_embed(texts):
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("boom")
        return [[0.1] * 384 for _ in texts]

    monkeypatch.setattr(cd_mod, "embed_texts", flaky_embed)
    with pytest.raises(RuntimeError):
        await build_communities(db, T, "b2", resolutions=RESOLUTIONS)

    after, _ = await list_communities(db, T)
    assert [d["_id"] for d in after] == [d["_id"] for d in before]
    assert await db.communities.count_documents({"build_id": "b2"}) == 0
    assert await get_active_community_build_id(db, T) == "b1"


async def test_insufficient_graph_replaces_with_empty(db):
    await upsert_entity(db, T, "A", "concept", "doc1", ["c1"])
    await upsert_entity(db, T, "B", "concept", "doc1", ["c1"])
    await _seed_legacy(db)
    stats = await build_communities(db, T, "b9", resolutions=RESOLUTIONS)
    assert stats == {"total_communities": 0}
    assert await db.communities.count_documents({"tenant_id": T}) == 0
    assert await get_active_community_build_id(db, T) == "b9"


async def test_other_tenant_untouched(db):
    await _seed_graph(db)
    await _seed_legacy(db, "other")
    await build_communities(db, T, "b1", resolutions=RESOLUTIONS)
    docs, total = await list_communities(db, "other")
    assert total == 2
    assert await get_active_community_build_id(db, "other") is None


async def test_search_and_stats_follow_active_build(db):
    await _seed_graph(db)
    stats = await build_communities(db, T, "b1", resolutions=RESOLUTIONS)
    await db.communities.insert_one(
        {
            "tenant_id": T,
            "build_id": "crashed",
            "level": 0,
            "title": "Orphan",
            "summary": "x",
            "entity_ids": ["a", "b"],
            "summary_embedding": [0.1] * 384,
        }
    )
    results = await search_communities_by_embedding(db, T, [0.1] * 384, limit=50)
    assert results
    assert all(c["build_id"] == "b1" for _, c in results)
    graph_stats = await get_graph_stats(db, T)
    assert graph_stats["community_count"] == stats["total_communities"]
