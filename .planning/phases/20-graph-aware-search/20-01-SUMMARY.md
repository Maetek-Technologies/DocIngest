---
phase: 20-graph-aware-search
plan: 01
subsystem: api
tags: [graph-rag, communities, search, fastapi, mongodb]
requires:
  - phase: 19-community-browser
    provides: active build filter, community storage
provides:
  - "POST /v1/graph/search filter_matches / member_limit / min_score request fields"
  - "CommunityMatch.entity_count and members; GraphSearchResponse.total_communities"
  - "GRAPH_SEARCH_MIN_SCORE setting (default 0.61)"
  - "search_community_matches store function (size, score, transitive de-nesting)"
affects: [20-02 search page community context]
tech-stack:
  added: []
  patterns: ["shared scoring helper behind old and new search functions", "one batched entity lookup for all matched communities"]
key-files:
  modified:
    - src/docingest/db/graph_store.py
    - src/docingest/api/routes/graph.py
    - src/docingest/config.py
    - src/docingest/client.py
    - .env.example
    - tests/test_graph_search_context.py
    - tests/test_client.py
decisions:
  - "Default GRAPH_SEARCH_MIN_SCORE = 0.61 (see Threshold tuning)"
  - "De-nesting is transitive (any ancestor or descendant of a kept community is skipped)"
  - "Defaults unchanged: without the new fields the endpoint behaves as before"
metrics:
  completed: 2026-12-18
---

# Phase 20 Plan 01: Filtered community search Summary

`POST /v1/graph/search` can now return final Search-page matches in one request: top N, 2-entity communities dropped, weak matches dropped (`GRAPH_SEARCH_MIN_SCORE=0.61`), nesting removed, up to `member_limit` member previews, and a `total_communities` count that separates "not built yet" (0) from "nothing matched".

## Commits
- c280257 feat(20-01): add search_community_matches with size, score and nesting filters
- 1f043de feat(20-01): filtered community search with member previews on POST /v1/graph/search

## Threshold tuning

Run against tenant-001: 2,032 active-build communities with an embedding, 827 with at least 3 entities. Scores are cosine similarity over communities with >= 3 entities (rank 1 / 3 / 10, median over all 827).

| Query | Type | r1 | r3 | r10 | median |
|---|---|---|---|---|---|
| multi-agent frameworks | relevant | 0.818 | 0.800 | 0.759 | 0.612 |
| constitutional AI | relevant | 0.758 | 0.720 | 0.684 | 0.597 |
| retrieval augmented generation | relevant | 0.806 | 0.784 | 0.747 | 0.537 |
| large language model evaluation | relevant | 0.735 | 0.722 | 0.708 | 0.569 |
| prompt engineering techniques | relevant | 0.713 | 0.692 | 0.674 | 0.572 |
| Microsoft AutoGen agents | relevant | 0.751 | 0.751 | 0.708 | 0.585 |
| Stanford AI research | relevant | 0.778 | 0.769 | 0.736 | 0.635 |
| chocolate cake recipe | irrelevant | 0.536 | 0.536 | 0.490 | 0.390 |
| football world cup results | irrelevant | 0.601 | 0.596 | 0.538 | 0.438 |
| how to fix a flat bicycle tire | irrelevant | 0.538 | 0.521 | 0.491 | 0.406 |
| income tax filing deadline | irrelevant | 0.598 | 0.565 | 0.540 | 0.457 |

Kept titles (top after de-nesting), examples: "multi-agent frameworks" -> "Harness Complexity | Minimal, Micro-Agent, Model Optimization" (0.818), "Distributed AI, AI, Data Aggregator" (0.803), "Maximum, Control, Framework | Control" (0.783). "constitutional AI" -> "Constitutional AI, Yao et al., AutoGen..." (0.758). "retrieval augmented generation" -> "H. Larochelle, R. Hadsell, Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks" (0.784, second). "Stanford AI research" -> "Geoffrey Hinton, ImageNet, Ilya Sutskever" (0.769). Irrelevant queries' best hits were unrelated (e.g. "Super Bowl, Super Bowl LVII, the Kansas City Chiefs" 0.596 for football).

**Chosen: 0.61.** The highest rank-1 score among irrelevant queries is 0.601; the lowest value above it, rounded to 0.01, is 0.61. All 7 relevant queries have a rank-1 above 0.71, so every one keeps matches (the lowest is "prompt engineering techniques" at 0.713). The margin is thin (0.601 vs 0.61): the distributions separate cleanly at rank 1 but community titles are entity lists, so some relevant-query matches are loosely related (for example "Chevy, Tahoe, Watsonville Chevrolet" ranks fourth for "multi-agent frameworks" at 0.769). Bge-small cosine scores are compressed (median around 0.6), so a threshold above 0.61 would start dropping genuinely relevant matches. Override per request with `min_score`, or via the env var.

## Deviations from Plan
- Test `test_route_members_preview`: the tie case adds one entity, so the community lists 11 real entities plus one foreign-tenant id, giving `entity_count == 12` (the plan text said 11). Assertions otherwise as specified.
- Test file was committed in two steps (store tests with Task 2, route tests with Task 3) so each commit is green.
- `GRAPH_SEARCH_MIN_ENTITIES` comment moved to its own line to satisfy ruff E501.

## Verification
- `ruff check src tests` clean; `import docingest.api.app` works.
- Plan tests pass: 14 (search context), 14 (graph api), 15 (graph store), 7 (community builds), 11 (client). Occasional Mongo AutoReconnect setup errors appear in different tests on different runs (known local flake, unrelated to this change); each file passes when rerun.
- `tests/test_graph_api.py`, `tests/test_graph_store.py`, `tests/test_community_builds.py` unchanged.

## Known Stubs
None.

## Self-Check: PASSED
