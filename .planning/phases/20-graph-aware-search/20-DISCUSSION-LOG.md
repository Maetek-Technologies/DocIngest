# Phase 20: Graph-Aware Search - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-12-18
**Phase:** 20-graph-aware-search
**Areas discussed:** Which communities show, What each match shows, Toggle behavior, Loading and failures

---

## Which communities show

| Option | Description | Selected |
|--------|-------------|----------|
| Top 3 | Compact; passages stay near the top | ✓ |
| Top 5 | Current backend default | |
| Top 3 with "Show more" | Expand to 10 | |

| Option | Description | Selected |
|--------|-------------|----------|
| All levels, no nesting | Rank all levels, skip a match whose parent or child is already shown | ✓ |
| Broad only | Big themes only | |
| All levels as-is | May repeat a topic | |
| Let the user pick a level | Level selector | |

| Option | Description | Selected |
|--------|-------------|----------|
| Hide 2-entity communities and weak matches | Same rule as the Communities page, plus a score threshold | ✓ |
| Hide 2-entity communities only | Always show the top results | |
| No filtering | | |

## What each match shows

| Option | Description | Selected |
|--------|-------------|----------|
| Top 8 as links, then "+N more" | By document count; "+N more" goes to the community page | ✓ |
| All members, collapsed | | |
| Top 5 only | | |

Extras (multi-select): Title links to the community page ✓, Match score ✓, Entity count ✓

| Option | Description | Selected |
|--------|-------------|----------|
| 3 lines with "Show more" | | ✓ |
| 2 lines with "Show more" | | |

## Toggle behavior

| Option | Description | Selected |
|--------|-------------|----------|
| Remember in this browser | localStorage, off the first time, hidden when graph features are off | ✓ |
| Always start off | | |
| On by default when graph is enabled | | |

## Loading and failures

| Option | Description | Selected |
|--------|-------------|----------|
| In parallel, independently | Passages appear first; the community section has its own loading state | ✓ |
| Together | Wait for both | |

| Option | Description | Selected |
|--------|-------------|----------|
| A short note in the section | No matches / not built yet (link) / failed | ✓ |
| Hide the section | | |

## Claude's Discretion

- The score threshold, chosen from real queries
- Card layout and the skeleton
- Where the toggle sits on the form
- Whether member details come back inline or through a batched lookup

## Deferred Ideas

- Filtering or boosting passages by community
- A level selector
- More than 3 community matches
- AI-written community titles and summaries
