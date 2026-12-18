"""Tests for the community rebuild status record and the rebuild_communities job."""

import asyncio
import os
from datetime import UTC, datetime, timedelta

import pytest
from motor.motor_asyncio import AsyncIOMotorClient

from docingest.config import settings
from docingest.db import community_rebuilds as cr
from docingest.db.graph_store import activate_community_build
from docingest.workers import graph_builder as worker

TEST_DB_NAME = "docingest_test_community_rebuild_job"
MONGO_URI = os.environ.get("MONGODB_URI", "mongodb://localhost:27017")
T = "tenant-a"


@pytest.fixture()
async def db(monkeypatch):
    client = AsyncIOMotorClient(MONGO_URI)
    database = client[TEST_DB_NAME]

    async def _get_db():
        return database

    async def _noop(*args, **kwargs):
        return None

    monkeypatch.setattr(worker, "get_db", _get_db)
    monkeypatch.setattr(worker, "ensure_graph_indexes", _noop)
    monkeypatch.setattr(worker, "log_event", _noop)
    monkeypatch.setattr(settings, "graph_rag_enabled", True)
    yield database
    await client.drop_database(TEST_DB_NAME)
    client.close()


def _fake_build(stats=None, exc=None, calls=None):
    async def _build(db, tenant_id, build_id):
        if calls is not None:
            calls.append((db, tenant_id, build_id))
        if exc is not None:
            raise exc
        return stats

    return _build


async def _record(db):
    return await db.community_rebuilds.find_one({"_id": T})


async def test_claim_new_tenant(db):
    build_id = await cr.claim_community_rebuild(db, T)
    assert isinstance(build_id, str)
    rec = await _record(db)
    assert rec["status"] == "queued"
    assert rec["build_id"] == build_id
    assert rec["requested_at"] is not None
    assert rec["error"] is None


async def test_claim_blocked_while_queued_or_running(db):
    assert await cr.claim_community_rebuild(db, T)
    assert await cr.claim_community_rebuild(db, T) is None
    await db.community_rebuilds.update_one({"_id": T}, {"$set": {"status": "running"}})
    assert await cr.claim_community_rebuild(db, T) is None


async def test_claim_stale_queued(db):
    await cr.claim_community_rebuild(db, T)
    old = datetime.now(UTC) - timedelta(hours=25)
    await db.community_rebuilds.update_one({"_id": T}, {"$set": {"updated_at": old}})
    assert await cr.claim_community_rebuild(db, T)


async def test_claim_stale_running(db):
    await cr.claim_community_rebuild(db, T)
    old = datetime.now(UTC) - cr.rebuild_running_stale_after() - timedelta(minutes=1)
    await db.community_rebuilds.update_one(
        {"_id": T}, {"$set": {"status": "running", "updated_at": old}}
    )
    assert await cr.claim_community_rebuild(db, T)


async def test_claim_after_complete_or_failed(db):
    for status in ("complete", "failed"):
        await db.community_rebuilds.update_one(
            {"_id": T}, {"$set": {"status": status}}, upsert=True
        )
        assert await cr.claim_community_rebuild(db, T)


async def test_claim_preserves_previous_results(db):
    now = datetime.now(UTC)
    await db.community_rebuilds.insert_one({
        "_id": T, "status": "complete", "active_build_id": "b1",
        "last_success_at": now, "last_stats": {"total_communities": 3},
    })
    assert await cr.claim_community_rebuild(db, T)
    rec = await _record(db)
    assert rec["active_build_id"] == "b1"
    assert rec["last_stats"] == {"total_communities": 3}
    assert rec["last_success_at"] is not None


async def test_concurrent_claims_only_one_wins(db):
    results = await asyncio.gather(
        cr.claim_community_rebuild(db, T), cr.claim_community_rebuild(db, T)
    )
    assert len([r for r in results if r]) == 1


async def test_effective_status(db):
    now = datetime.now(UTC)
    assert cr.effective_status(None, now) == "never"
    assert cr.effective_status({"status": "queued", "updated_at": now}, now) == "queued"
    assert cr.effective_status(
        {"status": "queued", "updated_at": now - timedelta(hours=25)}, now
    ) == "failed"
    stale = now - cr.rebuild_running_stale_after() - timedelta(minutes=1)
    assert cr.effective_status({"status": "running", "updated_at": stale}, now) == "failed"
    # naive datetimes (as Mongo returns them) are treated as UTC
    naive = (now - timedelta(hours=25)).replace(tzinfo=None)
    assert cr.effective_status({"status": "queued", "updated_at": naive}, now) == "failed"


async def test_active_only_record(db):
    await activate_community_build(db, T, "b1")
    rec = await _record(db)
    assert cr.effective_status(rec, datetime.now(UTC)) == "never"
    assert await cr.claim_community_rebuild(db, T)
    assert (await _record(db))["active_build_id"] == "b1"


async def test_job_happy_path(db, monkeypatch):
    calls = []
    stats = {"level_0": 2, "total_communities": 2}
    monkeypatch.setattr(worker, "build_communities", _fake_build(stats=stats, calls=calls))
    build_id = await cr.claim_community_rebuild(db, T)
    result = await worker.rebuild_communities({}, T, build_id)
    assert result == stats
    assert calls == [(db, T, build_id)]
    rec = await _record(db)
    assert rec["status"] == "complete"
    assert rec["last_stats"] == stats
    assert rec["finished_at"] and rec["last_success_at"]
    assert rec["error"] is None


async def test_job_failure_keeps_previous_success(db, monkeypatch):
    monkeypatch.setattr(worker, "build_communities", _fake_build(exc=RuntimeError("boom")))
    earlier = datetime.now(UTC) - timedelta(days=1)
    await db.community_rebuilds.insert_one({
        "_id": T, "status": "complete", "last_success_at": earlier,
        "last_stats": {"total_communities": 1},
    })
    build_id = await cr.claim_community_rebuild(db, T)
    assert await worker.rebuild_communities({}, T, build_id) is None
    rec = await _record(db)
    assert rec["status"] == "failed"
    assert rec["error"] == "boom"
    assert rec["last_stats"] == {"total_communities": 1}


async def test_job_failure_does_not_touch_last_success(db, monkeypatch):
    monkeypatch.setattr(worker, "build_communities", _fake_build(exc=RuntimeError("boom")))
    earlier = datetime.now(UTC).replace(microsecond=0) - timedelta(days=1)
    await db.community_rebuilds.insert_one({"_id": T, "status": "complete",
                                            "last_success_at": earlier})
    build_id = await cr.claim_community_rebuild(db, T)
    await worker.rebuild_communities({}, T, build_id)
    rec = await _record(db)
    assert cr._aware(rec["last_success_at"]) == earlier


async def test_job_noop_for_other_build(db, monkeypatch):
    calls = []
    monkeypatch.setattr(worker, "build_communities", _fake_build(stats={}, calls=calls))
    await cr.claim_community_rebuild(db, T)
    assert await worker.rebuild_communities({}, T, "not-the-build") is None
    assert calls == []
    assert (await _record(db))["status"] == "queued"


async def test_job_noop_when_not_queued(db, monkeypatch):
    calls = []
    monkeypatch.setattr(worker, "build_communities", _fake_build(stats={}, calls=calls))
    build_id = await cr.claim_community_rebuild(db, T)
    await db.community_rebuilds.update_one({"_id": T}, {"$set": {"status": "failed"}})
    assert await worker.rebuild_communities({}, T, build_id) is None
    assert calls == []


async def test_job_graph_disabled(db, monkeypatch):
    calls = []
    monkeypatch.setattr(worker, "build_communities", _fake_build(stats={}, calls=calls))
    monkeypatch.setattr(settings, "graph_rag_enabled", False)
    build_id = await cr.claim_community_rebuild(db, T)
    assert await worker.rebuild_communities({}, T, build_id) is None
    assert calls == []
    rec = await _record(db)
    assert rec["status"] == "failed"
    assert rec["error"] == "Graph RAG is not enabled"


async def test_job_cancelled(db, monkeypatch):
    monkeypatch.setattr(
        worker, "build_communities", _fake_build(exc=asyncio.CancelledError())
    )
    build_id = await cr.claim_community_rebuild(db, T)
    with pytest.raises(asyncio.CancelledError):
        await worker.rebuild_communities({}, T, build_id)
    rec = await _record(db)
    assert rec["status"] == "failed"
    assert rec["error"] == "The rebuild was cancelled or timed out"


async def test_worker_registers_job():
    assert worker.rebuild_communities in worker.WorkerSettings.functions
