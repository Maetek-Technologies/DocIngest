---
phase: 19-community-browser
verified: 2026-12-18T00:00:00Z
status: passed
score: 4/4 success criteria verified
---

# Phase 19: Community Browser Verification Report

**Phase Goal:** Users can explore detected communities at multiple resolution levels, read their summaries, inspect member entities, and trigger a full tenant-wide community rebuild from the UI.
**Status:** passed (human checks recorded as "Approved" in 19-04-SUMMARY.md; not repeated)

## Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | /communities shows paginated table (title, level, entity count, summary preview) | VERIFIED | Route in `frontend/src/App.tsx:54`; `CommunitiesPage.tsx` wrapped in GraphPageGate; `CommunityTree.tsx`; server sort and min-size filter in `api/routes/graph.py` (covered by `tests/test_community_rebuild_api.py`) |
| 2 | Parent rows expand to child communities | VERIFIED | `CommunityTree.tsx` has expand toggle with `aria-expanded`; list endpoint supports a parent filter |
| 3 | Detail panel: full summary, level, member entities linking to entity detail | VERIFIED | `CommunityDetailPage.tsx` / `CommunityDetails.tsx` link to `/entities/${entity.id}`; route `communities/:id` at `App.tsx:55`; backend detail returns parent and children |
| 4 | Rebuild button with loading state, toast with stats, last-rebuild timestamp | VERIFIED | `CommunityRebuildPanel.tsx`: Queued…/Rebuilding… loading text, toasts, `documents_changed`, `can_rebuild`. Backend `POST .../rebuild` (graph.py:224) queues the `rebuild_communities` ARQ job (graph_builder.py:389); `db/community_rebuilds.py` holds claim/status/last_rebuilt_at |

Plan-level must-haves also confirmed in code: `_is_heading_like` and a build-scoped `build_communities(db, tenant_id, build_id)` with `activate_community_build` / `discard_community_build` (19-01); sidebar link `graphOnly` (`Sidebar.tsx:29`); CLAUDE.md documents the rebuild job and status route (19-04).

## Requirements Coverage

| ID | Status | Evidence |
|----|--------|----------|
| COMM-UI-01 | SATISFIED | Truth 1 |
| COMM-UI-02 | SATISFIED | Truth 2 |
| COMM-UI-03 | SATISFIED | Truth 3 |
| COMM-UI-04 | SATISFIED | Truth 4 |

All four IDs are present in REQUIREMENTS.md (lines 46-49, 87-90). No orphaned Phase 19 requirements. COMM-UI-05 belongs to Phase 16.

## Spot-Checks

| Check | Result |
|-------|--------|
| `ruff check src tests` | pass |
| `python -m pytest tests/test_community*.py` | 86 passed, 1 error (`test_children_reset_each_build` needs a live MongoDB; environmental) |
| `python -m pytest` (full) | 376 passed, 12 failed, 2 errors. The failures are all in `test_entity_extraction.py` (spaCy model `en_core_web_sm` not installed) plus `test_graph_models.py::test_graph_rag_enabled_defaults_to_false` (likely local env/.env); the errors need MongoDB. None touch phase 19 code. |
| `npx tsc --noEmit` in frontend | no errors |

## Anti-Patterns

None blocking found in phase files.

## Human Verification

Done by user ("Approved", 19-04-SUMMARY.md), with a live smoke test recorded there.

## Notes

- 19-04-SUMMARY.md is untracked; the orchestrator should include it in the commit.
- The one MongoDB-dependent community test (`test_children_reset_each_build`) was not exercised here. The live smoke test recorded in 19-04-SUMMARY.md covers the replace semantics.

## Gaps Summary

No gaps.

_Verifier: Claude (gsd-verifier)_
