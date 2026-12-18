"""Tests for the community rebuild queue/status routes and the list/detail extensions."""

import os
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from bson import ObjectId
from fastapi import HTTPException
from motor.motor_asyncio import AsyncIOMotorClient

from docingest.api.auth import AdminScope, require_scope
from docingest.api.routes import graph as route
from docingest.config import settings
from docingest.db import community_rebuilds as cr
from docingest.db.graph_store import (
    activate_community_build,
    insert_community,
    upsert_entity,
)
from docingest.models.api_key import ApiKeyScope

TEST_DB_NAME = "docingest_test_community_rebuild_api"
MONGO_URI = os.environ.get("MONGODB_URI", "mongodb://localhost:27017")
T = "test-tenant"
TENANT = {"tenant_id": T, "key_id": "k"}
REQUEST = SimpleNamespace(state=SimpleNamespace(trace_id="trace-1"))
DEFAULTS = {"level": None, "page": 1, "per_page": 50, "sort": "title",
            "min_entities": 0, "parent_id": None}


class FakePool:
    def __init__(self):
        self.jobs: list[tuple[str, dict]] = []
        self.fail = False

    async def enqueue_job(self, name, **kwargs):
        if self.fail:
            raise ConnectionError("redis down")
        self.jobs.append((name, kwargs))


@pytest.fixture()
async def db(monkeypatch):
    client = AsyncIOMotorClient(MONGO_URI)
    database = client[TEST_DB_NAME]
    monkeypatch.setattr(settings, "graph_rag_enabled", True)
    yield database
    await client.drop_database(TEST_DB_NAME)
    client.close()


@pytest.fixture()
def pool(monkeypatch):
    fake = FakePool()

    async def _get_pool():
        return fake

    monkeypatch.setattr(route, "get_redis_pool", _get_pool)
    return fake


async def _community(db, title, entity_ids, level=0, build="b1") -> str:
    return await insert_community(
        db, T, build, {"level": level, "title": title, "entity_ids": entity_ids}
    )


async def _list(db, **kw):
    return await route.list_communities_route(tenant=TENANT, db=db, **{**DEFAULTS, **kw})


# --- POST /communities/rebuild ---


async def test_post_graph_disabled(db, pool, monkeypatch):
    monkeypatch.setattr(settings, "graph_rag_enabled", False)
    with pytest.raises(HTTPException) as exc:
        await route.rebuild_communities(request=REQUEST, tenant=TENANT, db=db)
    assert exc.value.status_code == 403
    assert pool.jobs == []


async def test_post_requires_admin_scope():
    dep = require_scope(ApiKeyScope.ADMIN)
    with pytest.raises(HTTPException) as exc:
        await dep(tenant={"tenant_id": T, "scopes": ["read"]})
    assert exc.value.status_code == 403
    assert "admin" in exc.value.detail
    assert AdminScope is not None


async def test_post_queues_job(db, pool):
    res = await route.rebuild_communities(request=REQUEST, tenant=TENANT, db=db)
    assert res.status == "queued"
    assert len(pool.jobs) == 1
    name, kwargs = pool.jobs[0]
    assert name == "rebuild_communities"
    assert kwargs == {
        "tenant_id": T,
        "build_id": res.build_id,
        "trace_id": "trace-1",
        "_queue_name": "arq:queue:graph",
    }


async def test_post_second_while_queued_is_409(db, pool):
    await route.rebuild_communities(request=REQUEST, tenant=TENANT, db=db)
    with pytest.raises(HTTPException) as exc:
        await route.rebuild_communities(request=REQUEST, tenant=TENANT, db=db)
    assert exc.value.status_code == 409
    assert exc.value.detail == "A community rebuild is already queued or running"
    assert len(pool.jobs) == 1


async def test_post_redis_failure_is_503_and_allows_retry(db, pool):
    pool.fail = True
    with pytest.raises(HTTPException) as exc:
        await route.rebuild_communities(request=REQUEST, tenant=TENANT, db=db)
    assert exc.value.status_code == 503
    assert exc.value.detail == "Could not queue the community rebuild"
    rec = await db.community_rebuilds.find_one({"_id": T})
    assert rec["status"] == "failed"
    pool.fail = False
    res = await route.rebuild_communities(request=REQUEST, tenant=TENANT, db=db)
    assert res.status == "queued"


# --- GET /communities/rebuild/status ---


async def test_status_never(db):
    await db.documents.insert_many([
        {"tenant_id": T, "graph_built_at": datetime.now(UTC)},
        {"tenant_id": T, "graph_built_at": None},
        {"tenant_id": "other", "graph_built_at": datetime.now(UTC)},
    ])
    res = await route.community_rebuild_status(tenant=TENANT, db=db)
    assert res.status == "never"
    assert res.last_rebuilt_at is None
    assert res.documents_changed == 1
    assert res.can_rebuild is True
    assert res.cannot_rebuild_reason is None


async def test_status_can_rebuild_by_scope(db):
    read = await route.community_rebuild_status(
        tenant={**TENANT, "scopes": ["read"]}, db=db
    )
    assert read.can_rebuild is False
    assert read.cannot_rebuild_reason == (
        "Rebuilding communities needs an API key with admin scope."
    )
    admin = await route.community_rebuild_status(
        tenant={**TENANT, "scopes": ["admin"]}, db=db
    )
    assert admin.can_rebuild is True


async def test_status_after_finish_counts_changed_documents(db):
    last = datetime.now(UTC).replace(microsecond=0)
    await db.community_rebuilds.insert_one({
        "_id": T, "status": "complete", "last_success_at": last,
        "last_stats": {"total_communities": 4}, "updated_at": last,
        "finished_at": last,
    })
    await db.documents.insert_many([
        {"tenant_id": T, "graph_built_at": last - timedelta(hours=1)},
        {"tenant_id": T, "graph_built_at": last + timedelta(hours=1)},
        {"tenant_id": T, "graph_built_at": last + timedelta(hours=2)},
        {"tenant_id": T, "graph_built_at": None},
        {"tenant_id": "other", "graph_built_at": last + timedelta(hours=1)},
    ])
    res = await route.community_rebuild_status(tenant=TENANT, db=db)
    assert res.status == "complete"
    assert res.documents_changed == 2
    assert res.last_stats == {"total_communities": 4}
    assert res.last_rebuilt_at is not None


async def test_status_stuck_running_reports_failed(db):
    old = datetime.now(UTC) - cr.rebuild_running_stale_after() - timedelta(minutes=5)
    await db.community_rebuilds.insert_one({
        "_id": T, "status": "running", "build_id": "x", "updated_at": old,
    })
    res = await route.community_rebuild_status(tenant=TENANT, db=db)
    assert res.status == "failed"
    assert res.error == "The last rebuild stopped without finishing"


async def test_status_legacy_last_rebuilt_falls_back_to_communities(db):
    await insert_community(db, T, "b1", {"level": 0, "title": "A", "entity_ids": ["1", "2"]})
    res = await route.community_rebuild_status(tenant=TENANT, db=db)
    assert res.last_rebuilt_at is not None


# --- GET /communities ---


async def test_list_sort_size_and_min_entities(db):
    await _community(db, "Zed", ["1", "2", "3", "4"])
    await _community(db, "Alpha", ["1", "2"])
    await _community(db, "Beta", ["1", "2", "3"])
    await _community(db, "Aardvark", ["1", "2", "3"])
    await activate_community_build(db, T, "b1")

    res = await _list(db, sort="size")
    assert [c.title for c in res.communities] == ["Zed", "Aardvark", "Beta", "Alpha"]

    res = await _list(db, sort="size", min_entities=3)
    assert res.total == 3
    assert [c.title for c in res.communities] == ["Zed", "Aardvark", "Beta"]

    res = await _list(db, sort="size", min_entities=3, per_page=2, page=2)
    assert res.total == 3
    assert [c.title for c in res.communities] == ["Beta"]


async def test_list_default_order_and_no_embedding(db):
    await insert_community(
        db, T, "b1",
        {"level": 1, "title": "B", "entity_ids": ["1"], "summary_embedding": [0.1] * 4},
    )
    await insert_community(db, T, "b1", {"level": 0, "title": "Z", "entity_ids": ["1"]})
    await insert_community(db, T, "b1", {"level": 0, "title": "A", "entity_ids": ["1"]})
    await activate_community_build(db, T, "b1")
    res = await _list(db)
    assert [c.title for c in res.communities] == ["A", "Z", "B"]
    dumped = res.model_dump()
    assert "summary_embedding" not in dumped["communities"][0]


async def test_list_legacy_communities_without_entity_count(db):
    # Written before entity_count existed and before builds: no build_id either.
    now = datetime.now(UTC)
    base = {"tenant_id": T, "level": 0, "summary": "", "created_at": now, "updated_at": now}
    await db.communities.insert_many([
        {**base, "title": "Small", "entity_ids": ["1"]},
        {**base, "title": "Big", "entity_ids": ["1", "2", "3"]},
        {**base, "title": "Mid", "entity_ids": ["1", "2"]},
    ])
    res = await _list(db, sort="size", min_entities=2)
    assert [c.title for c in res.communities] == ["Big", "Mid"]
    assert [c.entity_count for c in res.communities] == [3, 2]
    assert res.total == 2


async def test_list_parent_id_and_child_count(db):
    parent = await _community(db, "Parent", ["1", "2", "3"], level=1)
    c1 = await _community(db, "Child1", ["1", "2"])
    c2 = await _community(db, "Child2", ["3"])
    other = await _community(db, "Other", ["9"])
    await db.communities.update_many(
        {"_id": {"$in": [ObjectId(c1), ObjectId(c2)]}},
        {"$set": {"parent_community_id": parent}},
    )
    await db.communities.update_one(
        {"_id": ObjectId(parent)}, {"$set": {"child_community_ids": [c1, c2]}}
    )
    await activate_community_build(db, T, "b1")

    res = await _list(db, parent_id=parent, sort="size")
    assert [c.title for c in res.communities] == ["Child1", "Child2"]
    assert res.total == 2
    assert other not in [c.id for c in res.communities]

    res = await _list(db, level=1)
    assert res.communities[0].child_count == 2

    res = await _list(db, level=0)
    assert {c.title for c in res.communities} == {"Child1", "Child2", "Other"}


# --- GET /communities/{id} ---


async def test_detail_parent_children_and_member_order(db):
    e_few = await upsert_entity(db, T, "Zeta", "person", "d1", ["c1"])
    e_many = await upsert_entity(db, T, "Omega", "person", "d1", ["c1"])
    await upsert_entity(db, T, "Omega", "person", "d2", ["c2"])
    e_other = await upsert_entity(db, T, "Alpha", "person", "d1", ["c1"])
    parent = await _community(db, "Parent", [e_few, e_many, e_other], level=1)
    small = await _community(db, "Small", [e_few])
    big = await _community(db, "Big", [e_few, e_many])
    await db.communities.update_one(
        {"_id": ObjectId(parent)}, {"$set": {"child_community_ids": [small, big]}}
    )
    await db.communities.update_many(
        {"_id": {"$in": [ObjectId(small), ObjectId(big)]}},
        {"$set": {"parent_community_id": parent}},
    )
    await activate_community_build(db, T, "b1")

    detail = await route.get_community_detail(tenant=TENANT, community_id=parent, db=db)
    assert [c.title for c in detail.children] == ["Big", "Small"]
    assert [c.entity_count for c in detail.children] == [2, 1]
    assert detail.parent is None
    assert [m.name for m in detail.member_entities] == ["Omega", "Alpha", "Zeta"]

    child = await route.get_community_detail(tenant=TENANT, community_id=big, db=db)
    assert child.parent is not None
    assert child.parent.title == "Parent"
    assert child.parent.level == 1
    assert child.parent.entity_count == 3
    assert child.children == []


async def test_detail_malformed_id_404(db):
    with pytest.raises(HTTPException) as exc:
        await route.get_community_detail(tenant=TENANT, community_id="nope", db=db)
    assert exc.value.status_code == 404
