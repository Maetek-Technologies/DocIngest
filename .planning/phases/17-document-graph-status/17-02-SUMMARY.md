---
phase: 17-document-graph-status
plan: 02
requirements-completed: [DOC-GRAPH-01, DOC-GRAPH-02, DOC-GRAPH-03, DOC-GRAPH-04]
completed: 2026-12-17
---

# 17-02 Summary: Graph status UI

- Graph column in the document list, with the source linking to `/documents/:id`.
- Detail page with graph and conversion details, an error panel and "Rebuild graph".
- Polling follows a build until it finishes or stalls, including the gap before the worker starts.
- Timestamps on these views are parsed as UTC.

**Verification:** frontend build; seven browser checks with a mocked API; D-42 smoke test against real MongoDB, Redis, Qdrant and graph worker (throwaway tenant, since removed): flag off hides the graph UI, and a rebuild went failed, building, built.

**Deviation:** two small shared components, `DetailField.tsx` and `ErrorDetails.tsx`, were added so the two cards don't duplicate markup.

**Follow-up:** other pages (dashboard, logs, users, API keys) still read UTC timestamps as local time. `frontend/src/utils/dates.ts` has the fix.
