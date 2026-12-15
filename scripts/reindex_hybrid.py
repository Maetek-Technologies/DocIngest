"""Re-index tenant Qdrant collections to add BM25 sparse vectors (hybrid search).

Collections created before HYBRID_SEARCH_ENABLED=true only hold dense vectors. The
chunker indexes those tenants dense-only until they are re-indexed with this script.

Stop the chunker workers (or otherwise pause ingestion) first: chunks written to a
collection while it is being rebuilt are lost. The script can be re-run after a
failure; it resumes from the last completed step (see services/hybrid_reindex.py).

Usage:
    python scripts/reindex_hybrid.py --tenant <tenant_id> [--tenant <tenant_id> ...]
    python scripts/reindex_hybrid.py --all
    python scripts/reindex_hybrid.py --all --dry-run
"""

import argparse
import asyncio
import sys

from qdrant_client import AsyncQdrantClient

from docingest.config import settings
from docingest.services.hybrid_reindex import (
    ReindexError,
    list_reindex_candidates,
    plan_tenant,
    reindex_tenant,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--tenant", action="append", help="Tenant id (repeatable)")
    target.add_argument("--all", action="store_true", help="Every tenant collection")
    parser.add_argument(
        "--dry-run", action="store_true", help="Show what would happen; change nothing"
    )
    parser.add_argument(
        "--batch-size", type=int, default=256, help="Points per scroll/upsert batch"
    )
    return parser.parse_args()


async def run(args: argparse.Namespace) -> int:
    client = AsyncQdrantClient(host=settings.qdrant_host, port=settings.qdrant_port)
    try:
        tenants = args.tenant or await list_reindex_candidates(client)
        if not tenants:
            print("No tenant collections found.")
            return 0

        failures = 0
        for tenant_id in tenants:
            if args.dry_run:
                print(f"{tenant_id}: {await plan_tenant(client, tenant_id)}")
                continue
            try:
                result = await reindex_tenant(client, tenant_id, batch_size=args.batch_size)
            except ReindexError as exc:
                failures += 1
                print(f"{tenant_id}: FAILED - {exc}", file=sys.stderr)
                continue
            print(f"{tenant_id}: {result.outcome} ({result.points} points)")
        return 1 if failures else 0
    finally:
        await client.close()


def main() -> None:
    args = parse_args()
    if not settings.hybrid_search_enabled:
        print(
            "WARNING: HYBRID_SEARCH_ENABLED is false. Re-indexed collections will get "
            "sparse vectors, but new chunks are indexed dense-only until the chunker "
            "runs with HYBRID_SEARCH_ENABLED=true.",
            file=sys.stderr,
        )
    sys.exit(asyncio.run(run(args)))


if __name__ == "__main__":
    main()
