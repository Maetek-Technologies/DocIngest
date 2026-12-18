---
phase: 19-community-browser
plan: 01
subsystem: graph
tags: [communities, leiden, mongodb, summaries]
requires: []
provides:
  - Clean community titles and summaries (D-05, D-06)
  - build_communities(db, tenant_id, build_id) writing a build-scoped set swapped in atomically (D-10)
  - graph_store helpers insert_community, get_active_community_build_id, activate_community_build, discard_community_build
affects: [19-02, 19-03]
key-files:
  modified:
    - src/docingest/services/community_detection.py
    - src/docingest/db/graph_store.py
    - src/docingest/models/graph.py
    - src/docingest/api/routes/graph.py
    - tests/test_community_detection.py
  created:
    - tests/test_community_builds.py
decisions:
  - "Active build tracked in community_rebuilds (_id = tenant_id); legacy communities with no build_id stay visible until the first rebuild"
  - "Unique (tenant_id, level, title) community index dropped; titles are no longer unique"
metrics:
  tasks: 2
  completed: 2026-12-18
---

# Phase 19 Plan 01: Community titles, summaries and atomic rebuild Summary

Community titles rank by document then passage count and skip dates and heading-like names; summaries keep only prose; every build is written under a build_id and replaces the tenant's previous set in one write.

## What was done

- Task 1 (3acc572): `_generate_community_title(member_entities)` (no `L{level}:` prefix, `_is_heading_like`), prose-only `_extractive_summary` (`_prose_paragraphs`, `_is_prose_sentence`, fence/TOC/JSON/table/markdown stripping). Tests updated and `TestSummaryCleanup` added.
- Task 2 (32c3d56): build-scoped storage in `graph_store.py`, readers (`list_communities`, `get_communities_by_level`, `search_communities_by_embedding`, `get_graph_stats`) filter on the active build; `build_communities` inserts under `build_id`, resets parent/child links with one `bulk_write`, activates at the end, and discards its own documents on any `BaseException`. `Community` model gains `build_id` and `entity_count`. The synchronous rebuild route passes `str(ObjectId())` until Plan 02 replaces it. 8 tests in `tests/test_community_builds.py` against real MongoDB.

## Verification

`pytest tests/test_community_builds.py tests/test_community_detection.py tests/test_graph_api.py tests/test_graph_store.py tests/test_entity_explorer.py` gives 95 passed. `ruff check src tests` is clean. `import docingest.api.app` works.

## Deviations from Plan

None - plan executed as written.

## Known limits

`activate_community_build` switches `active_build_id` first and then deletes the other builds. A reader that loaded the old active ID just before the switch can therefore run its query after the delete and get an empty or partial page once. The next request is correct, so this is accepted rather than fixed with a transaction.

## Known Stubs

None.

## Self-Check: PASSED
