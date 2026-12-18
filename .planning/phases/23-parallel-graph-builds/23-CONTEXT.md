# Phase 23 — Parallel Graph Builds for Large Documents

**Milestone:** v1.2 (Product Completeness)
**Status:** 📋 Specced, not yet planned
**Added:** 2026-12-18, from a discussion about scaling the graph worker
**Depends on:** Phase 21 (Cleaner Entity Extraction) is recommended first. Both change `workers/graph_builder.py` and the per-chunk analysis, and Phase 21 changes what Stage 4 produces. Not otherwise blocked.

---

## Why this phase

Adding graph-worker instances (`docker compose up --scale graph-worker=N`, Helm `graphWorker.replicaCount`) speeds up graph building for **many documents**, because every document is a separate `build_graph` ARQ job on `arq:queue:graph`. It does **not** speed up **one large document**: its whole build is a single job, and the chunks are analysed one after another inside it.

Scaling out is already safe:
- Entity and relationship upserts dedupe on unique compound indexes (`db/graph_store.py` `upsert_entity` / `upsert_relationship`), and MongoDB 7 retries the duplicate-key race when two upserts create the same key at once.
- Each document build is claimed atomically (`_queue_graph_build` in `api/routes/documents.py`), and community rebuilds are limited to one per tenant.

A second reason to use instances rather than a higher `max_jobs`: `analyze_chunk_async` (`services/entity_extraction.py:225`) runs spaCy through `run_in_executor` on the default thread pool. spaCy mostly holds the GIL, so the 4 jobs in one worker process share roughly one core for NER. Separate worker processes really do run in parallel.

## How the build works today (`workers/graph_builder.py::build_graph`)

1. Validate the document is `COMPLETE`; set `graph_status: building`.
2. Fetch every chunk from Qdrant (`db/qdrant.py::get_doc_chunks`).
3. Clear old graph data on a rebuild (`delete_doc_graph_data`, with the chunk IDs).
4. **Per chunk, one after another:** `analyze_chunk_async` → entities, SVO relationships and co-occurrence links. Then `collect_relationships` sends passages with 2 or more non-date entity names to the AI model (if configured) through `extract_many`, at most `max_concurrency` at once (default 4, set on the Graph Settings page, `services/relationship_llm.py:81`). **The AI model only gets that chunk's own text and entity names**, so Stage 4 has no dependency between chunks.
5. Document-wide: `find_entities_by_names` once, then for each unique `(name, type)` run `resolve_entity` (fuzzy match against existing entities) and **one `await upsert_entity` per entity**. This builds `entity_lookup` (lowercase name → id).
6. **One `await upsert_relationship` per relationship**, mapping names through `entity_lookup`.
7. Set `graph_status: complete` with counts and `graph_built_at`, and log `graph_build_complete` (only total `elapsed_ms`, no per-stage timing).

Each stage sets `error_type` / `error_stage` on failure (project convention, keep it). While the AI model runs, `_heartbeat` touches `updated_at` every 60 s so the 30-minute stall check (`GRAPH_BUILD_STALE_AFTER`, `api/routes/documents.py:132`, mirrored in `frontend/src/utils/graph.ts`) doesn't fire.

## Approach: measure, then cheap wins, then fan-out

### Step A: Per-stage timing (do first)
Add per-stage durations (fetch, NER, relationship extraction, entity upsert, relationship upsert) to the `graph_build_complete` event and log line. Run one large document with and without an AI model to see which stage dominates. That decides how much of B and C is worth doing.

### Step B: Cheaper wins inside one job
- **AI extraction is the bottleneck:** `max_concurrency` can already be raised on the Graph Settings page. Document this, and check how far the model server can go.
- **spaCy:** batch chunks through `nlp.pipe` (and/or a small process pool) instead of one `analyze_chunk` call per chunk, so one job uses several cores. Each process loads `en_core_web_lg` (several hundred MB), so watch memory. Keep the lazy `_model` + `threading.Lock` singleton pattern.
- **MongoDB round-trips:** Stages 5–6 make one request per entity and per relationship. Replace them with `bulk_write` of `UpdateOne(..., upsert=True)`, keeping the same filters and update documents as `upsert_entity` / `upsert_relationship` (CLAUDE.md says not to bypass those helpers, so add bulk variants in `db/graph_store.py` rather than inlining writes). Entity IDs for `entity_lookup` then come from `upserted_ids` plus one `find` for the existing ones.

### Step C: Fan-out / fan-in across graph workers (large documents only)
ARQ has no built-in "group then callback" (chord), so use a counter on the document.

1. **Coordinator (`build_graph`)**: Stages 1–3 as now. If the chunk count is at or below a threshold (new setting, e.g. `GRAPH_PARALLEL_MIN_CHUNKS`), run the current single-job path. Otherwise split the chunk IDs into batches (`GRAPH_BATCH_SIZE`, e.g. 50), generate a `build_token`, store `graph_build: {token, batches_total, batches_done: []}` on the document, and enqueue one `graph_batch(doc_id, tenant_id, build_token, batch_index, chunk_ids)` job per batch on `arq:queue:graph`.
2. **`graph_batch`**: fetch its chunks, run Stage 4, and save the results to a staging collection `graph_build_parts`, keyed `(tenant_id, doc_id, build_token, batch_index)`, with an upsert so a retry overwrites. Then `$addToSet` its index to `graph_build.batches_done`, only if `graph_build.token == build_token`, and read the result back. The job that brings `batches_done` to `batches_total` enqueues `finalize_graph`. Use a deterministic `_job_id` such as `finalize:{doc_id}:{token}` so two racing batches can't enqueue it twice. Touch `updated_at` so the stall check sees progress.
3. **`finalize_graph`**: load all parts for the token, run Stages 5–6 (bulk writes from Step B), set `graph_status: complete`, delete the parts, and log the event with batch stats.

**Details to handle**
- **Stale tokens**: a rebuild during a running build gets a new token. Old batch and finalize jobs must see the token mismatch and exit without writing. Clean up orphaned parts (in the coordinator, or with a TTL index on `graph_build_parts.created_at`).
- **Failures**: a batch that exhausts its retries (`max_tries = 2`) sets `graph_status: failed` with `error_stage: graph_batch`. Decide whether partly built results are kept or discarded (nothing is written to `entities`/`relationships` before finalize, so discarding is easy).
- **AI model load**: `max_concurrency` applies per job, so 10 batch jobs means up to 40 requests at once. More 429s could make things slower. Add a shared limit (a Redis semaphore keyed per tenant or per model server), or divide the concurrency by the number of running batches.
- **Queue fairness**: one large document fills the graph queue ahead of other documents' builds. Consider capping in-flight batches per document, or a separate queue for batches.
- **Progress in the UI (optional)**: `batches_done / batches_total` could show as "building 7/20" on the Documents page.
- **Indexes**: add the `graph_build_parts` indexes to `ensure_graph_indexes` (created only when `GRAPH_RAG_ENABLED=true`).
- **Registration**: add `graph_batch` and `finalize_graph` to `WorkerSettings.functions` (`graph_builder.py:435`).

## Success criteria (draft, finalize at discuss-phase)
1. Per-stage timings appear in the `graph_build_complete` event and log.
2. A large document (e.g. 500+ chunks) builds measurably faster with 3 graph workers than with 1. Record before and after times in the phase summary.
3. A parallel build produces the same entities and relationships (names, types, doc and chunk links) as a single-job build of the same document.
4. Retrying a batch, a rebuild started during a build, and a failed batch all leave the graph consistent with no stray staged parts.
5. Small documents still use the single-job path, unchanged.
6. CLAUDE.md (ARQ Workers, Graph RAG sections), `.env.example`, Helm values and docs-site describe the new settings and how scaling the graph worker helps.

## Key files
- `src/docingest/workers/graph_builder.py`: `build_graph`, `collect_relationships`, `_heartbeat`, `WorkerSettings`
- `src/docingest/services/entity_extraction.py`: `analyze_chunk(_async)`, `resolve_entity`, spaCy singleton
- `src/docingest/services/relationship_llm.py`: `extract_many`, `max_concurrency`
- `src/docingest/db/graph_store.py`: `upsert_entity`, `upsert_relationship`, `find_entities_by_names`, `delete_doc_graph_data`, `ensure_graph_indexes`
- `src/docingest/db/qdrant.py`: `get_doc_chunks`
- `src/docingest/api/routes/documents.py`: `_queue_graph_build`, `GRAPH_BUILD_STALE_AFTER`
- `frontend/src/utils/graph.ts`: stall limits mirrored in the UI
- `docker-compose.yml` (`graph-worker` replicas: 1), `deploy/helm/docingest/values.yaml` (`graphWorker`)

## Related finding (out of scope, note only)
The Helm `values.yaml` comment says workers scale "via replicaCount/autoscaling", but `templates/workers.yaml` has no autoscaler. Queue-length autoscaling (e.g. KEDA on `arq:queue:*`) would be a separate piece of work.
