"""Per-tenant community rebuild status.

One record per tenant in collection ``community_rebuilds`` with ``_id = tenant_id``.
The same document also holds ``active_build_id``, written by
``graph_store.activate_community_build``, so a record may exist with no ``status``.
"""

from datetime import UTC, datetime, timedelta
from typing import Any

from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo.errors import DuplicateKeyError

from docingest.config import settings

# A queued job waits behind document graph builds on the same queue, which can take
# hours after "Rebuild all graphs".
REBUILD_QUEUE_STALE_AFTER = timedelta(hours=24)
IN_PROGRESS = ("queued", "running")


def rebuild_running_stale_after() -> timedelta:
    """ARQ has killed the job by the time its timeout plus a margin has passed."""
    return timedelta(seconds=settings.graph_job_timeout_seconds) + timedelta(minutes=10)


def _claimable(now: datetime) -> dict[str, Any]:
    return {
        "$or": [
            {"status": {"$nin": list(IN_PROGRESS)}},
            {"status": "queued", "updated_at": {"$lt": now - REBUILD_QUEUE_STALE_AFTER}},
            {
                "status": "running",
                "updated_at": {"$lt": now - rebuild_running_stale_after()},
            },
        ]
    }


async def claim_community_rebuild(db: AsyncIOMotorDatabase, tenant_id: str) -> str | None:
    """Atomically mark a rebuild queued. Returns the build ID, or None if one is in progress."""
    now = datetime.now(UTC)
    build_id = str(ObjectId())
    try:
        await db.community_rebuilds.find_one_and_update(
            {"_id": tenant_id, **_claimable(now)},
            {
                "$set": {
                    "status": "queued",
                    "build_id": build_id,
                    "requested_at": now,
                    "started_at": None,
                    "finished_at": None,
                    "error": None,
                    "updated_at": now,
                }
            },
            upsert=True,
        )
    except DuplicateKeyError:
        # The record exists but is not claimable, so the upsert's insert collided.
        return None
    return build_id


async def start_community_rebuild(
    db: AsyncIOMotorDatabase, tenant_id: str, build_id: str
) -> bool:
    now = datetime.now(UTC)
    result = await db.community_rebuilds.update_one(
        {"_id": tenant_id, "build_id": build_id, "status": "queued"},
        {"$set": {"status": "running", "started_at": now, "updated_at": now}},
    )
    return result.modified_count == 1


async def finish_community_rebuild(
    db: AsyncIOMotorDatabase, tenant_id: str, build_id: str, stats: dict[str, int]
) -> None:
    now = datetime.now(UTC)
    await db.community_rebuilds.update_one(
        {"_id": tenant_id, "build_id": build_id},
        {
            "$set": {
                "status": "complete",
                "finished_at": now,
                "last_success_at": now,
                "last_stats": stats,
                "error": None,
                "updated_at": now,
            }
        },
    )


async def fail_community_rebuild(
    db: AsyncIOMotorDatabase, tenant_id: str, build_id: str, error: str
) -> None:
    now = datetime.now(UTC)
    await db.community_rebuilds.update_one(
        {"_id": tenant_id, "build_id": build_id},
        {
            "$set": {
                "status": "failed",
                "finished_at": now,
                "error": error[:500],
                "updated_at": now,
            }
        },
    )


async def get_community_rebuild(db: AsyncIOMotorDatabase, tenant_id: str) -> dict | None:
    return await db.community_rebuilds.find_one({"_id": tenant_id})


def _aware(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


def effective_status(record: dict | None, now: datetime) -> str:
    """The stored status, except a queued/running record past its limit counts as failed."""
    if record is None:
        return "never"
    status = record.get("status", "never")
    updated_at = record.get("updated_at")
    if updated_at is not None:
        age = now - _aware(updated_at)
        if status == "queued" and age > REBUILD_QUEUE_STALE_AFTER:
            return "failed"
        if status == "running" and age > rebuild_running_stale_after():
            return "failed"
    return status


async def last_rebuilt_at(
    db: AsyncIOMotorDatabase, tenant_id: str, record: dict | None
) -> datetime | None:
    """Last successful rebuild; falls back to the newest community for pre-existing data."""
    if record and record.get("last_success_at"):
        return _aware(record["last_success_at"])
    docs = (
        await db.communities.find({"tenant_id": tenant_id}, {"updated_at": 1})
        .sort("updated_at", -1)
        .limit(1)
        .to_list(length=1)
    )
    if docs and docs[0].get("updated_at"):
        return _aware(docs[0]["updated_at"])
    return None


async def count_documents_changed_since(
    db: AsyncIOMotorDatabase, tenant_id: str, since: datetime | None
) -> int:
    """Documents whose graph was built after ``since`` (all built ones when None)."""
    if since is None:
        query: dict[str, Any] = {"tenant_id": tenant_id, "graph_built_at": {"$ne": None}}
    else:
        query = {"tenant_id": tenant_id, "graph_built_at": {"$gt": since}}
    return await db.documents.count_documents(query)
