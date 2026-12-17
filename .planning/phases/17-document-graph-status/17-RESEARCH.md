# Phase 17: Document Graph Status - Research

**Researched:** 2026-12-17 (inline, against master a8fcde5)
**Purpose:** 17-CONTEXT.md was written 2026-04-17. This checks its assumptions against current code. Where the two disagree, follow this file.

## Corrections to CONTEXT

| # | CONTEXT says | Code today | Plan does |
|---|---|---|---|
| R-01 | D-21: rebuild uses the `Tenant` dependency | API keys have scopes (#20). Writes such as reprocess use `IngestScope`, reads use `ReadScope` | Use `IngestScope`, otherwise a read-only key could start jobs |
| R-02 | D-23: 409 whenever `graph_status == "building"` | arq cancels a job at `job_timeout` (600s) with `CancelledError`, which the worker's `except Exception` does not catch. A timeout or worker crash leaves the document at "building" forever, and D-23 would then block rebuild forever | 409 only while the build is fresh. "building" with `updated_at` older than 30 minutes counts as stalled and can be rebuilt. **Deviation from D-23, approved by the user 2026-12-17** |
| R-03 | D-24: set "building", then enqueue | If the enqueue fails (Redis down) the document is stuck at "building" | Atomic `find_one_and_update`; on enqueue failure set "failed" and return 503 |
| R-04 | D-18: attempt timestamp comes from `graph_built_at` | The worker writes `graph_built_at` only on success, so on failure it is null or the previous success | Use `updated_at` as "Last attempt" |
| R-05 | D-24: clear "graph_error"-ish fields | No such fields. Graph failures share `error`, `error_type`, `error_stage` with conversion, and a successful build does not clear them | Rebuild clears all three; the UI shows them under Graph only when `graph_status === "failed"`, and under conversion only when `status === "failed"` |
| R-06 | D-31/D-32: `refetchInterval: (data) => ...`, 3000 ms | TanStack Query v5 passes `query`, not data. `useDocuments` and `useDocument` already exist and poll processing documents every 5000 ms | Extend the existing hooks: 3000 ms while the graph builds, keep 5000 ms for processing |
| R-07 | D-31/D-32: poll only while "building" or processing | The chunker sets `status=complete` first and the graph worker sets "building" later. Polling stops in that gap, leaving a fresh upload at "pending" until reload | Also poll for 2 minutes after `updated_at` while `graph_status` is null, if graph is enabled |
| R-08 | Timestamps via `new Date(...)` | Motor is not `tz_aware`, so API timestamps are UTC with no offset and JavaScript reads them as local time. Age checks would be hours off | `parseApiDate()` appends `Z` when the offset is missing. Use it for every timestamp this phase adds or touches |
| R-09 | Reprocess not mentioned | `increment_version` resets only `status`, so the old graph status, counts and errors stay visible, and R-07's null check misses the gap | `increment_version` also resets the graph and error fields |

Smaller points:
- D-37/D-38 paths start with `/v1`, but the axios client already has `baseURL: "/v1"`. Use `/documents/...` and `/config`. `getDocument` already exists.
- `error_type` and `error_stage` are already in the TypeScript `DocumentResponse`.
- `AppShell.tsx` looks titles up by exact path, so `/documents/:id` needs a prefix case.
- `ObjectId(doc_id)` raises on a malformed id, which becomes a 500. The rebuild route checks `ObjectId.is_valid` and returns 404.
- `GET /v1/search/config` (#29) and `GET /v1/billing/config` are authenticated, per-feature endpoints. `GET /v1/config` stays separate and public, as decided in D-06.
- REQUIREMENTS DOC-GRAPH-04 describes a null check; D-06..D-10 replaced it with the config flag, which also works before any graph is built.
- No frontend test runner is installed, so the D-41 fallback applies: the build must pass, plus a browser check with a mocked API.

## Test notes

- Route tests call handlers directly with a dict tenant and monkeypatch `docingest.api.routes.documents.get_db`; see `tests/test_documents_graph_cleanup.py`.
- Mongo-backed tests need `MONGODB_URI` (default `mongodb://localhost:27017`). CI provides it.
