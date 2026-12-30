# DocIngest Project Plan

**Last updated:** 2026-12-29

Living summary of the plan. Phase details live in [.planning/ROADMAP.md](../.planning/ROADMAP.md) and the current position in [.planning/STATE.md](../.planning/STATE.md); keep statuses here in agreement with them.

## Goal

Documents go in, searchable vectorized chunks come out, reliably and tenant-isolated. The product is open core (Apache-2.0) with a paid cloud tier.

## Current status

Release 1.1.0 was published on 2026-12-18 and completes the v1.1 milestone. Release 1.2 is planned; none of its phases has started.

## Milestones

| Milestone | Phases | Status |
|-----------|--------|--------|
| v1.0 MVP | 1-7 | Done (2026-03-04) |
| v1.0.1 Graph RAG Extension | 8-15 | Done (2026-04-17) |
| v1.1 Graph Frontend | 16-20 | Done (2026-12-18, release 1.1.0) |
| Work outside numbered phases | - | Done (listed in the roadmap) |
| v1.2 Product Completeness | 21+ | Planned |

### Release 1.2 phases

| Phase | Status |
|-------|--------|
| 21. Cleaner Entity Extraction | Planned |
| 22. Connector Framework ([context](../.planning/phases/22-connector-framework/22-CONTEXT.md)) | Planned |
| 23. Parallel Graph Builds for Large Documents ([context](../.planning/phases/23-parallel-graph-builds/23-CONTEXT.md)) | Planned |

## Next steps

1. Discuss and plan Phase 21.
2. Phase 22, then Phase 23. Phase 21 is recommended before Phase 23 because both change `workers/graph_builder.py`.

## Open questions

- Which of the other items proposed for 1.2 in the roadmap will be included?
- What should the proposed "OCR / scanned PDFs" item cover? PDFs that yield no text are already retried with full-page OCR (`services/conversion.py`).

## Decisions

- 2026-12-18: Cleaner Entity Extraction became Phase 21 and the Connector Framework moved to Phase 22.
- 2026-12-18: Parallel Graph Builds added as Phase 23.
- 2026-06-30: Open core under Apache-2.0, with a paid cloud tier.

## Change log

- 2026-12-29: Created this file, and added the rule requiring it to `CLAUDE.md`. Corrected the v1.1 status and plan counts in `STATE.md`, and marked the work outside numbered phases as delivered in `ROADMAP.md`. No scope changes.
