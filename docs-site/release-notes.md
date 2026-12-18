# Release notes

!!! info "Checking your version"
    The running version is shown at the bottom of the web UI sidebar and in `GET /v1/config` (`version`).

All notable changes to DocIngest. Versions follow [Semantic Versioning](https://semver.org/).

## [1.1.0] — 2026-12-18

DocIngest 1.1 brings the knowledge graph into the web UI. You can browse entities and communities, see which communities match a search, rebuild graphs without the command line, and let an AI model extract the relationships. It also adds hybrid search, organizations with self-serve signup, usage metering and billing, an MCP server and CLI, and published container images.

### Search
- **Hybrid search.** `POST /v1/search` takes `search_mode`: `vector` (default), `bm25` or `hybrid`. Hybrid fuses dense and BM25 results with weighted Reciprocal Rank Fusion; tune it with `hybrid_alpha`. This needs `HYBRID_SEARCH_ENABLED=true`. The web UI has a search-mode selector. (#27, #28, #29)
- **Local cross-encoder reranking** (`ms-marco-MiniLM`) replaces the reranker stub. (#8)
- **Community context on the Search page.** An "Include community context" switch shows up to 3 matching communities above the passage results. Each shows its title, level (Broad / Medium / Fine), entity count, score, an expandable summary and its top members. `POST /v1/graph/search` gains `filter_matches`, `member_limit` and `min_score`, and returns `members`, `entity_count` and `total_communities`. The cutoff is `GRAPH_SEARCH_MIN_SCORE` (default 0.61). (#38)

### Knowledge graph
- **Graph status on documents.** Each document shows its graph status, entity and relationship counts, and a detail page. You can rebuild one document's graph, or every graph with **Rebuild all graphs** on the Documents page. (#30, #35)
- **Entity explorer.** `/entities` lists entities with type filter, name search, document and passage counts, and an entity detail page with its relationships and documents. (#32)
- **AI relationship extraction.** On **Admin → Graph Settings**, point extraction at any OpenAI-compatible server (vLLM, Ollama, OpenRouter, …) and pick a model from its list. Answers are validated against the passage, and rate limits and server errors are retried with backoff. Without a model, co-occurrence and subject-verb-object extraction are used as before. (#33, #34)
- **Community browser.** `/communities` shows communities as a Broad → Medium → Fine tree, largest first, with 2-entity communities hidden by default. Each community has its own page with summary, members and parent and child communities. Community titles and summaries are cleaner. (#36)
- **Community rebuilds run in the background.** `POST /v1/graph/communities/rebuild` now returns `202` and runs on the graph worker, one rebuild per tenant at a time (`409` while one runs). `GET /v1/graph/communities/rebuild/status` reports progress, the last rebuild and how many documents changed since. Each rebuild replaces the previous set instead of adding to it. (#36)

### Organizations, accounts and billing
- **Organizations** with OWNER / ADMIN / MEMBER roles, self-serve signup (`SIGNUP_ENABLED`) and org-aware JWTs. (#18, #19, #21)
- **Org-scoped API keys with scopes** (`read`, `ingest`, `admin`). (#20)
- **Usage metering, plans and quotas**, and Stripe Checkout, customer portal and webhooks (`STRIPE_ENABLED`), with a usage and billing dashboard. (#22–#26)

### Integrations and operations
- **MCP server and `docingest` CLI** built on a shared API client. (#15)
- **Opt-in anonymous telemetry**, off by default. (#16)
- **Helm chart** for Kubernetes, and **container images** published to GHCR when a version tag is pushed. (#9, #11)
- **Documentation site** at https://maetek-technologies.github.io/DocIngest/ with a published OpenAPI reference, plus benchmarks and a comparison with a reproducible harness. (#13, #14)
- **The version is shown everywhere.** It now comes from the package metadata and appears in the web UI sidebar, `GET /v1/config` (`version`) and the OpenAPI spec.

### Fixes
- The web UI reports rejected API keys clearly and shows timestamps in local time. (#31)
- `GET /v1/documents/stats` is no longer captured by the `/documents/{doc_id}` route. (#5)

### Upgrade notes
- **Community rebuild API:** `POST /v1/graph/communities/rebuild` returns `202` straight away instead of the finished stats. Poll `GET /v1/graph/communities/rebuild/status` for the result.
- **Rebuild communities once after upgrading.** Communities built by 1.0 stay readable, but titles and summaries improve only after a rebuild. The first rebuild in a new graph-worker container downloads the FastEmbed model, so it needs network access.
- **Hybrid search on existing data:** collections created before `HYBRID_SEARCH_ENABLED=true` are dense-only. Rebuild them with `scripts/reindex_hybrid.py` (stop the chunker workers first).
- **New settings** (all optional): `HYBRID_SEARCH_ENABLED`, `HYBRID_ALPHA`, `HYBRID_RRF_K`, `GRAPH_JOB_TIMEOUT_SECONDS` (default 4 h), `GRAPH_SEARCH_MIN_SCORE`, `SIGNUP_ENABLED`, `STRIPE_*`, `TELEMETRY_*`. See `.env.example`.

## [0.1.0] — 2026-07-03

First public release: the multi-tenant ingestion pipeline (Docling conversion, two-pass chunking, FastEmbed embeddings, Qdrant search), API key auth with rate limiting, the React web UI, Graph RAG (spaCy entities and relationships, Leiden communities), structured logging and Docker Compose deployment.

[1.1.0]: https://github.com/Maetek-Technologies/DocIngest/compare/v0.1.0...v1.1.0
[0.1.0]: https://github.com/Maetek-Technologies/DocIngest/releases/tag/v0.1.0
