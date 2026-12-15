# Proposed Next Feature: Hybrid Search (BM25 + Vector)

This document proposes the next major feature for DocIngest based on its niche as a
**developer-first, self-hosted ingestion API for RAG builders**.

---

## Recommendation

**Hybrid search combining sparse (BM25) and dense (vector) retrieval.**

This is the highest-impact next feature because it directly improves retrieval quality —
the #1 pain point in RAG systems — while staying squarely within DocIngest's positioning
as an API-first building block.

---

## Why Hybrid Search

### 1. Directly Addresses the #1 RAG Pain Point

Retrieval quality is the biggest challenge in RAG systems. Vector search alone has known
limitations:

- Struggles with exact keyword matches (product codes, names, technical terms)
- Can miss documents with different wording but same meaning
- Suffers from "semantic drift" in large corpora

Hybrid search is proven to improve retrieval accuracy by **10–30%** in benchmarks. For
developers building RAG products, this is a direct value multiplier.

### 2. Fits the Niche Perfectly

DocIngest's target users are **developers building RAG products**. They need:

- **API-level control** — Hybrid search as a parameter (`"search_mode": "hybrid"`) fits
  the developer-first model
- **Production-quality retrieval** — Not a research feature, a proven technique
- **No additional infrastructure** — Qdrant already supports sparse vectors natively

This isn't moving toward "chat app" territory (like RAGFlow) or "managed SaaS" (like
Ragie). It's strengthening the core API.

### 3. Builds on Existing Architecture

DocIngest already has:

- Qdrant as the vector store (supports hybrid search via sparse vectors)
- Chunking pipeline (can generate BM25 index alongside vectors)
- Reranking infrastructure (can rerank hybrid results)
- Search API (just needs a new parameter)

Implementation is additive, not a rewrite.

### 4. Differentiates from Competitors

| Competitor    | Hybrid Search Status                  |
|---------------|---------------------------------------|
| RAGFlow       | ✅ Has it, but less API-clean         |
| Unstructured  | ❌ Parse-only                         |
| Ragie         | ✅ Has it                             |
| LlamaCloud    | ❌ Not prominently featured           |
| Vectara       | ✅ Has it                             |

DocIngest can implement hybrid search **better** than most by:

- Making it a simple API parameter (developer experience)
- Combining it with the existing local reranker (quality)
- Keeping it self-hosted (data sovereignty)

### 5. Proven, Not Experimental

Hybrid search isn't a bet on a new technique — it's table stakes for production RAG.
Anthropic, Cohere, and others have published extensively on its effectiveness. This is a
"must-have" feature, not a "nice-to-have."

---

## Implementation Sketch

### What to Build

**1. Sparse Vector Generation**

Generate BM25-style sparse vectors during chunking (alongside dense embeddings). Use a
library like `bm25s` or implement TF-IDF with Qdrant's sparse vector support. Store in
Qdrant alongside dense vectors.

**2. Hybrid Search API**

```json
POST /v1/search
{
  "query": "quarterly revenue",
  "search_mode": "hybrid",
  "hybrid_alpha": 0.7,
  "limit": 10,
  "rerank": true
}
```

New parameters:

| Parameter      | Type   | Description                                                    |
|----------------|--------|----------------------------------------------------------------|
| `search_mode`  | string | `"vector"` (default) \| `"bm25"` \| `"hybrid"`                 |
| `hybrid_alpha` | float  | Weighting between sparse/dense (0 = all BM25, 1 = all vector)  |

**3. Reciprocal Rank Fusion (RRF)**

Combine sparse and dense results using RRF or weighted scoring. Pass combined results
through the existing reranker.

**4. Configuration**

```env
HYBRID_SEARCH_ENABLED=true
BM25_MODEL=bm25s
HYBRID_ALPHA=0.7
```

### Effort Estimate

| Task                              | Estimate   |
|-----------------------------------|------------|
| Sparse vector generation          | 2–3 days   |
| Qdrant sparse vector support      | 1–2 days   |
| Hybrid search logic (RRF, API)    | 2–3 days   |
| Testing & benchmarking            | 2–3 days   |
| Documentation                     | 1 day      |
| **Total**                         | **~2 weeks** |

---

## Alternative Strong Candidates

If hybrid search doesn't feel right, here are other high-impact options.

### A. Incremental Ingestion with Change Detection

**What:** Detect changes within documents (not just whole-document dedup) and only
re-process affected chunks.

**Why it makes sense:**

- DocIngest already has `source_hash` dedup, but it's all-or-nothing
- For large corpora (10k+ docs), even "free" re-indexing is slow
- Critical for production use (documents change over time)
- Builds on existing infrastructure

**Why it's second choice:**

- Less immediately impactful than retrieval quality
- More complex to implement correctly (chunk-level diffing)
- Not as "visible" to developers (backend optimization)

### B. Connector Framework (Slack, Notion, Google Drive)

**What:** Pre-built integrations to pull documents from common SaaS tools.

**Why it makes sense:**

- #1 request for most ingestion platforms
- Reduces friction dramatically
- Makes DocIngest more "complete"

**Why it's second choice:**

- Moves away from "API-first building block" positioning
- Creates maintenance burden (APIs change constantly)
- Somewhat commoditized (many connector libraries exist)
- Less defensible as a differentiator

### C. Contextual Retrieval (Anthropic-style)

**What:** Prepend document-level context to each chunk before embedding (e.g., "This
chunk is from page 3 of 'Q4 Financial Report', in the 'Revenue' section").

**Why it makes sense:**

- Proven to improve retrieval quality (Anthropic's blog post showed 49% error reduction)
- Relatively straightforward to implement
- Developer-focused (happens at ingestion time)

**Why it's second choice:**

- Requires an LLM call per chunk (adds cost/complexity)
- Less "standard" than hybrid search
- Could be an *addition* to hybrid search, not a replacement

---

## What to Avoid

### Managed Cloud

**Why not:** It's a business model change, not a feature. Requires significant
infrastructure (billing, multi-region, support). Better to wait until the OSS product
has more traction.

### Chat UI

**Why not:** Moves away from "developer API" positioning. DocIngest's strength is being
a building block, not an end-user app. Let customers build their own UIs.

### More Document Formats (PPTX, XLSX, images)

**Why not:** Docling already supports many formats. Adding more is table stakes, not a
differentiator. Lower priority than retrieval quality.

---

## Future Roadmap

After hybrid search, the natural progression would be:

1. **Contextual retrieval** — further quality improvements via document-level context
2. **Incremental ingestion** — production readiness for changing documents
3. **Connectors** — friction reduction, but only after core is solid

The key is to keep strengthening the core API for developers, not drift toward becoming
a chat app or managed SaaS.

---

## Summary

Hybrid search is the right next feature because it:

1. Directly improves the core value proposition (retrieval quality)
2. Fits the developer-first, API-centric niche
3. Builds on existing architecture (Qdrant, reranking)
4. Differentiates from competitors
5. Is proven, not experimental
6. Can be implemented in ~2 weeks
