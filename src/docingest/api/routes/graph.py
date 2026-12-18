"""Graph RAG API routes for community detection and graph queries.

Community routes: list (sort, min_entities, parent_id), detail (parent/children refs),
POST /communities/rebuild (202, runs on the graph worker) and GET
/communities/rebuild/status (state, last rebuild, stale-document count, can_rebuild).
POST /search ranks communities; filter_matches applies the Search page rules (size, minimum
score, no nesting) and member_limit adds member previews.
"""

import asyncio
import time
import uuid
from datetime import UTC, datetime
from typing import Literal

import structlog
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from motor.motor_asyncio import AsyncIOMotorDatabase
from pydantic import BaseModel, Field

from docingest.api.auth import AdminScope, ReadScope
from docingest.config import settings
from docingest.db.community_rebuilds import (
    claim_community_rebuild,
    count_documents_changed_since,
    effective_status,
    fail_community_rebuild,
    get_community_rebuild,
    last_rebuilt_at,
)
from docingest.db.graph_store import (
    get_community_by_id,
    get_community_refs,
    get_entities_by_ids,
    get_entity_by_id,
    list_communities,
    list_entities,
    search_community_matches,
)
from docingest.db.mongodb import get_db, list_document_refs
from docingest.db.redis import get_redis_pool
from docingest.models.api_key import ApiKeyScope, key_has_scope
from docingest.models.graph import EntityType
from docingest.services.embedding import embed_query

log = structlog.get_logger()

router = APIRouter(prefix="/graph", tags=["graph"])


# --- Response Models ---


class EntityResponse(BaseModel):
    id: str
    tenant_id: str
    name: str
    entity_type: str
    mention_count: int = 0
    document_count: int = 0
    passage_count: int = 0
    doc_ids: list[str] = []
    chunk_ids: list[str] = []
    created_at: str
    updated_at: str


class EntityDocument(BaseModel):
    id: str
    source_ref: str


class EntityDetailResponse(EntityResponse):
    documents: list[EntityDocument] = []


class EntityListResponse(BaseModel):
    entities: list[EntityResponse]
    total: int
    page: int
    per_page: int


class CommunitySummary(BaseModel):
    id: str
    level: int
    title: str
    summary: str
    entity_count: int = 0
    child_count: int = 0
    parent_community_id: str | None = None
    child_community_ids: list[str] = []
    created_at: str
    updated_at: str


class CommunityRef(BaseModel):
    id: str
    title: str
    level: int
    entity_count: int = 0


class CommunityRebuildQueued(BaseModel):
    status: Literal["queued"]
    build_id: str


class CommunityRebuildStatus(BaseModel):
    status: Literal["never", "queued", "running", "complete", "failed"]
    requested_at: str | None = None
    started_at: str | None = None
    finished_at: str | None = None
    last_rebuilt_at: str | None = None
    last_stats: dict[str, int] = {}
    error: str | None = None
    documents_changed: int = 0
    can_rebuild: bool
    cannot_rebuild_reason: str | None = None


class CommunityDetailResponse(BaseModel):
    id: str
    level: int
    title: str
    summary: str
    entity_count: int = 0
    entity_ids: list[str] = []
    parent_community_id: str | None = None
    child_community_ids: list[str] = []
    created_at: str
    updated_at: str
    member_entities: list[EntityResponse] = []
    parent: CommunityRef | None = None
    children: list[CommunityRef] = []


class CommunityListResponse(BaseModel):
    communities: list[CommunitySummary]
    total: int
    page: int
    per_page: int


# 2-entity communities are hidden, as on the Communities page (Phase 19 D-03)
GRAPH_SEARCH_MIN_ENTITIES = 3


class GraphSearchRequest(BaseModel):
    query: str
    limit: int = Field(default=5, ge=1, le=20)
    filter_matches: bool = False
    member_limit: int = Field(default=0, ge=0, le=20)
    min_score: float | None = Field(default=None, ge=-1.0, le=1.0)


class CommunityMember(BaseModel):
    id: str
    name: str
    entity_type: str
    document_count: int
    passage_count: int


class CommunityMatch(BaseModel):
    id: str
    title: str
    summary: str
    level: int
    score: float
    entity_ids: list[str] = []
    entity_count: int = 0
    members: list[CommunityMember] = []


class GraphSearchResponse(BaseModel):
    results: list[CommunityMatch]
    query_tokens: int
    search_time_ms: int
    total_communities: int = 0


# --- Mapper Helpers ---


def _entity_to_response(doc: dict) -> EntityResponse:
    return EntityResponse(
        id=str(doc["_id"]),
        tenant_id=doc["tenant_id"],
        name=doc["name"],
        entity_type=doc["entity_type"],
        mention_count=doc.get("mention_count", 0),
        document_count=doc.get("document_count", len(doc.get("doc_ids", []))),
        passage_count=doc.get("passage_count", len(doc.get("chunk_ids", []))),
        doc_ids=doc.get("doc_ids", []),
        chunk_ids=doc.get("chunk_ids", []),
        created_at=doc["created_at"].isoformat(),
        updated_at=doc["updated_at"].isoformat(),
    )


def _community_to_summary(doc: dict) -> CommunitySummary:
    return CommunitySummary(
        id=str(doc["_id"]),
        level=doc["level"],
        title=doc.get("title", ""),
        summary=doc.get("summary", ""),
        entity_count=doc.get("entity_count", len(doc.get("entity_ids", []))),
        child_count=doc.get("child_count", len(doc.get("child_community_ids", []))),
        parent_community_id=doc.get("parent_community_id"),
        child_community_ids=doc.get("child_community_ids", []),
        created_at=doc["created_at"].isoformat(),
        updated_at=doc["updated_at"].isoformat(),
    )


def _community_to_detail(
    doc: dict,
    members: list[EntityResponse],
    parent: CommunityRef | None = None,
    children: list[CommunityRef] | None = None,
) -> CommunityDetailResponse:
    return CommunityDetailResponse(
        id=str(doc["_id"]),
        level=doc["level"],
        title=doc.get("title", ""),
        summary=doc.get("summary", ""),
        entity_count=len(doc.get("entity_ids", [])),
        entity_ids=[str(eid) for eid in doc.get("entity_ids", [])],
        parent_community_id=doc.get("parent_community_id"),
        child_community_ids=doc.get("child_community_ids", []),
        created_at=doc["created_at"].isoformat(),
        updated_at=doc["updated_at"].isoformat(),
        member_entities=members,
        parent=parent,
        children=children or [],
    )


# --- Routes ---


@router.post("/communities/rebuild", status_code=202)
async def rebuild_communities(
    request: Request,
    tenant: AdminScope,
    db: AsyncIOMotorDatabase = Depends(get_db),  # noqa: B008
) -> CommunityRebuildQueued:
    """Queue a community rebuild on the graph worker. One per tenant at a time."""
    if not settings.graph_rag_enabled:
        raise HTTPException(status_code=403, detail="Graph RAG is not enabled")
    tenant_id = tenant["tenant_id"]
    build_id = await claim_community_rebuild(db, tenant_id)
    if build_id is None:
        raise HTTPException(
            status_code=409, detail="A community rebuild is already queued or running"
        )
    trace_id = getattr(getattr(request, "state", None), "trace_id", None) or uuid.uuid4().hex[:16]
    try:
        pool = await get_redis_pool()
        await pool.enqueue_job(
            "rebuild_communities",
            tenant_id=tenant_id,
            build_id=build_id,
            trace_id=trace_id,
            _queue_name="arq:queue:graph",
        )
    except Exception as e:
        log.error("community_rebuild_enqueue_failed", tenant_id=tenant_id, error=str(e))
        await fail_community_rebuild(
            db, tenant_id, build_id, "Could not queue the community rebuild"
        )
        raise HTTPException(
            status_code=503, detail="Could not queue the community rebuild"
        ) from e
    log.info("community_rebuild_requested", tenant_id=tenant_id, build_id=build_id)
    return CommunityRebuildQueued(status="queued", build_id=build_id)


@router.get("/communities/rebuild/status")
async def community_rebuild_status(
    tenant: ReadScope,
    db: AsyncIOMotorDatabase = Depends(get_db),  # noqa: B008
) -> CommunityRebuildStatus:
    """Rebuild state, last rebuild time, last stats and how many documents changed since."""
    if not settings.graph_rag_enabled:
        raise HTTPException(status_code=403, detail="Graph RAG is not enabled")
    tenant_id = tenant["tenant_id"]
    now = datetime.now(UTC)
    record = await get_community_rebuild(db, tenant_id)
    last = await last_rebuilt_at(db, tenant_id, record)
    changed = await count_documents_changed_since(db, tenant_id, last)
    status = effective_status(record, now)
    stored = (record or {}).get("status")
    error = None
    if status == "failed":
        error = (
            record.get("error")
            if record and stored == "failed"
            else "The last rebuild stopped without finishing"
        )
    can = key_has_scope(tenant.get("scopes"), ApiKeyScope.ADMIN)

    def iso(key: str) -> str | None:
        value = (record or {}).get(key)
        return value.isoformat() if value else None

    return CommunityRebuildStatus(
        status=status,
        requested_at=iso("requested_at"),
        started_at=iso("started_at"),
        finished_at=iso("finished_at"),
        last_rebuilt_at=last.isoformat() if last else None,
        last_stats=(record or {}).get("last_stats") or {},
        error=error,
        documents_changed=changed,
        can_rebuild=can,
        cannot_rebuild_reason=(
            None if can else "Rebuilding communities needs an API key with admin scope."
        ),
    )


@router.get("/entities")
async def list_entities_route(
    tenant: ReadScope,
    entity_type: str | None = None,
    q: str | None = None,
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    exclude_type: EntityType | None = None,
    sort: Literal["name", "documents"] = "name",
    include_ids: bool = True,
    db: AsyncIOMotorDatabase = Depends(get_db),  # noqa: B008
) -> EntityListResponse:
    """Paginated entity list with optional type filters, name search and sort order."""
    if not settings.graph_rag_enabled:
        raise HTTPException(status_code=403, detail="Graph RAG is not enabled")
    docs, total = await list_entities(
        db, tenant["tenant_id"], entity_type=entity_type, q=q,
        page=page, per_page=per_page, exclude_type=exclude_type, sort=sort,
        include_ids=include_ids,
    )
    log.info(
        "graph_entities_list",
        tenant_id=tenant["tenant_id"], page=page, count=len(docs), total=total,
    )
    return EntityListResponse(
        entities=[_entity_to_response(d) for d in docs],
        total=total, page=page, per_page=per_page,
    )


@router.get("/entities/{entity_id}")
async def get_entity_detail(
    tenant: ReadScope,
    entity_id: str,
    db: AsyncIOMotorDatabase = Depends(get_db),  # noqa: B008
) -> EntityDetailResponse:
    """Entity detail with the documents that mention it, scoped to the tenant."""
    if not settings.graph_rag_enabled:
        raise HTTPException(status_code=403, detail="Graph RAG is not enabled")
    doc = await get_entity_by_id(db, entity_id, tenant_id=tenant["tenant_id"])
    if not doc:
        raise HTTPException(status_code=404, detail="Entity not found")
    log.info(
        "graph_entities_detail",
        tenant_id=tenant["tenant_id"], entity_id=entity_id,
    )
    documents = await list_document_refs(db, tenant["tenant_id"], doc.get("doc_ids", []))
    return EntityDetailResponse(
        **_entity_to_response(doc).model_dump(),
        documents=[
            EntityDocument(id=str(d["_id"]), source_ref=d.get("source_ref", ""))
            for d in documents
        ],
    )


@router.get("/communities")
async def list_communities_route(
    tenant: ReadScope,
    level: int | None = None,
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    sort: Literal["title", "size"] = "title",
    min_entities: int = Query(0, ge=0),
    parent_id: str | None = None,
    db: AsyncIOMotorDatabase = Depends(get_db),  # noqa: B008
) -> CommunityListResponse:
    """Paginated community list: level filter, size sort, size floor, children of a parent."""
    if not settings.graph_rag_enabled:
        raise HTTPException(status_code=403, detail="Graph RAG is not enabled")
    docs, total = await list_communities(
        db, tenant["tenant_id"], level=level, page=page, per_page=per_page,
        sort=sort, min_entities=min_entities, parent_id=parent_id,
    )
    log.info(
        "graph_communities_list",
        tenant_id=tenant["tenant_id"], level=level, page=page, count=len(docs), total=total,
    )
    return CommunityListResponse(
        communities=[_community_to_summary(d) for d in docs],
        total=total, page=page, per_page=per_page,
    )


@router.get("/communities/{community_id}")
async def get_community_detail(
    tenant: ReadScope,
    community_id: str,
    db: AsyncIOMotorDatabase = Depends(get_db),  # noqa: B008
) -> CommunityDetailResponse:
    """Community detail with expanded member entities."""
    if not settings.graph_rag_enabled:
        raise HTTPException(status_code=403, detail="Graph RAG is not enabled")
    comm = await get_community_by_id(db, community_id, tenant["tenant_id"])
    if not comm:
        raise HTTPException(status_code=404, detail="Community not found")
    tenant_id = tenant["tenant_id"]
    parent_id = comm.get("parent_community_id")
    member_docs, parent_refs, child_refs = await asyncio.gather(
        get_entities_by_ids(db, tenant_id, comm.get("entity_ids", [])),
        get_community_refs(db, tenant_id, [parent_id] if parent_id else []),
        get_community_refs(db, tenant_id, comm.get("child_community_ids", [])),
    )
    members = [_entity_to_response(d) for d in member_docs]
    log.info(
        "graph_communities_detail",
        tenant_id=tenant["tenant_id"], community_id=community_id,
        member_count=len(members),
    )
    return _community_to_detail(
        comm,
        members,
        parent=CommunityRef(**parent_refs[0]) if parent_refs else None,
        children=[CommunityRef(**r) for r in child_refs],
    )


@router.post("/search")
async def graph_search(
    tenant: ReadScope,
    request: GraphSearchRequest,
    db: AsyncIOMotorDatabase = Depends(get_db),  # noqa: B008
) -> GraphSearchResponse:
    """Embed query, rank tenant communities by cosine similarity, return top-k."""
    if not settings.graph_rag_enabled:
        raise HTTPException(status_code=403, detail="Graph RAG is not enabled")
    log.info("graph_search_started", tenant_id=tenant["tenant_id"], query=request.query)
    start = time.monotonic()
    loop = asyncio.get_running_loop()
    query_vector, token_count = await loop.run_in_executor(None, embed_query, request.query)
    tenant_id = tenant["tenant_id"]
    min_score = (
        request.min_score
        if request.min_score is not None
        else (settings.graph_search_min_score if request.filter_matches else None)
    )
    scored_matches, total = await search_community_matches(
        db,
        tenant_id,
        query_vector,
        limit=request.limit,
        min_entities=GRAPH_SEARCH_MIN_ENTITIES if request.filter_matches else 0,
        min_score=min_score,
        exclude_nested=request.filter_matches,
    )

    entity_index: dict[str, dict] = {}
    if request.member_limit > 0 and scored_matches:
        all_ids = list(
            dict.fromkeys(str(e) for _, comm in scored_matches for e in comm.get("entity_ids", []))
        )
        entity_index = {
            str(doc["_id"]): doc for doc in await get_entities_by_ids(db, tenant_id, all_ids)
        }

    def _members(comm: dict) -> list[CommunityMember]:
        if not entity_index:
            return []
        docs = [
            entity_index[str(e)] for e in comm.get("entity_ids", []) if str(e) in entity_index
        ]
        docs.sort(
            key=lambda d: (
                -len(d.get("doc_ids", [])),
                -len(d.get("chunk_ids", [])),
                d.get("name", "").casefold(),
            )
        )
        return [
            CommunityMember(
                id=str(d["_id"]),
                name=d.get("name", ""),
                entity_type=str(d.get("entity_type", "")),
                document_count=len(d.get("doc_ids", [])),
                passage_count=len(d.get("chunk_ids", [])),
            )
            for d in docs[: request.member_limit]
        ]

    elapsed_ms = int((time.monotonic() - start) * 1000)
    results = [
        CommunityMatch(
            id=str(comm["_id"]),
            title=comm.get("title", ""),
            summary=comm.get("summary", ""),
            level=comm["level"],
            score=round(score, 4),
            entity_ids=[str(eid) for eid in comm.get("entity_ids", [])],
            entity_count=len(comm.get("entity_ids", [])),
            members=_members(comm),
        )
        for score, comm in scored_matches
    ]
    log.info(
        "graph_search_complete",
        tenant_id=tenant["tenant_id"], result_count=len(results),
        search_time_ms=elapsed_ms,
        filter_matches=request.filter_matches,
        total_communities=total,
    )
    return GraphSearchResponse(
        results=results,
        query_tokens=token_count,
        search_time_ms=elapsed_ms,
        total_communities=total,
    )
