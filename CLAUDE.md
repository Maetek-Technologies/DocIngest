# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

DocIngest is a multi-tenant document ingestion engine that converts documents (PDF, DOCX, HTML, TXT, Markdown) into semantically chunked, vectorized content for RAG and semantic search. It runs as a containerized microservice pipeline.

## Architecture

```
Browser → React Frontend (:3000) → FastAPI API (:8000) → Redis (ARQ job queue) → Workers
                                                                                    │
                                              ┌──────────────┬──────────────────────┘
                                              ▼              ▼                ▼
                                          MongoDB        MinIO (blobs)     Qdrant (vectors)
```

**Services:**
- `ingestion-api` — FastAPI REST API with auth, rate limiting, document management
- `converter-worker` — Docling-based document-to-Markdown conversion (ARQ worker)
- `chunker-worker` — Two-pass chunking + FastEmbed embedding + Qdrant upsert (ARQ worker)
- `graph-worker` — spaCy-based entity & relationship extraction → MongoDB graph store (ARQ worker, gated by `GRAPH_RAG_ENABLED`)
- `frontend` — React/Vite/Chakra UI web application
- `folder-watcher` (watcher) — Monitors directories for auto-ingestion

**Processing pipeline:** Upload → Convert (Docling → Markdown) → Chunk (structural + semantic split) → Embed (FastEmbed) → Store (Qdrant) → (optional) Build Graph (entities + relationships → MongoDB) → (on-demand) Detect Communities (Leiden + extractive summaries)

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Backend API | Python 3.12+, FastAPI, Uvicorn |
| Frontend | React 18, TypeScript, Vite, Chakra UI, TanStack Query |
| Document conversion | Docling (IBM) |
| Embeddings | FastEmbed (BAAI/bge-small-en-v1.5, 384-dim, local) |
| Vector store | Qdrant |
| Metadata store | MongoDB (Motor async driver) |
| NLP / entity extraction | spaCy (`en_core_web_lg`, lazy-loaded singleton) |
| Community detection | python-igraph + leidenalg, scikit-learn (TF-IDF summaries) |
| Blob storage | MinIO (S3-compatible) |
| Job queue | ARQ (async Redis queue) |
| Auth | API keys (SHA-256 hashed) + JWT (bcrypt passwords) |
| Logging | structlog (JSON output) |
| Containerization | Docker Compose |

## Project Structure

```
src/docingest/
├── api/                  # FastAPI application
│   ├── app.py            # App factory, lifespan, middleware, router mounting
│   ├── auth.py           # API key resolution, JWT auth, rate limiting deps
│   ├── middleware.py      # Rate limit headers, request logging middleware
│   └── routes/           # Endpoint modules: documents, search, health, auth, admin
├── config.py             # Pydantic Settings (env-based configuration)
├── db/                   # Database clients
│   ├── blob.py           # MinIO upload/download helpers
│   ├── mongodb.py        # Motor client, indexes, CRUD helpers
│   ├── qdrant.py         # Qdrant client, collection management, upsert/search
│   ├── graph_store.py    # Entity / relationship / community CRUD + indexes
│   └── redis.py          # Redis/ARQ pool management
├── logging_config.py     # structlog JSON configuration
├── models/               # Pydantic data models
│   ├── document.py       # Document, DocumentStatus, ContentType, SourceType enums
│   ├── graph.py          # Entity, Relationship, Community models + EntityType enum
│   └── user.py           # User model, UserRole enum
├── services/             # Business logic
│   ├── api_key_service.py
│   ├── app_logger.py     # Application event logging to MongoDB
│   ├── chunking.py       # Two-pass chunker (structural + semantic)
│   ├── conversion.py     # Docling wrapper, metadata extraction
│   ├── embedding.py      # FastEmbed wrapper
│   ├── entity_extraction.py    # spaCy NER + co-occurrence/SVO relationships, fuzzy dedup
│   ├── relationship_llm.py     # Optional AI relationship extraction (OpenAI-compatible)
│   ├── community_detection.py  # Leiden over entity graph + TF-IDF summaries
│   ├── rate_limiter.py   # Redis token-bucket rate limiter
│   └── reranker.py       # Cross-encoder search reranking
├── watcher/              # Folder watcher for auto-ingestion
│   └── folder.py
└── workers/              # ARQ background workers
    ├── converter.py      # convert_document job (queue: arq:queue:convert)
    ├── chunker.py        # chunk_and_embed job (queue: arq:queue:chunk)
    └── graph_builder.py  # build_graph job (queue: arq:queue:graph)

frontend/                 # React SPA
├── src/
│   ├── api/              # Axios API client modules
│   ├── components/       # UI components (auth, dashboard, documents, search, layout, logs)
│   └── pages/            # Route pages
├── package.json          # Vite + React + Chakra UI + TanStack Query
└── postcss.config.js     # Tailwind CSS config

docker/                   # Dockerfiles for each service
scripts/                  # Utility scripts (e.g., create_api_key.py)
.planning/                # Development planning docs (phases, milestones, research)
```

## Development Commands

### Prerequisites
- Python 3.12+
- Node.js (for frontend)
- Docker & Docker Compose (for infrastructure services)

### Backend

```bash
# Install with dev dependencies
pip install -e ".[dev]"

# Start infrastructure services only
docker compose up mongodb qdrant redis minio -d

# Run API server (with hot reload)
uvicorn docingest.api.app:app --host 0.0.0.0 --port 8000 --reload

# Run converter worker
arq docingest.workers.converter.WorkerSettings

# Run chunker worker
arq docingest.workers.chunker.WorkerSettings

# Run graph worker (only if GRAPH_RAG_ENABLED=true; requires `python -m spacy download en_core_web_lg`)
arq docingest.workers.graph_builder.WorkerSettings

# Run all services via Docker
docker compose up --build
```

### Frontend

```bash
cd frontend
npm install
npm run dev          # Vite dev server
npm run build        # TypeScript check + Vite production build
```

### Testing

```bash
pytest                                    # Run all tests
pytest tests/test_entity_extraction.py    # Run a single file
pytest -k test_extract_entities           # Run by keyword
pytest -x -vv                             # Stop on first failure, verbose
```

- Test config: `asyncio_mode = "auto"`, test path: `tests/`
- Framework: pytest + pytest-asyncio

### Linting

```bash
ruff check src/      # Lint Python code
ruff check --fix src/  # Auto-fix lint issues
```

- Ruff config in `pyproject.toml`: target Python 3.12, line length 100
- Rules enabled: E, F, I, N, UP, B, SIM (pyflakes, pycodestyle, isort, naming, upgrades, bugbear, simplify)

## Key Conventions

### Python
- **Config**: All configuration via environment variables, loaded through `pydantic-settings` (`Settings` class in `config.py`). Use `settings.field_name` — never read `os.environ` directly.
- **Async**: The codebase is async throughout. MongoDB uses Motor, Qdrant client is async, Redis/ARQ is async. Use `async/await` consistently.
- **Models**: Pydantic v2 models with `StrEnum` for status/type enums. Document IDs use MongoDB ObjectId strings.
- **Logging**: Use `structlog.get_logger()` — never `print()` or stdlib `logging` directly. Bind context vars (`trace_id`, `doc_id`) for request tracing.
- **Error handling in workers**: Each pipeline stage has individual try/except blocks that set specific `error_type` and `error_stage` fields on the document record before returning.
- **Multi-tenancy**: All data access is scoped by `tenant_id`. Qdrant uses per-tenant collections (`tenant_{id}`). MinIO paths are prefixed by tenant.
- **Auth**: Two auth mechanisms — API key (`X-API-Key` header) for document/search endpoints, JWT Bearer token for user management endpoints. Use `Tenant` dependency for API-key-authenticated routes, `CurrentUser`/`AdminUser` for JWT routes.
- **Thread-pool offloading**: Sync/blocking calls (Docling conversion, MinIO I/O, FastEmbed embedding) are wrapped in `loop.run_in_executor(None, ...)` to avoid blocking the async event loop. Apply this pattern to any new sync library calls in async code paths.
- **Qdrant collection caching**: Known collection names are cached in a module-level `_known_collections` set to skip redundant `get_collections` RPCs. Update this set when creating or deleting collections.
- **Batched Qdrant upserts**: Large point lists are upserted in batches of 100. Use the `batch_size` parameter of `upsert_chunks()`.
- **Hybrid (sparse) vectors**: The dense vector is unnamed (`""`); the BM25 sparse vector is named `bm25` (`SPARSE_VECTOR_NAME`) with server-side IDF. Create collections only via `ensure_collection` / `create_collection_by_name` so the config stays canonical. Collections created before `HYBRID_SEARCH_ENABLED=true` are dense-only (the chunker falls back to dense-only for them) until rebuilt with `scripts/reindex_hybrid.py` (stop chunker workers first).
- **Rate limiter Lua caching**: The token-bucket Lua script is registered once via `register_script()` at init and called via `EVALSHA`. Do not use raw `eval()` for rate limiting.
- **Concurrent I/O**: Use `asyncio.gather` for independent async operations (e.g., health checks, batch URL ingestion). Prefer concurrent execution over sequential loops.
- **Lazy-loaded ML singletons**: Heavy models (FastEmbed, spaCy `en_core_web_lg`) follow a `_model` + `threading.Lock` lazy-init pattern at module level (see `services/embedding.py` and `services/entity_extraction.py`). Mirror this pattern for any new model that takes >100ms to load — never load at import time.
- **Graph store deduplication**: Entities dedupe on `(tenant_id, name, entity_type)` and relationships on `(tenant_id, source_entity_id, target_entity_id, relation_type)` via unique compound indexes + `$addToSet` upserts. Don't bypass `upsert_entity` / `upsert_relationship` helpers in `db/graph_store.py`.
- **MongoDB index management**: Document indexes live in `db/mongodb.py::ensure_indexes`; graph indexes in `db/graph_store.py::ensure_graph_indexes` (only created when `GRAPH_RAG_ENABLED=true`, in `app.py` lifespan). Add new indexes to whichever helper matches the collection.

### Frontend
- **Component library**: Chakra UI v2 with Emotion
- **Data fetching**: TanStack Query (React Query v5) with Axios client; `refetchOnWindowFocus` is disabled globally
- **Routing**: React Router v6
- **Build**: Vite with TypeScript (strict `--noEmit` check on build)

### API Design
- All API routes are versioned under `/v1/`
- Routers are mounted in `api/app.py` with tag-based grouping
- Error responses use `{"error": {"code": "...", "message": "...", "details": {}}}` format
- Rate limiting enforced per API key via Redis token-bucket (fail-open)
- `GET /v1/documents/stats` returns aggregated counts by status (used by dashboard instead of client-side filtering)
- `GET /v1/config` is public and returns `graph_rag_enabled` and `version`; the web UI uses it to show or hide graph features and shows the version at the bottom of the sidebar. Never add secrets to it.
- **Version**: `pyproject.toml` is the single source of truth. `docingest/version.py` reads it from package metadata (`__version__`) for FastAPI/OpenAPI, `GET /v1/config` and telemetry. On a release, bump `pyproject.toml`, `frontend/package.json` (+ lockfile), the Helm chart `version`/`appVersion`, and add a `CHANGELOG.md` entry (mirrored in `docs-site/release-notes.md`); pushing a `vX.Y.Z` tag publishes the images to GHCR.
- `POST /v1/search` takes `search_mode` (`vector` default | `bm25` | `hybrid`) and optional `hybrid_alpha`. Non-vector modes return 403 unless `HYBRID_SEARCH_ENABLED`, and 409 if the tenant's collection has no sparse vectors yet. Hybrid fuses dense + BM25 with weighted RRF (`services/hybrid_search.py`), scores normalized to 0..1, then reranks as usual. `GET /v1/search/config` returns `hybrid_enabled` and the default `hybrid_alpha`; the web UI uses it to show or hide the search-mode selector.

### Docker
- Each service has its own Dockerfile in `docker/`
- All services use `.env` file for configuration (see `.env.example`)
- Infrastructure services (MongoDB, Qdrant, Redis, MinIO) have health checks
- Workers run with configurable replicas (default: 2 each)

### ARQ Workers
- Converter worker: queue `arq:queue:convert`, max 4 concurrent jobs, 10-min timeout, 3 retries
- Chunker worker: queue `arq:queue:chunk`, max 8 concurrent jobs, 5-min timeout, 3 retries
- Graph builder worker: queue `arq:queue:graph`, max 4 concurrent jobs, `GRAPH_JOB_TIMEOUT_SECONDS` timeout (default 4 h, because AI relationship extraction is slow), 2 retries (30s delay). Stages: fetch chunks → spaCy NER per chunk → resolve/dedupe entities → upsert entities → extract relationships (AI model if configured, else co-occurrence + SVO) → upsert relationships. While the AI model runs, the worker touches the document's `updated_at` every 60 s so the 30-minute stall check doesn't fire. Each stage sets `error_type` / `error_stage` on the document `graph_status` field on failure. The same worker also runs `rebuild_communities`, including the community summary embedding; its image does not include the FastEmbed model, so the first community rebuild in a fresh container downloads it (needs network access, slower first run).
- Workers are started with: `arq docingest.workers.<module>.WorkerSettings`

### Graph RAG (optional feature)
- **Gating**: All graph functionality is gated by `GRAPH_RAG_ENABLED=true`. When false, the `/v1/graph/*` routes return 403 and the graph worker no-ops. Graph indexes are only created in the API lifespan when this flag is true.
- **Async, separate pipeline**: Graph building is NOT inline with chunking — it runs as its own ARQ job (`build_graph`) on a dedicated queue, triggered after a document reaches `COMPLETE` status. The `graph-worker` Docker service runs separately from chunker/converter.
- **Rebuilding graphs**: `POST /v1/documents/{id}/graph/rebuild` (ingest scope) re-queues `build_graph` for a `complete` document; `POST /v1/documents/graph/rebuild` does it for every `complete` document in the tenant (the **Rebuild all graphs** button on the Documents page) and returns `queued` / `in_progress` / `not_ready` counts. Both set `graph_status` to `queued` through one atomic claim (`_queue_graph_build`); the worker sets `building` when it starts. A document with a build in progress is skipped (409 for the single route). A build counts as stalled, and can be rebuilt, after 30 minutes `building` without an update or 24 hours `queued`. `frontend/src/utils/graph.ts` mirrors both limits.
- **Community detection is on-demand**: Communities are not built per-document. `POST /v1/graph/communities/rebuild` (admin scope) returns 202 and queues the `rebuild_communities` ARQ job on `arq:queue:graph`; one rebuild per tenant (atomic claim on the `community_rebuilds` record, `_id = tenant_id`; 409 while one is queued or running; a queued rebuild counts as stalled after 24 h, a running one after `GRAPH_JOB_TIMEOUT_SECONDS` + 10 min). `GET /v1/graph/communities/rebuild/status` returns status, `last_rebuilt_at`, `last_stats`, `documents_changed` (documents whose `graph_built_at` is after the last rebuild) and `can_rebuild` / `cannot_rebuild_reason` for the calling key. The Leiden algorithm runs at multiple resolution levels (`COMMUNITY_RESOLUTIONS`, default `[0.1, 0.5, 1.0]`) producing hierarchical communities, each with a TF-IDF extractive summary embedded via FastEmbed.
- **Community builds replace, not accumulate**: each build writes its communities with a `build_id`; readers (`list_communities`, `search_communities_by_embedding`, `get_graph_stats`, `get_communities_by_level`) only see `community_rebuilds.active_build_id` (no active id = communities without `build_id`, i.e. built before this change); `activate_community_build` switches the id in one write and then deletes every other build; a failed build deletes only its own documents (`discard_community_build`). `child_community_ids` is set, not `$addToSet`. Titles are not unique (the old unique `(tenant_id, level, title)` index is dropped by `ensure_graph_indexes`). Use `insert_community`; `upsert_community` is a legacy helper.
- **Community titles and summaries**: titles are the top 3 member names ranked by document count then passage count (not `mention_count`), skipping dates and heading-like names (`_is_heading_like`: "Chapter 16", "Part I", "Contents"...), no `L{level}:` prefix; summaries only score prose sentences (headings, TOC lines, code fences, JSON and table rows are dropped; markdown symbols stripped).
- **Community list API**: `GET /v1/graph/communities` takes `sort` (`title` default | `size`), `min_entities`, `parent_id`, and items carry `child_count`; the detail response carries `parent` and `children` refs.
- **Graph search**: `POST /v1/graph/search` ranks active-build communities by summary embedding (numpy cosine). Defaults (`limit` 5, no filters) are unchanged. `filter_matches=true` applies the Search page rules on the server: communities with fewer than 3 entities are dropped, matches below `GRAPH_SEARCH_MIN_SCORE` (default 0.61, tuned on bge-small summaries; `min_score` overrides it) are dropped, and nesting is removed (a community is skipped when a kept one is its ancestor or descendant, so one topic doesn't show as Broad, Medium and Fine). `member_limit` (0-20) adds member previews (id, name, type, document and passage counts; one entity query for all matches). Results carry `entity_count`; the response carries `total_communities` (0 = not built yet). Logic in `search_community_matches` (`db/graph_store.py`).
- **Collections**: `entities`, `relationships`, `communities` (all in MongoDB; tenant-scoped).
- **Entity counts**: show `document_count` (`doc_ids`) and `passage_count` (`chunk_ids`). The stored `mention_count` drifts across rebuilds and isn't shown in the UI. Chunk IDs change on reprocess, so pass a document's chunk IDs to `delete_doc_graph_data`; `_cleanup_graph` in `api/routes/documents.py` does this.
- **Relationship extraction**: Without an AI model, relationships are same-sentence co-occurrence (`"co-occurs with"`, dates excluded, at most 8 entities per sentence) plus spaCy SVO triples. Admins can point extraction at any OpenAI-compatible server (vLLM, Ollama, OpenRouter) on the **Graph Settings** page (`/admin/graph`, routes in `api/routes/graph_settings.py`, logic in `services/relationship_llm.py`). Settings live in the `app_settings` collection (`_id: "relationship_extraction"`), not env vars. The API key is write-only: responses only carry `api_key_set`, and a saved key is dropped when the server address changes and is never sent to a different server when listing models. Model answers go through `validate()` (known entity names only, evidence must appear in the passage); rate limits (429), timeouts at the gateway (408) and 5xx errors — including errors OpenRouter reports inside a 200 body — are retried up to `max_retries` (default 5) with jittered exponential backoff, honouring `Retry-After` up to 5 minutes; a read timeout and other 4xx errors are not retried, and the Test button never retries. A passage that still fails falls back to co-occurrence + SVO. `thinking` maps to `chat_template_kwargs.enable_thinking` (vLLM/Ollama) or `reasoning.enabled` (OpenRouter).
- **Graph pages** (`/entities`, `/entities/:id`, `/communities`, `/communities/:id`) are wrapped in `components/common/GraphPageGate.tsx`, which handles a missing API key and graph features being off. The communities page shows levels 0/1/2 as Broad / Medium / Fine (extra levels "Level N") by indentation, and hides 2-entity communities by default. The Search page has an "Include community context" switch, shown only when graph features are on and remembered in localStorage (`docingest_include_community_context`); when on, it sends one `POST /v1/graph/search` (`limit` 3, `filter_matches`, `member_limit` 8) in parallel with the passage search and shows up to 3 matches above the passages.
- **spaCy model**: `en_core_web_lg` must be installed in the graph-worker image (`python -m spacy download en_core_web_lg`); the Dockerfile handles this. Locally, install it before running the worker.

## Environment Variables

See `.env.example` for the full list. Key variables:

- `MONGODB_URI`, `MONGODB_DATABASE` — MongoDB connection
- `QDRANT_HOST`, `QDRANT_PORT` — Qdrant vector store
- `REDIS_URL` — Redis for ARQ job queue and rate limiting
- `MINIO_ENDPOINT`, `MINIO_ACCESS_KEY`, `MINIO_SECRET_KEY`, `MINIO_BUCKET` — Blob storage
- `FASTEMBED_MODEL` — Embedding model name (default: BAAI/bge-small-en-v1.5)
- `CHUNK_MAX_TOKENS`, `CHUNK_OVERLAP_PERCENT` — Chunking parameters
- `EMBEDDING_DIMENSIONS`, `EMBEDDING_BATCH_SIZE` — Embedding config
- `JWT_SECRET_KEY`, `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` — JWT auth config
- `DEFAULT_RATE_LIMIT` — Requests/min per API key
- `HYBRID_SEARCH_ENABLED` — Index BM25 sparse vectors alongside dense ones (default `false`)
- `SPARSE_MODEL`, `HYBRID_ALPHA`, `HYBRID_RRF_K` — Sparse model (default `Qdrant/bm25`) and dense/sparse fusion tuning
- `GRAPH_RAG_ENABLED` — Master switch for entity extraction, relationships, and community detection (default `false`)
- `GRAPH_JOB_TIMEOUT_SECONDS` — Graph worker job timeout (default `14400`, 4 h)
- `SPACY_MODEL` — spaCy model name (default `en_core_web_lg`)
- `ENTITY_CONFIDENCE_THRESHOLD`, `MAX_ENTITIES_PER_CHUNK` — Entity extraction tuning
- `COMMUNITY_RESOLUTIONS`, `COMMUNITY_MAX_CHUNKS`, `COMMUNITY_MAX_SUMMARY_SENTENCES` — Leiden + summary tuning
- `GRAPH_SEARCH_MIN_SCORE` — Minimum similarity for filtered community matches on the Search page (default `0.61`)

## Project plan (required)

This project must always have a `docs/PROJECT_PLAN.md`. It is a living document: the place where the
plan is tracked and changed.

- **Create it if it is missing,** before starting other work. Base it on the actual state of the code,
  docs, and git history, and do not invent plans: list what is unclear as an open question.
- **Contents:** goal, current status, phases or milestones with a status for each (done, in progress,
  planned, blocked), next steps, open questions and decisions, a dated change log, and a "Last updated"
  date.
- **Update it with every push and every PR.** Before pushing or opening a PR, bring it in line with the
  work and include the edit in that same push or PR. Even a small change that alters no status gets a
  brief dated note of what changed.
- **Change the plan when the plan changes.** When scope, priorities, or decisions shift, edit it right
  away and note what changed and why. Keep it honest about what is and is not done.
- **Existing planning docs** (`.planning/ROADMAP.md`) stay where they are.
  Link to them for detail instead of copying them, and keep statuses in agreement.

## SAGE — Persistent Memory

Your brain is powered by SAGE MCP. You have persistent institutional memory.

### Boot Sequence (MANDATORY)
1. Call `sage_inception` as your VERY FIRST action in every new conversation
2. Do NOT respond to the user before booting — your memories must load first
3. Follow the instructions returned by inception (they adapt to the user's settings)

### If SAGE MCP is not connected
Start the node: `sage-gui serve`
MCP config is in `.mcp.json` at project root. Restart your session after starting.
