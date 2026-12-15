"""Sparse (BM25-style) embeddings for hybrid search.

Uses FastEmbed's ``Qdrant/bm25`` model, which emits per-chunk term-frequency
weights. IDF is applied server-side by Qdrant (``Modifier.IDF`` on the sparse
vector config), so scores stay corpus-correct as a tenant's collection grows.
"""

import threading

import structlog
from fastembed import SparseTextEmbedding
from qdrant_client.models import SparseVector

from docingest.config import settings

log = structlog.get_logger()

_model: SparseTextEmbedding | None = None
_model_lock = threading.Lock()


def _get_model() -> SparseTextEmbedding:
    """Lazy-init the FastEmbed sparse model.

    Thread-safe: uses double-checked locking so that concurrent
    ``run_in_executor`` calls don't race during initialization. Mirrors the
    lazy-singleton pattern in ``services/embedding.py``.
    """
    global _model
    if _model is None:
        with _model_lock:
            if _model is None:
                log.info("loading sparse model", model=settings.sparse_model)
                _model = SparseTextEmbedding(model_name=settings.sparse_model)
                log.info("sparse model loaded", model=settings.sparse_model)
    return _model


def _to_sparse_vector(embedding) -> SparseVector:
    return SparseVector(indices=embedding.indices.tolist(), values=embedding.values.tolist())


def embed_sparse_texts(texts: list[str]) -> list[SparseVector]:
    """Embed a batch of chunk texts as sparse vectors. Blocking/CPU-bound."""
    model = _get_model()
    all_vectors: list[SparseVector] = []

    for i in range(0, len(texts), settings.embedding_batch_size):
        batch = texts[i : i + settings.embedding_batch_size]
        with _model_lock:
            embeddings = list(model.embed(batch))
        all_vectors.extend(_to_sparse_vector(e) for e in embeddings)

    log.info("sparse embedded texts", count=len(texts))
    return all_vectors


def embed_sparse_query(query: str) -> SparseVector:
    """Embed a single query string as a sparse vector. Blocking/CPU-bound."""
    model = _get_model()
    with _model_lock:
        embeddings = list(model.query_embed(query))
    return _to_sparse_vector(embeddings[0])
