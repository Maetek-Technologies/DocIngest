# Roadmap: DocIngest

**Current milestone:** v1.2 Product Completeness (next release: 1.2)
**Last updated:** 2026-12-18
**In progress:** none
**Next:** Phase 21 (Cleaner Entity Extraction), then Phase 22 (Connector Framework), then Phase 23 (Parallel Graph Builds); not started

---

## Milestones

- ✅ **v1.0 MVP** — Phases 1-7 (shipped 2026-03-04)
- ✅ **v1.0.1 Graph RAG Extension** — Phases 8-15 (shipped 2026-04-17)
- ✅ **v1.1 Graph Frontend** — Phases 16-20 (shipped 2026-12-18 as release 1.1.0)
- 📋 **v1.2 Product Completeness** — Phases 21+ (release 1.2; Phase 21 Cleaner Entity Extraction, Phase 22 Connector Framework, Phase 23 Parallel Graph Builds, more proposed)
- 🚧 **Delivered outside numbered phases** — OSS launch, organizations, billing, hybrid search, AI relationship extraction (see below)

---

## Phases

<details>
<summary>✅ v1.0 MVP (Phases 1-7) — SHIPPED 2026-03-04</summary>

- [x] Phase 01: Foundation & Infrastructure (1/1 plans)
- [x] Phase 02: Document Parsing (1/1 plans)
- [x] Phase 03: Chunking & Embedding (1/1 plans)
- [x] Phase 04: Search & Document Management (1/1 plans)
- [x] Phase 05: Auth & Multi-Tenancy (1/1 plans)
- [x] Phase 06: Reliability & Observability (2/2 plans)
- [x] Phase 07: Tech Debt Cleanup (1/1 plans)

Full detail: [milestones/v1.0-ROADMAP.md](milestones/v1.0-ROADMAP.md)

</details>

<details>
<summary>✅ v1.0.1 Graph RAG Extension (Phases 8-15) — SHIPPED 2026-04-17</summary>

**Build phases (feature):**
- [x] Phase 08: Graph Data Models (2/2 plans)
- [x] Phase 09: Entity Extraction (1/1 plans)
- [x] Phase 10: Graph Builder Worker (1/1 plans)
- [x] Phase 11: Community Detection (2/2 plans)

**Gap closure phases (audit-driven):**
- [x] Phase 12: Restore Graph RAG Traceability (4/4 plans) — REQUIREMENTS/PROJECT/MILESTONES/SUMMARY docs
- [x] Phase 13: Wire Graph Data Lifecycle Cleanup (1/1 plans) — closed FLOW-04/FLOW-06
- [x] Phase 14: Surface Graph Status via Document API (1/1 plans) — closed INT-02
- [x] Phase 15: Graph RAG Code Quality & Hardening (1/1 plans) — closed INT-01, EE-08, COMM-01..04

Full detail: [milestones/v1.0.1-ROADMAP.md](milestones/v1.0.1-ROADMAP.md)

</details>

### v1.1 Graph Frontend (Phases 16-20)

- [x] **Phase 16: Graph Frontend APIs** - New backend endpoints for entity list/filter/search/detail, community list/detail, and graph-aware search
 (completed 2026-04-17)
- [x] **Phase 17: Document Graph Status** - Surface per-document graph build metadata (status badge, entity/relationship counts, last-built timestamp) in document list and detail views, with per-document rebuild (#30, completed 2026-12-17)
- [x] **Phase 18: Entity Explorer** - New /entities page with paginated table, type filter, name search, and entity detail panel (#32, completed 2026-12-17)
- [x] **Phase 19: Community Browser** - New /communities page with hierarchical view, community detail panel, and rebuild action (#36, completed 2026-12-18)
- [x] **Phase 20: Graph-Aware Search** - Extend search page with community context toggle that surfaces top matching communities above chunk results (#38, completed 2026-12-18)

### v1.2 Product Completeness (Phases 21+) — release 1.2, not started

Driven by the 2026-06-30 market/product evaluation (Outline → DocIngest → "Market & Product Evaluation"). GTM decision: **open-core (Apache-2.0) + paid cloud**. Priority-ordered gap closure toward a launchable OSS product.

- [ ] **Phase 21: Cleaner Entity Extraction** - Stop table cells, markdown leftovers and record IDs from becoming entities, so community titles and community search matches are meaningful (found while testing Phase 20)
- [ ] **Phase 22: Connector Framework** - Pluggable source connectors (S3, Web Crawl, Google Drive) feeding the existing ingest pipeline with incremental sync + deletion propagation — see [22-connector-framework/22-CONTEXT.md](phases/22-connector-framework/22-CONTEXT.md) (renumbered from Phase 21)
- [ ] **Phase 23: Parallel Graph Builds for Large Documents** - Split one large document's graph build across several graph workers and merge the results, after per-stage timing and cheaper single-job speedups — see [23-parallel-graph-builds/23-CONTEXT.md](phases/23-parallel-graph-builds/23-CONTEXT.md)
- [ ] _Proposed:_ Sub-5-min quickstart (slim/CPU image) · OCR / scanned PDFs · retrieval eval harness + published benchmark · LangChain/LlamaIndex retriever adapter + Python/TS SDK

### Delivered outside numbered phases

Work shipped directly through PRs, without a GSD phase.

- [x] **OSS launch readiness** - CI, cross-encoder reranker, Helm chart, image publishing, docs site, benchmark harness, MCP server + CLI + Python client, opt-in telemetry (#7-#17, merged 2026-07-04)
- [x] **Stage 1: Organizations & self-serve auth** - Org/membership model, signup, org-aware JWTs, org-scoped API keys + scopes, org management endpoints (#18-#21, merged 2026-07-04)
- [x] **Stage 2: Metering & billing** - Usage metering, plans, quota enforcement, Stripe Checkout/portal/webhooks, billing dashboard (#22-#26, merged 2026-07-04)
- [x] **Hybrid search (BM25 + vector)** - Proposed in [docs/new-features.md](../docs/new-features.md)
  - [x] Sparse vector ingest + reindex script (#27, merged 2026-12-15)
  - [x] `search_mode` API, RRF fusion, client/CLI/MCP support (#28, merged 2026-12-15)
  - [x] Web UI mode selector + `GET /v1/search/config` (#29, merged 2026-12-17)
- [x] **Web UI fixes from local testing** - Report a rejected API key instead of "No documents found", make Test Connection check the key, show remaining timestamps in local time (#31, merged 2026-12-17)
- [x] **AI relationship extraction** - spaCy's verb-based relationships found 5 links in 300 passages. Adds same-sentence co-occurrence links as the default, and an optional AI model on any OpenAI-compatible server (vLLM, Ollama, OpenRouter) chosen on a new admin Graph Settings page with a model list loaded from the server (#33, merged 2026-12-17)
- [x] **Retry with backoff for AI relationship extraction** - Retry rate-limited (429) and temporary server errors with backoff, honoring `Retry-After`, so hosted providers such as OpenRouter work at scale instead of passages silently falling back to co-occurrence links (#34, merged 2026-12-18)
- [x] **Rebuild all graphs from the web UI** - A "Rebuild all graphs" button on the Documents page re-queues the graph build for every complete document, e.g. after changing the relationship model. Waiting documents show as "queued" so a long queue isn't mistaken for a stalled build (#35, merged 2026-12-18)
- [x] **Release 1.1.0** - Version 1.1.0 in the package, API, Helm chart and web UI sidebar (from package metadata, also in `GET /v1/config`); CHANGELOG and docs-site release notes; README "What's new in 1.1"; docs and chart links moved to the Maetek-Technologies repo and Pages site (#39, tag `v1.1.0` and GitHub release published 2026-12-18; GHCR images public)

Cloud/enterprise tier (metering, SSO/SAML, audit logs, SOC2, HA/K8s) is tracked separately as the paid layer, not part of the OSS core.

**Relicensed to Apache-2.0** (2026-06-30): `LICENSE` + `NOTICE` added; `pyproject.toml` and `README.md` updated. Copyright © Maetek Technologies.

---

## Phase Details

### Phase 16: Graph Frontend APIs
**Goal**: Backend exposes the query endpoints the frontend graph UI needs — entity list/filter/search/detail, community list/detail, and community-aware search — so frontend phases 17-20 can be built against live APIs
**Depends on**: Phase 15 (graph data in MongoDB from v1.0.1)
**Requirements**: ENT-05, COMM-UI-05, SEARCH-G-03
**Success Criteria** (what must be TRUE):
  1. `GET /v1/graph/entities` returns a paginated list filterable by entity_type and searchable by name (substring)
  2. `GET /v1/graph/entities/{id}` returns entity detail including linked document IDs
  3. `GET /v1/graph/communities` returns a paginated list of communities with resolution_level, entity_count, and summary
  4. `GET /v1/graph/communities/{id}` returns community detail with full summary and member entity list
  5. `POST /v1/graph/search` returns top-k communities by embedding similarity to a query string
**Plans:** 1/1 plans complete
Plans:
- [x] 16-01-PLAN.md — DB helpers + 5 route handlers + Pydantic models + 14+ tests
**UI hint**: no

### Phase 17: Document Graph Status
**Goal**: Users can see at a glance whether graph extraction has run for each document, including entity and relationship counts, without leaving the document list or detail page
**Depends on**: Nothing (backend graph_status field already in DocumentResponse since Phase 14)
**Requirements**: DOC-GRAPH-01, DOC-GRAPH-02, DOC-GRAPH-03, DOC-GRAPH-04
**Success Criteria** (what must be TRUE):
  1. Document list table shows a graph status badge (e.g., built / pending / failed) for each document row
  2. Document list table shows entity count and relationship count in compact columns beside the status badge
  3. Document detail page shows a graph build section with status, entity count, relationship count, and last-built timestamp (and error message if failed)
  4. When GRAPH_RAG_ENABLED is false on the backend (`GET /v1/config` returns `graph_rag_enabled: false`), graph columns and sections are hidden — no broken UI
  5. A graph rebuild can be started from a document's row in the list as well as from its detail page (added 2026-12-17 after user testing)
**Plans:** 2/2 plans complete (#30, merged 2026-12-17)
Plans:
- [x] 17-01-PLAN.md — `GET /v1/config` + per-document graph rebuild endpoint
- [x] 17-02-PLAN.md — Graph column, document detail page, rebuild button (detail page and list row), polling
**UI hint**: yes

### Phase 18: Entity Explorer
**Goal**: Users can browse, filter, and search all entities extracted across their tenant, and drill into any entity to see which documents mention it
**Depends on**: Phase 16
**Requirements**: ENT-01, ENT-02, ENT-03, ENT-04
**Success Criteria** (what must be TRUE):
  1. Navigating to `/entities` shows a paginated table of entities with name, type, document count, and passage count columns, most widely mentioned first with dates hidden by default
  2. User can filter the entity table by entity type using a dropdown that lists all EntityType enum values
  3. User can search entities by name (substring) using a text input; results update server-side as the user types
  4. Clicking an entity opens a detail view listing the documents that mention it, with each document name linking back to `/documents/{id}`
**Plans:** 1/1 plan complete (#32)
Plans:
- [x] 18-01-PLAN.md — Entity list and detail API changes, `/entities` and `/entities/:id` pages
**UI hint**: yes

### Phase 19: Community Browser
**Goal**: Users can explore detected communities at multiple resolution levels, read their summaries, inspect member entities, and trigger a full tenant-wide community rebuild from the UI
**Depends on**: Phase 16
**Requirements**: COMM-UI-01, COMM-UI-02, COMM-UI-03, COMM-UI-04
**Success Criteria** (what must be TRUE):
  1. Navigating to `/communities` shows a paginated table of communities with title, resolution level, entity count, and a truncated summary preview
  2. User can expand a parent community row to reveal child communities at finer resolution levels (hierarchical nesting)
  3. Clicking a community opens a detail panel showing the full summary, resolution level, and a list of member entities with links to their entity detail
  4. A "Rebuild communities" button triggers `POST /v1/graph/communities/rebuild`; the UI shows a loading state during the request and a success toast with rebuild stats when complete; the last-rebuild timestamp is displayed
**Plans:** 4/4 plans complete (#36)
Plans:
- [x] 19-01-PLAN.md — Clean community titles and summaries; build-scoped storage so a rebuild replaces the old set
- [x] 19-02-PLAN.md — Background rebuild job, status endpoint, list sort/size filter/children, detail parent and children
- [x] 19-03-PLAN.md — `/communities` and `/communities/:id` pages with the rebuild control
- [x] 19-04-PLAN.md — Docs, roadmap and live check with the user
**UI hint**: yes

### Phase 20: Graph-Aware Search
**Goal**: Users can optionally augment their vector search results with community-level context, seeing which knowledge communities the query best matches before diving into individual chunk results
**Depends on**: Phase 16
**Requirements**: SEARCH-G-01, SEARCH-G-02
**Success Criteria** (what must be TRUE):
  1. The search page has a "Include community context" toggle; when enabled, submitting a query shows a community matches section above the chunk results
  2. Each community match in the results shows: title, truncated summary with an expand control to reveal the full text, resolution level, and linked member entities
  3. When the toggle is off, the search page behaves identically to its pre-v1.1 behavior with no regressions
**Plans:** 3/3 plans complete (#38)
Plans:
- [x] 20-01-PLAN.md — Filtered community search API (top 3, no 2-entity communities, tuned minimum score, no nesting, member previews)
- [x] 20-02-PLAN.md — Search page "Include community context" switch and community matches section
- [x] 20-03-PLAN.md — Docs, roadmap and live check with the user
**UI hint**: yes

### Phase 21: Cleaner Entity Extraction
**Goal**: Only real names become entities, so community titles, community summaries and community matches on the Search page describe actual topics
**Depends on**: Phase 20 (release 1.1)
**Requirements**: TBD (defined at discuss-phase)
**Background** (seen while testing Phase 20 on the local library, 2026-12-18):
  - Table cells become entities and titles, e.g. "Harness Complexity        | Minimal"
  - Markdown leftovers stay in names, e.g. "The Energy Reckoning**", "Chapter 27:"
  - Record and invoice IDs become entities, e.g. "INV-2026-009", "ep_2026_03_30_7f3a", "fact_88231"; such communities can still score above `GRAPH_SEARCH_MIN_SCORE` (0.61), e.g. for "retrieval augmented generation"
  - Author initials and citation fragments, e.g. "J., D., Wang"
**Success Criteria** (what must be TRUE):
  1. Entities extracted from tables, markdown formatting and ID-like tokens are dropped or cleaned before they are stored
  2. After rebuilding graphs and communities, no community title contains a table separator (`|`), markdown symbols (`**`, `#`) or an ID-like token
  3. Community search for the Phase 20 test queries returns topic communities rather than ID or table-fragment communities
  4. Existing entities can be cleaned by rebuilding graphs (no manual database work)
**Plans:** TBD

### Phase 22: Connector Framework
**Goal**: Pluggable source connectors (S3, Web Crawl, Google Drive) feed the existing ingest pipeline with incremental sync and deletion propagation
**Depends on**: none (independent of Phase 21)
**Requirements**: CONN-01..CONN-15 — see [22-connector-framework/22-CONTEXT.md](phases/22-connector-framework/22-CONTEXT.md)
**Plans:** 8 proposed (22-01..22-08, listed in the context file)

### Phase 23: Parallel Graph Builds for Large Documents
**Goal**: A large document's graph builds faster when more graph workers run, not only many documents at once
**Depends on**: Phase 21 recommended first (both change `workers/graph_builder.py`)
**Requirements**: TBD (defined at discuss-phase) — background, design and draft success criteria in [23-parallel-graph-builds/23-CONTEXT.md](phases/23-parallel-graph-builds/23-CONTEXT.md)
**Background** (from a discussion about scaling the graph worker, 2026-12-18):
  - Each document is one `build_graph` job, so extra graph workers speed up many documents but not one large one
  - Per-chunk analysis (spaCy and AI relationship extraction) doesn't depend on other chunks, so it can be split across workers; entity resolution and upserts need the whole document
**Approach**: (A) per-stage timing, (B) cheaper single-job wins (`nlp.pipe` batching, bulk MongoDB writes, `max_concurrency`), (C) fan-out/fan-in with batch jobs, a staging collection and a finalize job, for large documents only
**Plans:** TBD

---

## Progress

| Phase                                      | Milestone | Plans | Status      | Completed  |
|--------------------------------------------|-----------|-------|-------------|------------|
| 01. Foundation & Infrastructure            | v1.0      | 1/1   | Complete    | 2026-03-03 |
| 02. Document Parsing                       | v1.0      | 1/1   | Complete    | 2026-03-03 |
| 03. Chunking & Embedding                   | v1.0      | 1/1   | Complete    | 2026-03-03 |
| 04. Search & Document Management           | v1.0      | 1/1   | Complete    | 2026-03-03 |
| 05. Auth & Multi-Tenancy                   | v1.0      | 1/1   | Complete    | 2026-03-04 |
| 06. Reliability & Observability            | v1.0      | 2/2   | Complete    | 2026-03-04 |
| 07. Tech Debt Cleanup                      | v1.0      | 1/1   | Complete    | 2026-03-04 |
| 08. Graph Data Models                      | v1.0.1    | 2/2   | Complete    | 2026-04-12 |
| 09. Entity Extraction                      | v1.0.1    | 1/1   | Complete    | 2026-04-12 |
| 10. Graph Builder Worker                   | v1.0.1    | 1/1   | Complete    | 2026-04-12 |
| 11. Community Detection                    | v1.0.1    | 2/2   | Complete    | 2026-04-12 |
| 12. Restore Graph RAG Traceability         | v1.0.1    | 4/4   | Complete    | 2026-04-16 |
| 13. Wire Graph Data Lifecycle Cleanup      | v1.0.1    | 1/1   | Complete    | 2026-04-16 |
| 14. Surface Graph Status via Document API  | v1.0.1    | 1/1   | Complete    | 2026-04-17 |
| 15. Graph RAG Code Quality & Hardening     | v1.0.1    | 1/1   | Complete    | 2026-04-17 |
| 16. Graph Frontend APIs                    | v1.1      | 1/1 | Complete    | 2026-04-17 |
| 17. Document Graph Status                  | v1.1      | 2/2   | Complete    | 2026-12-17 |
| 18. Entity Explorer                        | v1.1      | 1/1   | Complete    | 2026-12-17 |
| 19. Community Browser                      | v1.1      | 4/4   | Complete    | 2026-12-18 |
| 20. Graph-Aware Search                     | v1.1      | 3/3   | Complete    | 2026-12-18 |
| 21. Cleaner Entity Extraction              | v1.2      | 0/TBD | Not started | -          |
| 22. Connector Framework                    | v1.2      | 0/TBD | Not started | -          |
| 23. Parallel Graph Builds                  | v1.2      | 0/TBD | Not started | -          |

| Outside numbered phases                    | PRs       | Status      | Completed  |
|--------------------------------------------|-----------|-------------|------------|
| OSS launch readiness                       | #7-#17    | Complete    | 2026-07-04 |
| Stage 1: Organizations & self-serve auth   | #18-#21   | Complete    | 2026-07-04 |
| Stage 2: Metering & billing                | #22-#26   | Complete    | 2026-07-04 |
| Hybrid search: ingest + API                | #27-#28   | Complete    | 2026-12-15 |
| Hybrid search: web UI                      | #29       | Complete    | 2026-12-17 |
| AI relationship extraction                 | #33       | Complete    | 2026-12-17 |
| Retry with backoff (AI relationships)      | #34       | Complete    | 2026-12-18 |
| Rebuild all graphs from the web UI         | #35       | Complete    | 2026-12-18 |
| Release 1.1.0                              | #39       | Complete    | 2026-12-18 |
