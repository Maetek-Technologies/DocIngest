"""Community detection service using Leiden algorithm over tenant entity graphs.

Builds hierarchical communities at multiple resolution levels, generates
extractive TF-IDF summaries, embeds them via FastEmbed, and persists to MongoDB.
"""

from __future__ import annotations

import asyncio
import contextlib
import re
from collections import defaultdict
from typing import Any

import igraph as ig
import leidenalg as la
import numpy as np
import structlog
from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo import UpdateOne
from qdrant_client.models import Filter, HasIdCondition
from sklearn.feature_extraction.text import TfidfVectorizer

from docingest.config import settings
from docingest.db.graph_store import (
    activate_community_build,
    discard_community_build,
    insert_community,
)
from docingest.db.qdrant import collection_exists, get_qdrant
from docingest.services.embedding import embed_texts

log = structlog.get_logger()


async def build_communities(
    db: AsyncIOMotorDatabase,
    tenant_id: str,
    build_id: str,
    resolutions: list[float] | None = None,
) -> dict[str, int]:
    """Detect communities and generate summaries for a tenant's entity graph.

    Orchestrates the full pipeline: load graph data, run Leiden at multiple
    resolutions, generate extractive summaries, embed them, and persist.

    Returns stats dict with community counts per level and total.
    """
    if resolutions is None:
        resolutions = settings.community_resolutions

    log.info(
        "community_detection_start",
        tenant_id=tenant_id,
        resolutions=resolutions,
    )

    # 1. Load all entities and relationships for tenant
    entities: list[dict[str, Any]] = await db.entities.find(
        {"tenant_id": tenant_id}
    ).to_list(length=None)

    relationships: list[dict[str, Any]] = await db.relationships.find(
        {"tenant_id": tenant_id}
    ).to_list(length=None)

    # 2. Guard: insufficient graph data. An empty graph replaces stale communities.
    if len(entities) < 3 or len(relationships) == 0:
        log.warning(
            "skipping_community_detection",
            tenant_id=tenant_id,
            entity_count=len(entities),
            relationship_count=len(relationships),
            reason="insufficient graph data",
        )
        await activate_community_build(db, tenant_id, build_id)
        return {"total_communities": 0}

    try:
        stats = await _build_and_store(
            db, tenant_id, build_id, resolutions, entities, relationships
        )
        await activate_community_build(db, tenant_id, build_id)
    except BaseException:
        # BaseException so an ARQ timeout cancellation also cleans up partial documents.
        with contextlib.suppress(Exception):
            await discard_community_build(db, tenant_id, build_id)
        raise

    log.info(
        "community_build_activated",
        tenant_id=tenant_id,
        build_id=build_id,
        total=stats["total_communities"],
    )
    return stats


async def _build_and_store(
    db: AsyncIOMotorDatabase,
    tenant_id: str,
    build_id: str,
    resolutions: list[float],
    entities: list[dict[str, Any]],
    relationships: list[dict[str, Any]],
) -> dict[str, int]:
    """Detect communities and write them (unactivated) under ``build_id``."""
    loop = asyncio.get_running_loop()

    # 3. Build igraph (blocking, offloaded to thread pool)
    graph, id_to_idx = await loop.run_in_executor(
        None, _build_graph, entities, relationships
    )

    log.info(
        "graph_built",
        tenant_id=tenant_id,
        vertices=graph.vcount(),
        edges=graph.ecount(),
    )

    # 4. Run Leiden at multiple resolutions (blocking)
    community_map = await loop.run_in_executor(
        None, _detect_communities_multi_resolution, graph, resolutions
    )

    # 5. Build id-keyed entity lookup (robust against vertex reordering)
    entity_id_to_entity: dict[str, dict[str, Any]] = {
        str(e["_id"]): e for e in entities
    }

    # 6. Process each community: title, summary, embedding, insert
    stats: dict[str, int] = {}
    level_communities: dict[int, list[dict[str, Any]]] = defaultdict(list)

    for level, comm_members_list in community_map.items():
        level_count = 0
        for members in comm_members_list:
            if len(members) < 2:
                continue  # filter singletons

            member_entities = [
                entity_id_to_entity[graph.vs[m]["name"]] for m in members
            ]
            entity_ids = [str(e["_id"]) for e in member_entities]

            title = _generate_community_title(member_entities)

            # Collect unique chunk_ids, capped
            all_chunk_ids: set[str] = set()
            for ent in member_entities:
                all_chunk_ids.update(ent.get("chunk_ids", []))
            chunk_ids_list = list(all_chunk_ids)[: settings.community_max_chunks]

            chunk_texts = await _fetch_chunk_texts(tenant_id, chunk_ids_list)

            summary = ""
            if chunk_texts:
                summary = await loop.run_in_executor(
                    None,
                    _extractive_summary,
                    chunk_texts,
                    settings.community_max_summary_sentences,
                )

            summary_embedding: list[float] | None = None
            if summary:
                embeddings = await loop.run_in_executor(
                    None, embed_texts, [summary]
                )
                summary_embedding = embeddings[0] if embeddings else None

            comm_id = await insert_community(db, tenant_id, build_id, {
                "level": level,
                "title": title,
                "summary": summary,
                "entity_ids": entity_ids,
                "summary_embedding": summary_embedding,
            })

            level_communities[level].append({
                "id": comm_id,
                "entity_ids_set": set(entity_ids),
                "title": title,
                "level": level,
            })
            level_count += 1

        stats[f"level_{level}"] = level_count

    log.info(
        "communities_detected",
        tenant_id=tenant_id,
        stats=stats,
    )

    # 7. Link parent/child hierarchy across levels, rebuilt from scratch each build
    parent_of: dict[str, str] = {}
    children_by_parent: dict[str, list[str]] = defaultdict(list)
    sorted_levels = sorted(level_communities.keys())
    for i in range(1, len(sorted_levels)):
        child_level = sorted_levels[i]
        parent_level = sorted_levels[i - 1]

        for child_comm in level_communities[child_level]:
            best_overlap = 0
            best_parent_id: str | None = None

            for parent_comm in level_communities[parent_level]:
                overlap = len(
                    child_comm["entity_ids_set"] & parent_comm["entity_ids_set"]
                )
                if overlap > best_overlap:
                    best_overlap = overlap
                    best_parent_id = parent_comm["id"]

            if best_parent_id:
                parent_of[child_comm["id"]] = best_parent_id
                children_by_parent[best_parent_id].append(child_comm["id"])

    ops: list[UpdateOne] = [
        UpdateOne({"_id": ObjectId(cid)}, {"$set": {"parent_community_id": pid}})
        for cid, pid in parent_of.items()
    ]
    ops.extend(
        UpdateOne({"_id": ObjectId(pid)}, {"$set": {"child_community_ids": kids}})
        for pid, kids in children_by_parent.items()
    )
    if ops:
        await db.communities.bulk_write(ops, ordered=False)

    stats["total_communities"] = sum(
        v for k, v in stats.items() if k.startswith("level_")
    )

    log.info(
        "community_detection_complete",
        tenant_id=tenant_id,
        total_communities=stats["total_communities"],
    )

    return stats


def _build_graph(
    entities: list[dict[str, Any]],
    relationships: list[dict[str, Any]],
) -> tuple[ig.Graph, dict[str, int]]:
    """Build an undirected igraph.Graph from entity and relationship dicts.

    Deduplicates edges by summing weights for the same (source, target) pair.
    Returns (graph, entity_id_to_vertex_index_map).
    """
    id_to_idx: dict[str, int] = {}
    for i, ent in enumerate(entities):
        id_to_idx[str(ent["_id"])] = i

    g = ig.Graph(n=len(entities), directed=False)

    # Set vertex attributes
    g.vs["name"] = [str(e["_id"]) for e in entities]
    g.vs["entity_name"] = [e.get("name", "") for e in entities]
    g.vs["entity_type"] = [e.get("entity_type", "") for e in entities]

    # Deduplicate edges: sum weights for same (min, max) pair
    edge_weights: dict[tuple[int, int], float] = {}
    for rel in relationships:
        src_idx = id_to_idx.get(rel.get("source_entity_id", ""))
        tgt_idx = id_to_idx.get(rel.get("target_entity_id", ""))
        if src_idx is not None and tgt_idx is not None and src_idx != tgt_idx:
            key = (min(src_idx, tgt_idx), max(src_idx, tgt_idx))
            edge_weights[key] = edge_weights.get(key, 0.0) + rel.get("weight", 1.0)

    if edge_weights:
        edges, weights = zip(*[(k, v) for k, v in edge_weights.items()], strict=True)
        g.add_edges(list(edges))
        g.es["weight"] = list(weights)

    return g, id_to_idx


def _detect_communities_multi_resolution(
    graph: ig.Graph,
    resolutions: list[float],
) -> dict[int, list[list[int]]]:
    """Run Leiden algorithm at each resolution level using CPMVertexPartition.

    Lower resolution = fewer, larger communities.
    Higher resolution = more, smaller communities.

    Returns {level: [[vertex_indices_in_community], ...]}.
    """
    results: dict[int, list[list[int]]] = {}

    for level, resolution in enumerate(resolutions):
        partition = la.find_partition(
            graph,
            la.CPMVertexPartition,
            resolution_parameter=resolution,
            weights="weight",
        )

        # Convert membership list to community member lists
        communities: dict[int, list[int]] = {}
        for vertex_idx, comm_id in enumerate(partition.membership):
            communities.setdefault(comm_id, []).append(vertex_idx)

        results[level] = list(communities.values())

    return results


_FENCE_RE = re.compile(r"(```|~~~).*?(?:\1|\Z)", re.DOTALL)
_HEADING_LINE_RE = re.compile(r"^#{1,6}(\s|$)")
_TOC_LINE_RE = re.compile(r"(?:\.{3,}|\u2026|\t|\s)\s*\d{1,4}[*_\s]*$")
_JSONISH_LINE_RE = re.compile(r'^(?:[\[\]{}(),]|"[^"]*"\s*:)')
_IMAGE_RE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_LIST_MARKER_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
_QUOTE_RE = re.compile(r"^\s*>\s*")
_SENTENCE_END_RE = re.compile(r"[.!?][\"')\]]?$")


def _clean_markdown_line(line: str) -> str:
    """Strip markdown syntax from a single line, leaving plain text."""
    line = _IMAGE_RE.sub("", line)
    line = _LINK_RE.sub(r"\1", line)
    line = _HTML_TAG_RE.sub("", line)
    line = _LIST_MARKER_RE.sub("", line)
    line = _QUOTE_RE.sub("", line)
    line = line.replace("`", "").replace("*", "").replace("__", "")
    return re.sub(r"\s+", " ", line).strip()


def _is_non_prose_line(line: str) -> bool:
    stripped = line.strip()
    if (
        _HEADING_LINE_RE.match(stripped)
        or _TOC_LINE_RE.search(stripped)
        or _JSONISH_LINE_RE.match(stripped)
        or stripped.startswith("|")
    ):
        return True
    non_space = [c for c in stripped if not c.isspace()]
    letters = sum(1 for c in non_space if c.isalpha())
    return bool(non_space) and letters / len(non_space) < 0.6


def _prose_paragraphs(text: str) -> list[str]:
    """Return cleaned prose paragraphs, dropping headings, TOC lines, code, JSON, tables."""
    text = _FENCE_RE.sub("\n", text)
    paragraphs: list[str] = []
    current: list[str] = []

    def flush() -> None:
        if current:
            joined = " ".join(current).strip()
            if joined:
                paragraphs.append(joined)
            current.clear()

    for raw in text.splitlines():
        if not raw.strip():
            flush()
            continue
        if _is_non_prose_line(raw):
            flush()
            continue
        cleaned = _clean_markdown_line(raw)
        if cleaned:
            current.append(cleaned)
    flush()
    return paragraphs


def _is_prose_sentence(s: str) -> bool:
    return len(s) > 20 and len(s.split()) >= 5 and bool(_SENTENCE_END_RE.search(s))


def _extractive_summary(texts: list[str], max_sentences: int = 5) -> str:
    """Generate an extractive summary from texts using TF-IDF sentence scoring.

    Only prose is considered: markdown headings, table-of-contents lines, code
    blocks, JSON and table rows are dropped and markdown symbols stripped. The
    top-k sentences are returned in their original order.
    """
    paragraphs: list[str] = []
    sentences: list[str] = []
    for text in texts:
        for para in _prose_paragraphs(text):
            paragraphs.append(para)
            for s in re.split(r"(?<=[.!?])\s+", para):
                s = s.strip()
                if _is_prose_sentence(s):
                    sentences.append(s)

    if not sentences:
        return " ".join(paragraphs)[:500] if paragraphs else ""

    if len(sentences) <= max_sentences:
        return " ".join(sentences)

    vectorizer = TfidfVectorizer(stop_words="english", max_features=5000)
    tfidf_matrix = vectorizer.fit_transform(sentences)
    scores = np.asarray(tfidf_matrix.mean(axis=1)).flatten()

    top_indices = np.argsort(scores)[-max_sentences:]
    top_indices = sorted(top_indices)

    return " ".join(sentences[i] for i in top_indices)


_HEADING_NAME_RE = re.compile(
    r"^(?:chapter|part|section|appendix|figure|fig\.?|table|page|volume|vol\.?|book"
    r"|lesson|unit|module|step)\s+(?:\d+(?:\.\d+)*|[ivxlcdm]+|[a-z])\b",
    re.IGNORECASE,
)
_STRUCTURE_NAMES = frozenset({
    "contents", "table of contents", "index", "preface", "foreword", "introduction",
    "acknowledgments", "acknowledgements", "bibliography", "references", "glossary",
    "appendix", "epilogue", "prologue", "conclusion", "summary", "chapter", "part",
    "section", "notes",
})
_NUMBER_RE = re.compile(r"^\d+(?:[.,]\d+)*$")


def _is_heading_like(name: str) -> bool:
    """True for names such as 'Chapter 16', 'Part I', 'Contents' or plain numbers."""
    n = name.strip()
    return bool(
        _HEADING_NAME_RE.match(n) or n.casefold() in _STRUCTURE_NAMES or _NUMBER_RE.match(n)
    )


def _generate_community_title(member_entities: list[dict[str, Any]]) -> str:
    """Generate a deterministic title from the top three member names.

    Members are ranked by document count, then passage count, then name.
    mention_count is deliberately not used because it drifts across rebuilds.
    Dates and heading-like names are skipped unless nothing else is left.
    """

    def key(e: dict[str, Any]) -> tuple[int, int, str, str]:
        name = e.get("name", "") or ""
        return (
            -len(e.get("doc_ids") or []),
            -len(e.get("chunk_ids") or []),
            name.casefold(),
            name,
        )

    named = [e for e in member_entities if (e.get("name") or "").strip()]
    candidates = [
        e for e in named
        if e.get("entity_type") != "date" and not _is_heading_like(e["name"])
    ]
    if not candidates:
        candidates = named

    names: list[str] = []
    seen: set[str] = set()
    for e in sorted(candidates, key=key):
        name = e["name"].strip()
        if name.casefold() in seen:
            continue
        seen.add(name.casefold())
        names.append(name)
        if len(names) == 3:
            break
    return ", ".join(names) if names else "Untitled community"


async def _fetch_chunk_texts(
    tenant_id: str,
    chunk_ids: list[str],
    batch_size: int = 100,
) -> list[str]:
    """Fetch chunk_text payloads from Qdrant by point IDs in batches.

    Returns list of non-empty chunk text strings.
    """
    if not chunk_ids:
        return []

    client = await get_qdrant()
    if not await collection_exists(client, tenant_id):
        return []

    collection = f"tenant_{tenant_id}"
    texts: list[str] = []

    for i in range(0, len(chunk_ids), batch_size):
        batch = chunk_ids[i : i + batch_size]
        points, _ = await client.scroll(
            collection_name=collection,
            scroll_filter=Filter(
                must=[HasIdCondition(has_id=batch)]
            ),
            limit=batch_size,
            with_payload=["chunk_text"],
            with_vectors=False,
        )
        for p in points:
            text = p.payload.get("chunk_text", "")
            if text:
                texts.append(text)

    return texts
