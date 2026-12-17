# Phase 18: Entity Explorer - Context

**Gathered:** 2026-12-17
**Status:** Ready for planning

<domain>
## Phase Boundary

An `/entities` page where users browse, filter and search the entities extracted across their tenant, and an `/entities/{id}` page listing the documents that mention one entity. The read API exists from Phase 16; this phase adds the UI plus the API changes the decisions below need.

</domain>

<decisions>
## Implementation Decisions

### List (user decisions)
- **D-01:** Default order is the number of documents, highest first. Break ties by name so paging is stable.
- **D-02:** Dates are hidden by default, and the page says so. The user can bring them back with the type filter.
- **D-03:** Columns are name, type, documents and passages. "Passages" is the number of text chunks containing the entity (`chunk_ids`). It replaces `mention_count`, which is not shown.

### Passage count (user decision)
- **D-04:** Include the backend fix that keeps the passage count right when a document is reprocessed. Chunk IDs are random UUIDs, and `delete_doc_graph_data` removes `doc_ids` but leaves the old `chunk_ids` behind.

### Entity page (user decisions)
- **D-05:** Clicking an entity opens its own page at `/entities/{id}`, not a side panel. Phase 19 links to it from communities.
- **D-06:** The page shows name, type, both counts and the documents that mention the entity, each linking to `/documents/{id}`. No passages or related entities.

### Carried forward
- **D-07:** Everything is hidden when `useAppConfig().graphRagEnabled` is false, including the sidebar link (Phase 17 D-08, D-10).
- **D-08:** Filtering, search and paging happen on the server (ENT-03). Delay the search request until typing pauses.
- **D-09:** Use Chakra defaults and no graph visualization (REQUIREMENTS.md, Out of Scope).

### Claude's Discretion
- The type filter is one dropdown: "All except dates" (default), "All types", then each `EntityType`.
- Search respects the type filter. With no results while dates are hidden, the empty state says so and offers "All types".
- How the API returns document names, page size, loading and empty states, and whether filters live in the URL.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

- `.planning/ROADMAP.md` (Phase 18, and Phase 19 for the link from communities)
- `.planning/REQUIREMENTS.md` (ENT-01 to ENT-04)
- `.planning/phases/17-document-graph-status/17-CONTEXT.md`: flag gating and detail page conventions
- `CLAUDE.md`: graph store and frontend conventions

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `frontend/src/hooks/useAppConfig.ts`, `components/common/QueryErrorAlert.tsx`, `components/documents/DetailField.tsx`, `utils/dates.ts`
- `components/documents/DocumentTable.tsx` for paging and filters, `pages/DocumentDetailPage.tsx` for the detail page
- `GET /v1/graph/entities` (`entity_type`, `q`, `page`, `per_page`) and `GET /v1/graph/entities/{id}` in `src/docingest/api/routes/graph.py`

### Gaps to close
- `list_entities` sorts by name only and filters on one type. It needs the document-count order and a way to leave dates out.
- The API returns `doc_ids` without document names.
- `list_entities` responses carry full `doc_ids` and `chunk_ids` arrays; the list only needs counts.
- `get_entity_by_id` passes the raw ID to `ObjectId`, so a malformed ID probably gives a 500 rather than a 404. Confirm and fix.
- `upsert_entity` adds 1 to `mention_count` per name variant and `delete_doc_graph_data` subtracts 1 per document, so it drifts.

### Integration Points
- Routes in `frontend/src/App.tsx`, page title in `components/layout/AppShell.tsx`, link in `components/layout/Sidebar.tsx`
- `EntityResponse` is also used for community members; keep that response working for Phase 19.

</code_context>

<specifics>
## Specific Ideas

Local data on 2026-12-17, tenant `tenant-001`: 5,702 entities from 17 documents, of which 3,176 are in only one document, 651 are dates and 232 names have more than one type. There are 68 relationships and no communities. No stale chunk references exist yet.

</specifics>

<deferred>
## Deferred Ideas

- **Entity quality:** extraction produces junk such as "#" and "# Core State Containers" (markdown headings and code read as names). Cleaning it up is a change to `services/entity_extraction.py`, not to this page.
- **Sparse relationships:** 68 for 5,702 entities. Worth investigating before Phase 19, because communities are built from relationships.
- Passages and related entities on the entity page.

</deferred>

---

*Phase: 18-entity-explorer*
*Context gathered: 2026-12-17*
