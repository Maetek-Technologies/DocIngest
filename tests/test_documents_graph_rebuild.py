"""Tests for the graph rebuild routes and the graph reset on reprocess."""

import asyncio
import os
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from bson import ObjectId
from fastapi import HTTPException
from motor.motor_asyncio import AsyncIOMotorClient

from docingest.api.auth import IngestScope, require_scope
from docingest.api.routes import documents as route
from docingest.config import settings
from docingest.db.mongodb import get_document, increment_version, insert_document
from docingest.models.api_key import ApiKeyScope
from docingest.models.document import ContentType, DocumentStatus, SourceType

TEST_DB_NAME = "docingest_test_documents_graph_rebuild"
MONGO_URI = os.environ.get("MONGODB_URI", "mongodb://localhost:27017")
TENANT = {"tenant_id": "test-tenant", "key_id": "k"}
REQUEST = SimpleNamespace(state=SimpleNamespace(trace_id="trace-1"))
FAILED = {
    "graph_status": "failed",
    "error": "boom",
    "error_type": "qdrant_error",
    "error_stage": "graph_building",
}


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

    async def _get_db():
        return database

    monkeypatch.setattr(route, "get_db", _get_db)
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


async def _seed(db, **fields) -> str:
    doc_id = await insert_document(
        db,
        {
            "tenant_id": "test-tenant",
            "source_type": SourceType.UPLOAD,
            "source_ref": "test.pdf",
            "content_type": ContentType.PDF,
            "status": DocumentStatus.COMPLETE,
            "chunk_count": 2,
            "version": 1,
            "source_hash": "deadbeef" * 8,
        },
    )
    if fields:
        await db.documents.update_one({"_id": ObjectId(doc_id)}, {"$set": fields})
    return doc_id


async def _rebuild(doc_id, tenant=TENANT):
    return await route.rebuild_document_graph(request=REQUEST, tenant=tenant, doc_id=doc_id)


async def _expect(status, doc_id, tenant=TENANT):
    with pytest.raises(HTTPException) as exc:
        await _rebuild(doc_id, tenant)
    assert exc.value.status_code == status


async def test_rebuild_queues_job_and_clears_errors(db, pool):
    doc_id = await _seed(db, **FAILED)
    res = await _rebuild(doc_id)
    assert (res.id, res.graph_status) == (doc_id, "queued")
    assert pool.jobs == [
        (
            "build_graph",
            {
                "doc_id": doc_id,
                "tenant_id": "test-tenant",
                "trace_id": "trace-1",
                "_queue_name": "arq:queue:graph",
            },
        )
    ]
    doc = await get_document(db, doc_id, "test-tenant")
    assert doc["graph_status"] == "queued"
    assert doc["error"] is doc["error_type"] is doc["error_stage"] is None


@pytest.mark.parametrize("doc_id", [str(ObjectId()), "not-an-id"])
async def test_unknown_document_is_404(db, pool, doc_id):
    await _expect(404, doc_id)


async def test_other_tenant_is_404(db, pool):
    doc_id = await _seed(db)
    await _expect(404, doc_id, {"tenant_id": "someone-else", "key_id": "k"})
    assert pool.jobs == []


async def test_unfinished_document_is_409(db, pool):
    doc_id = await _seed(db, status="chunking")
    await _expect(409, doc_id)
    assert pool.jobs == []


@pytest.mark.parametrize(
    ("graph_status", "age"),
    [("building", timedelta(minutes=29)), ("queued", timedelta(hours=23))],
)
async def test_build_in_progress_is_409(db, pool, graph_status, age):
    doc_id = await _seed(db, graph_status=graph_status, updated_at=datetime.now(UTC) - age)
    await _expect(409, doc_id)
    assert pool.jobs == []


@pytest.mark.parametrize(
    ("graph_status", "age"),
    [("building", timedelta(minutes=31)), ("queued", timedelta(hours=25))],
)
async def test_stalled_build_can_be_rebuilt(db, pool, graph_status, age):
    doc_id = await _seed(db, graph_status=graph_status, updated_at=datetime.now(UTC) - age)
    await _rebuild(doc_id)
    assert len(pool.jobs) == 1


async def test_concurrent_requests_queue_one_job(db, pool):
    doc_id = await _seed(db)
    results = await asyncio.gather(_rebuild(doc_id), _rebuild(doc_id), return_exceptions=True)
    errors = [r for r in results if isinstance(r, HTTPException)]
    assert [e.status_code for e in errors] == [409]
    assert len(pool.jobs) == 1


async def test_enqueue_failure_marks_build_failed(db, pool):
    pool.fail = True
    doc_id = await _seed(db)
    await _expect(503, doc_id)
    doc = await get_document(db, doc_id, "test-tenant")
    assert doc["status"] == "complete"
    assert doc["graph_status"] == "failed"
    assert doc["error_type"] == "queue_error"


async def test_disabled_graph_is_403(db, pool, monkeypatch):
    monkeypatch.setattr(settings, "graph_rag_enabled", False)
    doc_id = await _seed(db)
    await _expect(403, doc_id)
    assert pool.jobs == []


async def test_read_only_key_is_rejected():
    assert route.rebuild_document_graph.__annotations__["tenant"] == IngestScope
    with pytest.raises(HTTPException) as exc:
        await require_scope(ApiKeyScope.INGEST)({**TENANT, "scopes": ["read"]})
    assert exc.value.status_code == 403


async def test_reprocess_resets_graph_fields(db):
    doc_id = await _seed(
        db, **FAILED, entity_count=5, relationship_count=3, graph_built_at=datetime.now(UTC)
    )
    await increment_version(db, doc_id)
    doc = await get_document(db, doc_id, "test-tenant")
    assert (doc["version"], doc["status"]) == (2, "pending")
    assert (doc["entity_count"], doc["relationship_count"]) == (0, 0)
    for field in ("graph_status", "graph_built_at", "error", "error_type", "error_stage"):
        assert doc[field] is None


# --- POST /v1/documents/graph/rebuild ---


async def _rebuild_all(tenant=TENANT):
    return await route.rebuild_all_graphs(request=REQUEST, tenant=tenant)


async def test_rebuild_all_queues_complete_documents(db, pool):
    built = await _seed(db, graph_status="complete")
    failed = await _seed(db, **FAILED)
    never = await _seed(db)
    running = await _seed(db, graph_status="building", updated_at=datetime.now(UTC))
    waiting = await _seed(db, graph_status="queued", updated_at=datetime.now(UTC))
    await _seed(db, status="chunking")
    await _seed(db, status="failed")
    other = await _seed(db)
    await db.documents.update_one({"_id": ObjectId(other)}, {"$set": {"tenant_id": "x"}})

    res = await _rebuild_all()

    assert (res.queued, res.in_progress, res.not_ready) == (3, 2, 2)
    assert sorted(kw["doc_id"] for _, kw in pool.jobs) == sorted([built, failed, never])
    assert {kw["tenant_id"] for _, kw in pool.jobs} == {"test-tenant"}
    for doc_id in (built, failed, never):
        doc = await get_document(db, doc_id, "test-tenant")
        assert doc["graph_status"] == "queued"
        assert doc["error"] is None
    assert (await get_document(db, running, "test-tenant"))["graph_status"] == "building"
    assert (await get_document(db, waiting, "test-tenant"))["graph_status"] == "queued"


async def test_rebuild_all_twice_queues_once(db, pool):
    await _seed(db)
    await _seed(db)
    first = await _rebuild_all()
    second = await _rebuild_all()
    assert (first.queued, second.queued, second.in_progress) == (2, 0, 2)
    assert len(pool.jobs) == 2


async def test_rebuild_all_with_no_documents(db, pool):
    res = await _rebuild_all()
    assert (res.queued, res.in_progress, res.not_ready) == (0, 0, 0)


async def test_rebuild_all_stops_when_queue_is_down(db, pool):
    pool.fail = True
    first = await _seed(db)
    second = await _seed(db)
    with pytest.raises(HTTPException) as exc:
        await _rebuild_all()
    assert exc.value.status_code == 503
    assert "0 queued" in exc.value.detail
    assert (await get_document(db, first, "test-tenant"))["graph_status"] == "failed"
    assert (await get_document(db, second, "test-tenant")).get("graph_status") is None


async def test_rebuild_all_disabled_graph_is_403(db, pool, monkeypatch):
    monkeypatch.setattr(settings, "graph_rag_enabled", False)
    await _seed(db)
    with pytest.raises(HTTPException) as exc:
        await _rebuild_all()
    assert exc.value.status_code == 403
    assert pool.jobs == []


async def test_rebuild_all_needs_ingest_scope():
    assert route.rebuild_all_graphs.__annotations__["tenant"] == IngestScope
