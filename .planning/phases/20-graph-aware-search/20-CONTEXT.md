# Phase 20: Graph-Aware Search - Context

**Gathered:** 2026-12-18
**Status:** Ready for planning

<domain>
## Phase Boundary

The Search page gets an "Include community context" toggle. When it is on, a search also ranks the tenant's communities against the query and shows the best matches above the passage results. Each match shows its title, a summary that can be expanded, its level, and its member entities as links (SEARCH-G-01, SEARCH-G-02). When the toggle is off, the Search page behaves exactly as it does today.

This phase does not change how passages are ranked or filtered.

</domain>

<decisions>
## Implementation Decisions

### Which communities show
- **D-01:** Show the **top 3** matches.
- **D-02:** Rank communities at **all levels**, then remove nesting. Skip a match if its parent or one of its children is already in the result, walking down the ranking until 3 are kept. The same topic should not appear as Broad, Medium and Fine at once. If a parent and a child both rank, keep the higher-scoring one.
- **D-03:** Hide **2-entity communities**, the same rule as the Communities page (Phase 19 D-03). Also drop **weak matches** below a minimum similarity score. Pick the threshold by running real queries against the local data (about 2,150 communities, bge-small embeddings) and record the chosen value and why in the plan or summary. If nothing clears the threshold, the section shows "No matching communities".
- **D-04:** The filtering and de-nesting happen **on the server**, so the 3 results are final and the client does not over-fetch. Extend `POST /v1/graph/search`, which already ranks communities by summary embedding (`search_communities_by_embedding`). Keep its current callers working. Its default behaviour may stay as it is, with the new filtering behind request fields, or it may change if nothing depends on the old behaviour. The planner checks this.

### What each match shows
- **D-05:** **Title** links to `/communities/:id` (Phase 19 page).
- **D-06:** **Level** as Broad / Medium / Fine. Reuse `levelName()` from `frontend/src/utils/communities.ts`.
- **D-07:** **Entity count**, for example "31 entities".
- **D-08:** **Match score** as a percentage, styled like the passage scores in `SearchResultCard`.
- **D-09:** **Summary** clamped to **3 lines** with "Show more" / "Show less", expanding in place.
- **D-10:** **Members:** the top **8** by document count (then passage count), each a link to `/entities/:id`, followed by "+N more" linking to the community page when there are more. The response must carry member names, ids and types for the top 8, so the UI does not make one request per entity. Today `CommunityMatch` only has `entity_ids`.

### Toggle behaviour
- **D-11:** A toggle labelled "Include community context" on the search form. It is **remembered in this browser** (localStorage) and **off** the first time.
- **D-12:** The toggle is **hidden when graph features are off** (`useAppConfig().graphRagEnabled`). When it is hidden or off, no community request is made and the page is unchanged (success criterion 3).

### Loading and failures
- **D-13:** The passage search and the community search start **in parallel and independently**. Passages render as soon as they arrive. The community section shows its own loading state, for example a skeleton of 3 cards, above the passages.
- **D-14:** When the community search can't return matches, the section shows a **short note** and passage results are unaffected:
  - "No matching communities" when nothing passes the filters.
  - "Communities haven't been built yet" with a link to `/communities` when the tenant has none.
  - "Community search failed" (use the existing `apiErrorMessage`) on an error.
  A 403 from graph features being off should not happen, because the toggle is hidden; if it does, treat it as a failure note.

### Carried forward
- Graph UI is gated on `graph_rag_enabled` from `GET /v1/config` (Phases 17–19).
- Entity counts shown to users are document and passage counts, never `mention_count` (Phase 18).
- Levels are named Broad / Medium / Fine, with extra levels shown as "Level N" (Phase 19 D-13).
- Community data comes only from the active build (Phase 19: `_active_build_filter`).

### Claude's Discretion
- The exact score threshold (D-03), chosen from real queries.
- Layout of the community cards (card grid vs list) and the skeleton, kept consistent with Chakra components already on the Search page.
- Whether the toggle sits next to the Rerank checkbox or in its own row.
- Whether the API returns member details inline or through a batched lookup, as long as the UI makes one community request per search.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Phase scope
- `.planning/ROADMAP.md` — "### Phase 20: Graph-Aware Search" (goal and success criteria)
- `.planning/REQUIREMENTS.md` — SEARCH-G-01, SEARCH-G-02

### Prior phase decisions
- `.planning/phases/19-community-browser/19-CONTEXT.md` — community levels, 2-entity filter, page routes
- `.planning/phases/19-community-browser/19-01-SUMMARY.md`, `19-02-SUMMARY.md` — active build filter, community storage, list/detail API
- `.planning/phases/19-community-browser/19-03-SUMMARY.md` — community frontend helpers and components
- `.planning/phases/18-entity-explorer/` CONTEXT — document and passage counts instead of `mention_count`

### Code
- `src/docingest/api/routes/graph.py` — `graph_search` (`POST /v1/graph/search`), `GraphSearchRequest`, `CommunityMatch`, `_entity_to_response`
- `src/docingest/db/graph_store.py` — `search_communities_by_embedding`, `_active_build_filter`, member entity lookups used by the community detail route
- `src/docingest/api/routes/search.py` — passage search (unchanged by this phase)
- `tests/test_graph_api.py` — existing graph search tests
- `CLAUDE.md` — "Graph RAG (optional feature)" section

No external specs. The requirements are fully captured in the decisions above.

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `POST /v1/graph/search` already exists. It embeds the query with FastEmbed (`embed_query` in the executor) and ranks active-build communities by cosine similarity in numpy. Its `limit` is 1–20 with a default of 5, and it returns `CommunityMatch {id, title, summary, level, score, entity_ids}`.
- `frontend/src/utils/communities.ts`: `levelName()`.
- `frontend/src/hooks/useAppConfig.ts`: `graphRagEnabled`.
- `frontend/src/components/search/SearchResultCard.tsx`: how scores are formatted (percentage, or BM25 raw).
- `frontend/src/hooks/useSearch.ts`: the search is a `useMutation`. A parallel community mutation or query can sit beside it.
- Phase 19 community components (`components/communities/*`) show how members and levels are rendered.

### Established Patterns
- TanStack Query v5 and Chakra UI v2, with `refetchOnWindowFocus` off.
- localStorage is already used in `ApiKeyContext` and `AuthContext`. Follow the same style for the toggle.
- Search form state lives in `SearchForm.tsx` with `useState`: mode, rerank, limit, content type.

### Integration Points
- `SearchForm.tsx`: the toggle.
- `SearchPage.tsx` / `SearchResults.tsx`: the community section above the passage results.
- `api/types.ts` and an API client function for graph search, if one doesn't exist yet.

</code_context>

<specifics>
## Specific Ideas

- About 2,150 communities exist locally (Broad 740, Medium 964, Fine 445; 473 Broad with at least 3 entities). Use them to tune the threshold.
- The top communities by size are "API, LLM, Claude" (61), "AI, Stanford University, Multi-Agent Systems" (31) and "AutoGen, Python, Microsoft Research" (31). Queries like "multi-agent frameworks" or "constitutional AI" should surface sensible matches.

</specifics>

<deferred>
## Deferred Ideas

- Using community matches to filter or boost passage results, for example "search within this community". That is a new capability for a later phase.
- A level selector for the community matches. Not needed with de-nesting.
- "Show more" to see more than 3 community matches.
- AI-written community titles and summaries (already deferred in Phase 19).

</deferred>

---

*Phase: 20-graph-aware-search*
*Context gathered: 2026-12-18*
