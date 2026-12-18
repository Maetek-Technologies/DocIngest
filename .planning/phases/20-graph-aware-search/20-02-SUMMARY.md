---
phase: 20-graph-aware-search
plan: 02
subsystem: ui
tags: [react, chakra-ui, tanstack-query, graph-rag, search]

requires:
  - phase: 19-community-browser
    provides: community pages, levelName, entity links
  - phase: 20-graph-aware-search (plan 01)
    provides: POST /v1/graph/search contract (filter_matches, member_limit, total_communities)
provides:
  - "Include community context" switch on the Search page, persisted in localStorage
  - Community matches section above passage results (skeleton, notes, cards)
affects: [20-03 live verification]

tech-stack:
  added: []
  patterns:
    - "useStoredFlag: localStorage-backed boolean hook"
    - "Independent parallel mutations for passage and community search"

key-files:
  created:
    - frontend/src/components/search/CommunityMatches.tsx
    - frontend/src/hooks/useStoredFlag.ts
  modified:
    - frontend/src/api/types.ts
    - frontend/src/api/communities.ts
    - frontend/src/hooks/useCommunities.ts
    - frontend/src/utils/communities.ts
    - frontend/src/components/search/SearchForm.tsx
    - frontend/src/pages/SearchPage.tsx

key-decisions:
  - "Community search is a separate mutation so passages render immediately and community failures never affect them"
  - "Switch only rendered when graph features are on; no community request otherwise"

requirements-completed: [SEARCH-G-01, SEARCH-G-02]

duration: 10min
completed: 2026-12-18
---

# Phase 20 Plan 02: Search Page Community Context UI Summary

Search page gains an "Include community context" switch (off by default, remembered in localStorage) that fires one parallel `POST /v1/graph/search` and renders up to 3 community cards above the passage results.

## Tasks

| Task | Commit |
| ---- | ------ |
| 1. Types, API call, hooks, constants | e08dbe2 |
| 2. CommunityMatches component | 79cc5a5 |
| 3. Switch on form, parallel search on page | 77d5f3e |

`npm run build` passes (tsc strict + Vite) after each task.

## Deviations from Plan

None - plan executed exactly as written. The plan's `git switch` step was skipped because the branch was already checked out (parallel execution with 20-01).

## Known Stubs

None.

## Issues Encountered

None. Live behaviour against the real backend is left to Plan 03.

## Self-Check: PASSED
