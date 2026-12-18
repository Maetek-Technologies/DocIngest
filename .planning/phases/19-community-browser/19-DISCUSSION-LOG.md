# Phase 19: Community Browser - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-12-18
**Phase:** 19-community-browser
**Areas discussed:** What the list shows first, Title and summary quality, How rebuild runs, Community detail page

---

## What the list shows first

| Option | Description | Selected |
|--------|-------------|----------|
| Top level, expandable | Only top-level communities; expand to see children at the next level | ✓ |
| One level at a time | Level picker with a flat list per level | |
| Everything, flat | All communities in one list with a level column | |

| Option | Description | Selected |
|--------|-------------|----------|
| Largest first | Most member entities first, ties by title | ✓ |
| By title | A to Z, the API's current order | |

| Option | Description | Selected |
|--------|-------------|----------|
| Hide, with a toggle | Hide 2-entity communities by default, say so, offer "Show all" | ✓ |
| Show all | Keep them; largest-first pushes them to the end | |
| Stop creating them | Don't save 2-entity communities at all | |

| Option | Description | Selected |
|--------|-------------|----------|
| Title, entities, summary | Plus child count when expandable; level shown by indentation | ✓ |
| Also level and dates | Add level and updated date columns | |

**User's choice:** All recommended options.

---

## Title and summary quality

| Option | Description | Selected |
|--------|-------------|----------|
| Better rules | Drop "L0:", rank by document/passage count, skip dates and headings; at build time | ✓ |
| Display only | Hide the "L0:" prefix in the UI only | |
| AI-written titles | Use the Graph Settings model; ~2,160 calls per rebuild | |

| Option | Description | Selected |
|--------|-------------|----------|
| Clean at build time | Skip headings, TOC lines, code and JSON; strip markdown | ✓ |
| Display only | Strip markdown symbols in the UI only | |
| AI-written summaries | Model writes each summary | |

**User's choice:** Better rules; clean at build time.

---

## How rebuild runs

| Option | Description | Selected |
|--------|-------------|----------|
| Background job | Queue on the graph worker, poll for status, toast with stats | ✓ |
| In the request | Keep today's synchronous request with a spinner | |

| Option | Description | Selected |
|--------|-------------|----------|
| API keys with admin scope | Keep the existing rule | ✓ |
| Ingest scope | Same as rebuilding a document's graph | |

| Option | Description | Selected |
|--------|-------------|----------|
| Show a hint | Last-rebuild time plus "N documents changed since the last rebuild" | ✓ |
| Rebuild automatically | Queue a rebuild once all document builds finish | |
| Timestamp only | Just the last-rebuild time | |

**User's choice:** All recommended options.
**Notes:** During discussion, found that rebuilds never delete old communities (upsert by title, no cleanup). Fixing it was folded in as a required correctness fix (CONTEXT D-10), not a user choice.

---

## Community detail page

| Option | Description | Selected |
|--------|-------------|----------|
| Own page | `/communities/{id}`, like entities | ✓ |
| Side panel | Drawer over the list | |

| Option | Description | Selected |
|--------|-------------|----------|
| Member entities | Members with type and document count, linked | ✓ |
| Parent and children | Link up, list of finer communities | ✓ |
| Documents involved | Documents mentioning any member | |
| Relationships inside | Relationships between members | |

| Option | Description | Selected |
|--------|-------------|----------|
| Broad / Medium / Fine | Words for levels; API keeps numbers | ✓ |
| Level 0 / 1 / 2 | Raw numbers | |

**User's choice:** Own page; members plus parent and children; Broad / Medium / Fine.

---

## Claude's Discretion

- Job queueing and status storage, the swap mechanism for replacing communities, exact heading and non-prose rules, page size, loading and empty states, URL filters, naming of levels beyond 3, optional name search.

## Deferred Ideas

- AI-written community titles and summaries
- Automatic community rebuild after document builds
- Documents involved on the community page
- Relationships inside a community on the community page
- Not saving 2-entity communities at all
