---
phase: 19-community-browser
plan: 03
subsystem: frontend
tags: [react, chakra-ui, tanstack-query, graph-rag, communities]
requires:
  - phase: 19-02
    provides: community list/detail/rebuild-status/202-rebuild API contract
provides:
  - /communities hierarchical browser (Broad -> Medium -> Fine)
  - /communities/:id detail page
  - Background rebuild control with status polling
affects: [20-graph-search]
tech-stack:
  added: []
  patterns: [lazy-loaded nested table rows, refetchInterval polling while job active]
key-files:
  created:
    - frontend/src/api/communities.ts
    - frontend/src/hooks/useCommunities.ts
    - frontend/src/utils/communities.ts
    - frontend/src/components/communities/CommunityTree.tsx
    - frontend/src/components/communities/CommunityRebuildPanel.tsx
    - frontend/src/components/communities/CommunityDetails.tsx
    - frontend/src/pages/CommunitiesPage.tsx
    - frontend/src/pages/CommunityDetailPage.tsx
  modified:
    - frontend/src/api/types.ts
    - frontend/src/App.tsx
    - frontend/src/components/layout/Sidebar.tsx
key-decisions:
  - "Level shown by indentation only (D-04); levels named Broad/Medium/Fine, extra levels 'Level N'"
  - "Children fetched on expand via parent_id, recursion gives Medium and Fine"
requirements-completed: [COMM-UI-01, COMM-UI-02, COMM-UI-03, COMM-UI-04]
duration: ~15min
completed: 2026-12-18
---

# Phase 19 Plan 03: Community Browser Frontend Summary

**Communities page with expandable Broad/Medium/Fine hierarchy, per-community detail page, and a polled background rebuild control with staleness hint.**

## Tasks
1. Types, API client, hooks, helpers - 69e9ef4
2. CommunityTree, CommunityRebuildPanel, CommunitiesPage - cf85605
3. CommunityDetails, CommunityDetailPage, routes, sidebar - 2d9adf6

## Verification
`npm run build` (tsc strict + Vite) passes after each task. Not exercised against the live backend (built in parallel against the plan's API contract).

## Deviations from Plan
None - plan executed as written.

## Known Stubs
None.

## Self-Check: PASSED
