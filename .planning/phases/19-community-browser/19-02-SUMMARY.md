---
phase: 19-community-browser
plan: 02
subsystem: graph
tags: [communities, arq, rebuild, api, mongodb]
requires: [19-01]
provides:
  - rebuild_communities ARQ job on the graph worker with a per-tenant status record (D-07, D-09)
  - POST /v1/graph/communities/rebuild returns 202; GET .../rebuild/status (D-08, D-09)
  - Community list sort/min_entities/parent_id/child_count and detail parent/children refs (D-01..D-03, D-12, D-15, D-17)
affects: [19-03]
key-files:
  created:
    - src/docingest/db/community_rebuilds.py
    - tests/test_community_rebuild_job.py
    - tests/test_community_rebuild_api.py
  modified:
    - src/docingest/workers/graph_builder.py
    - src/docingest/api/routes/graph.py
    - src/docingest/db/graph_store.py
    - tests/test_graph_api.py
decisions:
  - "One rebuild per tenant is enforced by an upsert on community_rebuilds (_id = tenant_id) with a claimable filter; a DuplicateKeyError means one is in progress"
  - "List size is computed from $size of entity_ids, so communities without entity_count sort and filter like new ones"
  - "Job failures are recorded on the status record and not raised, so ARQ does not retry"
metrics:
  tasks: 2
  completed: 2026-12-18
---

# Phase 19 Plan 02: Background rebuild and community API Summary

Community rebuilds now run as a background job on the graph worker with one per tenant, a pollable status, and a list/detail API that sorts, filters and links communities on the server.

## What was done

- Task 1 (c56be4a): `db/community_rebuilds.py` (claim, start, finish, fail, effective status, last-rebuilt fallback, changed-document count) and the `rebuild_communities` job registered in `WorkerSettings.functions`. 17 tests against real MongoDB.
- Task 2 (6a45b9f): the POST route returns 202 and enqueues on `arq:queue:graph` (409 when one is queued or running, 503 and a failed record when Redis refuses). New `GET /communities/rebuild/status` (registered before `/{community_id}`). `list_communities` uses an aggregation with `summary_embedding` dropped, `$size`-based `entity_count`/`child_count`, `min_entities` and `parent_id`. Detail returns `parent` and `children` refs and tenant-scoped members fetched in one query. Added `get_community_refs` and `get_entities_by_ids`. 15 new route tests.

## Verification

The plan's test set (rebuild api and job, graph api/store, community builds/detection, entity explorer, documents graph rebuild) gave 148 passed. One entity-explorer test hit a transient Mongo AutoReconnect and passed on rerun. `ruff check src tests` is clean. `import docingest.api.app` works and the worker lists `['build_graph', 'rebuild_communities']`.

## Deviations from Plan

**1. [Rule 3 - Blocking] Existing tests call the list handler directly**
- **Issue:** New `Query(...)` defaults on `list_communities_route` are not resolved when tests call the handler directly, giving a `TypeError`.
- **Fix:** `tests/test_graph_api.py` passes explicit `sort`, `min_entities` and `parent_id` through a `_LIST_DEFAULTS` dict (allowed by the plan).
- **Commit:** 6a45b9f

## Notes

- The summary embedding in `build_communities` now runs in the graph worker. The graph-worker image does not pre-download the FastEmbed model, so the first rebuild in a fresh container downloads it (needs network access). No Dockerfile change was made, as the plan states.
- Frontend contract check: `frontend/src/api/types.ts` and `communities.ts` match the response shapes (`CommunitySummary.child_count`, `CommunityRef`, `CommunityDetail.parent/children`, `CommunityRebuildStatus`, `CommunityRebuildQueued`, query params `sort`, `min_entities`, `parent_id`). No mismatches found.

## Known Stubs

None.

## Self-Check: PASSED
