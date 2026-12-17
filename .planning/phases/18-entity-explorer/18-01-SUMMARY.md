---
phase: 18-entity-explorer
plan: 01
requirements-completed: [ENT-01, ENT-02, ENT-03, ENT-04]
completed: 2026-12-17
---

# 18-01 Summary: Entity explorer

**API**
- `GET /v1/graph/entities` gains `sort=documents`, `exclude_type` and `include_ids=false`, and every entity gets `document_count` and `passage_count`. Defaults are unchanged.
- `GET /v1/graph/entities/{id}` adds `documents` (ID and name), limited to the caller's tenant.
- Malformed entity and community IDs return 404 instead of 500.
- Deleting, reprocessing or rebuilding a document now removes its chunk IDs from entities and relationships, so passage counts stay correct. If Qdrant can't be read, the rest of the cleanup still runs.

**Web UI**
- `/entities`: search, type filter (dates hidden by default), document and passage counts, paging. Filters are kept in the URL.
- `/entities/:id`: type, counts and linked documents.
- A shared `GraphPageGate` handles a missing API key and graph features being off. The sidebar link is hidden when they're off.

**Verification:** 10 new backend tests (14 with parameters); `ruff check src` and the frontend build pass. A browser check ran against the local stack's real entities (5,702), using a throwaway read-only API container. It covered both pages, search, filters, paging, back navigation, flag off, no key, a rejected key and a malformed ID.

**Deviation:** `include_ids=false` was added after the real-data check showed a 25-row page was 227 KB, mostly passage IDs.
