# Phase 19: Community Browser - Context

**Gathered:** 2026-12-18
**Status:** Ready for planning

<domain>
## Phase Boundary

A `/communities` page where users explore detected communities as a hierarchy (broad → medium → fine), read clean summaries, open a community to see its members and its place in the hierarchy, and rebuild communities from the UI as a background job. To make the page usable on real data, this phase also improves how community titles and summaries are generated, and fixes community rebuilds so they replace the old set instead of piling on top of it.

Requirements: COMM-UI-01, COMM-UI-02, COMM-UI-03, COMM-UI-04 (COMM-UI-05, the list/detail API, shipped in Phase 16).

</domain>

<decisions>
## Implementation Decisions

### List (user decisions)
- **D-01:** The page opens on top-level (level 0, "Broad") communities only. Expanding a row shows its children at the next level, and expanding those shows theirs (COMM-UI-02). The API's level filter and `child_community_ids` support this; children can be fetched on expand.
- **D-02:** Default order is largest first (most member entities), ties broken by title so paging is stable. Today the API sorts by `(level, title)`, so the list endpoint needs a size sort (store an entity count, or sort by `$size` of `entity_ids`).
- **D-03:** Communities with only 2 entities are hidden by default. The page says so and offers a "Show all" switch, like dates on the entity list (Phase 18 D-02). The filter runs on the server so paging stays right. On current data this hides 264 of 742 top-level communities.
- **D-04:** Columns are title, entity count, and a one- or two-line summary preview, plus a child count or expand control when the row has children. Level is shown by indentation, with no level or date columns.

### Titles and summaries (user decisions)
- **D-05:** Better title rules at build time (`_generate_community_title` in `services/community_detection.py`):
  - Drop the `L{level}: ` prefix.
  - Rank members by document count, then passage count (`len(doc_ids)`, `len(chunk_ids)`), not by `mention_count`, which drifts across rebuilds (CLAUDE.md, entity counts).
  - Skip DATE entities and heading-like names such as "Chapter 16" or "Part I" when picking the title names.
  - Takes effect on the next rebuild.
- **D-06:** Clean summaries at build time (`_extractive_summary`):
  - Skip markdown headings, table-of-contents lines (for example lines ending in a page number), code blocks and JSON.
  - Strip markdown symbols so only prose sentences are scored and picked.
  - This also improves the summary embeddings that Phase 20's graph search uses.

### Rebuild (user decisions)
- **D-07:** Rebuild runs as a background job on the graph worker, not inside the web request (one took about 2.5 minutes on the current library, and nginx gives up after 300 s). The button queues it and returns at once; the page shows "Rebuilding…" and polls until it's done, then a toast with the stats (counts per level). Only one rebuild per tenant runs at a time; a second click while one runs is refused with a clear message.
- **D-08:** Access stays as today for `POST /v1/graph/communities/rebuild`: API keys with admin scope. Keys with no scopes set have full access (the current local keys are like this). Without admin scope the button is disabled, with the reason shown.
- **D-09:** The page shows when communities were last rebuilt (COMM-UI-04). If any document's graph was built after that (`graph_built_at` later than the last rebuild), show a hint next to the button such as "3 documents changed since the last rebuild". The last-rebuild time and stats need storing, since nothing records them today.

### Rebuild correctness (found during discussion, required)
- **D-10:** A rebuild must replace the tenant's communities, not add to them. Today `upsert_community` matches on `(tenant_id, level, title)` and nothing deletes communities that no longer exist, so after the title change in D-05 every old community would stay next to the new ones. `child_community_ids` is also added to with `$addToSet` and never reset.
  - The old set stays visible until the new set is fully written, then it's replaced in one step, so the page never shows a half-built list.
  - A failed rebuild leaves the old set in place.

### Community page (user decisions)
- **D-11:** Clicking a community opens its own page at `/communities/{id}`, not a side panel. This matches entities (Phase 18 D-05), and Phase 20 search results can link to it.
- **D-12:** The page shows:
  - The title, full summary, level and entity count.
  - A member table with name, type and document count, each linking to `/entities/{id}`.
  - A link up to the parent community, and a list of the child communities (title and entity count, each linking to its page).
- **D-13:** In the UI, levels are named Broad / Medium / Fine (levels 0 / 1 / 2). The API keeps the numbers.

### Carried forward
- **D-14:** Everything is hidden when `useAppConfig().graphRagEnabled` is false, including the sidebar link. Wrap the pages in `components/common/GraphPageGate.tsx` (Phase 17 D-08, D-10; Phase 18 D-07).
- **D-15:** Filtering and paging happen on the server (Phase 18 D-08).
- **D-16:** Use Chakra defaults and no graph drawing (REQUIREMENTS.md, Out of Scope).
- **D-17:** The list and detail API shapes come from Phase 16 (D-14 to D-21). Extend them rather than replacing them: a sort option, a minimum-size filter, and anything the detail page needs for parent and child titles.

### Claude's Discretion
- How the background job is queued and tracked: an ARQ job on `arq:queue:graph`, and where status, last-rebuild time and stats live (for example an `app_settings`-style record per tenant). The worker's job timeout must cover a rebuild.
- How the old community set is swapped for the new one (D-10). For example, tag each community with a build ID and delete the others once the new set is written; reset `child_community_ids` on each build.
- The exact rules for heading-like entity names and non-prose summary lines; test them against the noisy examples below.
- Page size, loading and empty states, whether filters live in the URL, and how many child levels are loaded at once.
- If `COMMUNITY_RESOLUTIONS` has more than 3 levels, name the extra ones "Level N".
- Whether a name search on the list is worth adding (not requested).

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Requirements and roadmap
- `.planning/ROADMAP.md` § Phase 19: Community Browser — goal and success criteria
- `.planning/REQUIREMENTS.md` § Community Browser (COMM-UI-01..05), § Out of Scope

### Prior phase decisions
- `.planning/phases/16-graph-frontend-apis/16-CONTEXT.md` — community list and detail API shape (D-14 to D-21), gating (D-03)
- `.planning/phases/18-entity-explorer/18-CONTEXT.md` — entity page pattern this phase mirrors (own page, hidden dates with a toggle, server-side filtering)

### Project conventions
- `CLAUDE.md` § Graph RAG — community detection, entity counts, gating, ARQ worker settings

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `src/docingest/api/routes/graph.py`: `GET /v1/graph/communities` (level filter, paging), `GET /v1/graph/communities/{id}` (members expanded as `EntityResponse`), `POST /v1/graph/communities/rebuild` (synchronous today, `AdminScope`).
- `src/docingest/db/graph_store.py`: `list_communities` (sorts by level and title), `get_community_by_id`, `upsert_community`.
- `src/docingest/services/community_detection.py`: `build_communities`, `_generate_community_title`, `_extractive_summary`, and parent linking by largest member overlap.
- Frontend: `pages/EntitiesPage.tsx`, `pages/EntityDetailPage.tsx`, `components/entities/*`, `api/entities.ts`, `components/common/GraphPageGate.tsx`. The polling pattern is in `hooks/useDocuments.ts`, and the confirm-dialog and toast pattern in `components/documents/RebuildAllGraphsButton.tsx`.
- `workers/graph_builder.py`: the graph worker that would run the community job (`max_jobs` 4, `GRAPH_JOB_TIMEOUT_SECONDS`).

### Established Patterns
- Graph routes return 403 when `settings.graph_rag_enabled` is false, and are tenant-scoped.
- Pages use TanStack Query, with `refetchOnWindowFocus` off; poll with `refetchInterval` while work is running.
- Graph pages are linked from `components/layout/Sidebar.tsx` with `graphOnly: true` and routed in `App.tsx`.

### Integration Points
- New routes `/communities` and `/communities/:id` in `App.tsx`, plus a sidebar link.
- The graph worker's `functions` list gains a community rebuild job.
- Phase 20's graph search reads community summaries and embeddings, so the summary cleanup (D-06) improves it.

### Current data (tenant-001, 2026-12-18)
- 742 level-0 communities (median 3 entities, largest 65, 264 with 2 entities, 735 with children), 972 at level 1, 446 at level 2. Every level-1 and level-2 community has a parent.
- Noisy titles: "L0: Microsoft Research, State, Chapter 16", "L0: The Professional's Responsibility, FromEngineer".
- Summaries include markdown headings ("# The AI Swarm…", "# Chapter 1: Part I…"), table-of-contents lines ("Few-Shot Prompting: Guiding with Examples 48"), and JSON blocks.

</code_context>

<specifics>
## Specific Ideas

- The list should feel like the entity list: the biggest themes first, with small noise hidden behind a toggle that the page mentions.
- The staleness hint ties into the new "Rebuild all graphs" button: after rebuilding document graphs, the community page should say that communities are out of date.

</specifics>

<deferred>
## Deferred Ideas

- **AI-written community titles and summaries** using the Graph Settings model. Best quality, but about 2,160 model calls per rebuild (hours on a local model, money on paid services). A possible later phase.
- **Rebuild communities automatically** once all document graph builds finish. The user chose a staleness hint instead.
- **Documents involved** on the community page (which documents mention its members). Not chosen for this phase.
- **Relationships inside a community** on the community page. Not chosen for this phase.
- **Not saving 2-entity communities at all.** The user chose to hide them in the list instead, so they stay available to search.

</deferred>

---

*Phase: 19-community-browser*
*Context gathered: 2026-12-18*
