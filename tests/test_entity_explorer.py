"""Tests for the entity explorer API and for keeping entity passage counts accurate."""

import os
from types import SimpleNamespace

import pytest
from bson import ObjectId
from fastapi import HTTPException
from motor.motor_asyncio import AsyncIOMotorClient

from docingest.api.routes import documents as documents_route
from docingest.api.routes.graph import (
    get_community_detail,
    get_entity_detail,
    list_entities_route,
)
from docingest.config import settings
from docingest.db.graph_store import (
    delete_doc_graph_data,
    ensure_graph_indexes,
    get_entity_by_id,
    upsert_entity,
    upsert_relationship,
)
from docingest.db.mongodb import insert_document
from docingest.models.document import ContentType, DocumentStatus, SourceType

TEST_DB_NAME = "docingest_test_entity_explorer"
MONGO_URI = os.environ.get("MONGODB_URI", "mongodb://localhost:27017")
TENANT_ID = "test-tenant"
TENANT = {"tenant_id": TENANT_ID, "key_id": "k"}


@pytest.fixture()
async def db(monkeypatch):
    monkeypatch.setattr(settings, "graph_rag_enabled", True)
    client = AsyncIOMotorClient(MONGO_URI)
    database = client[TEST_DB_NAME]
    await ensure_graph_indexes(database)
    yield database
    await client.drop_database(TEST_DB_NAME)
    client.close()


async def _document(db, name: str, tenant_id: str = TENANT_ID) -> str:
    return await insert_document(db, {
        "tenant_id": tenant_id,
        "source_type": SourceType.UPLOAD,
        "source_ref": name,
        "content_type": ContentType.PDF,
        "status": DocumentStatus.COMPLETE,
        "file_size_bytes": 1,
        "chunk_count": 1,
        "version": 1,
        "source_hash": name,
    })


async def _seed(db) -> None:
    """Document counts: today 3, Zed 2, Acme 1 (organization) and Acme 1 (person)."""
    for doc in ("d1", "d2", "d3"):
        await upsert_entity(db, TENANT_ID, "today", "date", doc, [f"{doc}-a"])
    await upsert_entity(db, TENANT_ID, "Zed", "person", "d1", ["d1-a", "d1-b"])
    await upsert_entity(db, TENANT_ID, "Zed", "person", "d2", ["d2-a"])
    await upsert_entity(db, TENANT_ID, "Acme", "organization", "d1", ["d1-a"])
    await upsert_entity(db, TENANT_ID, "Acme", "person", "d1", ["d1-a"])


async def _list(db, **kwargs):
    return await list_entities_route(
        tenant=TENANT, db=db, **{"page": 1, "per_page": 50, **kwargs}
    )


async def test_default_order_is_still_by_name(db):
    await _seed(db)
    assert [e.name for e in (await _list(db)).entities] == ["Acme", "Acme", "Zed", "today"]


async def test_sort_by_documents_with_counts(db):
    await _seed(db)
    entities = (await _list(db, sort="documents")).entities
    assert [(e.name, e.document_count, e.passage_count) for e in entities] == [
        ("today", 3, 3), ("Zed", 2, 3), ("Acme", 1, 1), ("Acme", 1, 1),
    ]


async def test_list_without_ids_keeps_counts(db):
    await _seed(db)
    entities = (await _list(db, sort="documents", include_ids=False)).entities
    assert [(e.document_count, e.passage_count) for e in entities] == [
        (3, 3), (2, 3), (1, 1), (1, 1),
    ]
    assert all(e.doc_ids == [] and e.chunk_ids == [] for e in entities)


async def test_paging_by_documents_returns_every_entity_once(db):
    await _seed(db)
    ids = [
        (await _list(db, sort="documents", page=p, per_page=1)).entities[0].id
        for p in range(1, 5)
    ]
    assert len(set(ids)) == 4


async def test_exclude_type(db):
    await _seed(db)
    response = await _list(db, sort="documents", exclude_type="date")
    assert response.total == 3
    assert "today" not in [e.name for e in response.entities]
    # An explicit type wins, and the filter combines with the name search.
    assert (await _list(db, entity_type="date", exclude_type="date")).total == 1
    assert (await _list(db, q="tod", exclude_type="date")).total == 0


async def test_detail_lists_documents_by_name_within_the_tenant(db):
    doc_b = await _document(db, "b.pdf")
    doc_a = await _document(db, "a.pdf")
    foreign = await _document(db, "secret.pdf", tenant_id="other")
    for doc in (doc_b, doc_a, foreign, "not-an-object-id"):
        entity_id = await upsert_entity(db, TENANT_ID, "Acme", "organization", doc, ["c"])

    response = await get_entity_detail(tenant=TENANT, entity_id=entity_id, db=db)
    assert [(d.id, d.source_ref) for d in response.documents] == [
        (doc_a, "a.pdf"), (doc_b, "b.pdf"),
    ]


async def test_malformed_ids_are_not_found(db):
    with pytest.raises(HTTPException) as exc:
        await get_entity_detail(tenant=TENANT, entity_id="nope", db=db)
    assert exc.value.status_code == 404
    with pytest.raises(HTTPException) as exc:
        await get_community_detail(tenant=TENANT, community_id="nope", db=db)
    assert exc.value.status_code == 404


async def test_delete_doc_graph_data_removes_only_that_documents_chunks(db):
    await upsert_entity(db, TENANT_ID, "Acme", "organization", "d1", ["old1", "old2"])
    entity_id = await upsert_entity(db, TENANT_ID, "Acme", "organization", "d2", ["keep"])
    other = str(ObjectId())
    for doc, chunk in (("d1", "old1"), ("d2", "keep")):
        await upsert_relationship(
            db, TENANT_ID, entity_id, other, "owns", "", doc, [chunk]
        )

    await delete_doc_graph_data(db, TENANT_ID, "d1", ["old1", "old2"])

    entity = await get_entity_by_id(db, entity_id)
    assert (entity["doc_ids"], entity["chunk_ids"]) == (["d2"], ["keep"])
    relationship = await db.relationships.find_one({})
    assert (relationship["doc_ids"], relationship["chunk_ids"]) == (["d2"], ["keep"])


@pytest.mark.parametrize("action", ["delete", "reprocess"])
@pytest.mark.parametrize("qdrant_ok", [True, False])
async def test_routes_clean_up_chunk_ids(db, monkeypatch, action, qdrant_ok):
    doc_id = await _document(db, "a.pdf")
    await upsert_entity(db, TENANT_ID, "Acme", "organization", doc_id, ["old"])
    entity_id = await upsert_entity(db, TENANT_ID, "Acme", "organization", "d2", ["keep"])
    chunks = ["old"]

    async def fake_value(*args):
        return db

    async def get_chunks(*args):
        if not qdrant_ok:
            raise ConnectionError("qdrant down")
        return [SimpleNamespace(id=c) for c in chunks]

    async def delete_chunks(*args):
        chunks.clear()

    async def noop(*args):
        return None

    monkeypatch.setattr(documents_route, "get_db", fake_value)
    monkeypatch.setattr(documents_route, "get_qdrant", fake_value)
    monkeypatch.setattr(documents_route, "get_doc_chunks", get_chunks)
    monkeypatch.setattr(documents_route, "delete_doc_chunks", delete_chunks)
    monkeypatch.setattr(documents_route, "get_blob_client", lambda: None)
    monkeypatch.setattr(documents_route, "_enqueue_conversion", noop)

    if action == "delete":
        await documents_route.delete_document_route(tenant=TENANT, doc_id=doc_id)
    else:
        request = SimpleNamespace(state=SimpleNamespace(trace_id="t"))
        await documents_route.reprocess_document(request, TENANT, doc_id)

    entity = await get_entity_by_id(db, entity_id)
    # The document is always removed; its chunk IDs only if Qdrant could list them.
    assert entity["doc_ids"] == ["d2"]
    assert entity["chunk_ids"] == (["keep"] if qdrant_ok else ["old", "keep"])
