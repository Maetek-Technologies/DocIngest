---
phase: 19-community-browser
plan: 04
subsystem: docs, verification
tags: [docs, planning, smoke-test, human-verify]
requires: [19-01, 19-02, 19-03]
provides: [docs for community browser, planning records ready for push]
key-files:
  created: []
  modified: [CLAUDE.md, README.md, docs-site/graph-rag.md, .planning/ROADMAP.md, .planning/STATE.md, .planning/REQUIREMENTS.md]
duration: ~20 min
completed: 2026-12-18
---

# Phase 19 Plan 04: Docs, checks and user verification

Docs describe the background community rebuild, replace-not-accumulate builds, the new title and summary rules, and the `/communities` pages. ROADMAP, STATE and REQUIREMENTS mark Phase 19 in review and the rebuild-all-graphs work complete (#35).

## Task 1: Docs and planning records
Commit `docs(19-04): document community browser and update planning records`. ROADMAP, STATE and REQUIREMENTS were edited as bytes, so their CRLF line endings are kept and the single lone `\r` in ROADMAP is unchanged. One deviation: the Phase 19 bullet and the rebuild-all bullet are not next to each other, so they were edited with two separate replacements. The resulting text is the same.

## Task 2: Checks
- pytest on the phase test set: 170 passed. One test hit a flaky Mongo `AutoReconnect` while MongoDB was restarting; it passed on rerun.
- ruff: clean. `npm run build`: passed.
- The API, graph-worker and frontend containers were rebuilt and restarted. No graph builds were in progress beforehand.
- Live checks used a temporary tenant-001 API key, deleted afterwards:
  - The POST returned 202 at once; a second request while it ran returned 409.
  - Each rebuild completed in about 110 s, including the first, which downloaded the FastEmbed model in the graph worker.
  - Three rebuilds gave totals of 2,162, 2,173 and 2,149. Each matched the list total, so builds replace each other instead of accumulating. Leiden varies slightly between runs.
  - Last run by level: Broad 740 (473 with at least 3 entities), Medium 964 (270), Fine 445 (109).
  - The 10 largest Broad titles have no `L0:` prefix and no "Chapter"; their summaries have no headings or code fences.
  - Top 5: "API, LLM, Claude" (61 entities), "AI, Stanford University, Multi-Agent Systems" (31), "AutoGen, Python, Microsoft Research" (31), "Google, Gemini, Gmail" (21), "West, SaleAmount, North" (21).
  - The community page includes `parent`, `children` (16 for the largest) and `member_entities`.

## Task 3: User verification
User reply: "Approved" (2026-12-18).

## Notes
- Some rule-based titles are still weak ("West, SaleAmount, North", "J., D., Wang"). AI-written titles are deferred.

## Self-Check: PASSED
