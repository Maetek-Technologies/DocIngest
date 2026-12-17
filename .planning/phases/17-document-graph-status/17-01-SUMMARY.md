---
phase: 17-document-graph-status
plan: 01
requirements-completed: [DOC-GRAPH-03, DOC-GRAPH-04]
completed: 2026-12-17
---

# 17-01 Summary: Config flag and graph rebuild endpoint

- `GET /v1/config` is public and returns `graph_rag_enabled`.
- `POST /v1/documents/{id}/graph/rebuild` (ingest scope) claims the document atomically and queues one `build_graph` job. A build older than 30 minutes counts as stalled (D-23, amended). If the job can't be queued, the document becomes "failed" and the request returns 503.
- `increment_version` (reprocess) now resets the graph and error fields.

14 tests added, all passing. No deviations from the plan.
