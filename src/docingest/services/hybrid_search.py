"""Weighted Reciprocal Rank Fusion of dense and BM25 result lists.

Each list contributes ``weight / (k + rank)`` per hit (rank is 1-based), with
``alpha`` weighting the dense list and ``1 - alpha`` the BM25 list. RRF uses ranks
only, so the incomparable cosine and BM25 score scales never need normalizing.

The fused score is multiplied by ``k + 1`` so it falls in 0..1: a point ranked
first in both lists scores exactly 1.0.
"""

from __future__ import annotations

from typing import Protocol


class _Hit(Protocol):
    @property
    def id(self) -> int | str: ...


def fuse_rrf[H: _Hit](
    dense: list[H],
    sparse: list[H],
    *,
    alpha: float,
    k: int,
    limit: int,
) -> list[tuple[H, float]]:
    """Fuse two rank-ordered hit lists. Returns ``(hit, score)`` pairs, best first.

    Hits only in a list with zero weight (``alpha`` of 0 or 1) are dropped. Ties
    keep first-seen order, dense before sparse.
    """
    if not 0.0 <= alpha <= 1.0:
        raise ValueError(f"alpha must be in [0, 1], got {alpha}")

    scores: dict[int | str, float] = {}
    hits: dict[int | str, H] = {}
    for weight, ranked in ((alpha, dense), (1.0 - alpha, sparse)):
        if weight <= 0.0:
            continue
        for rank, hit in enumerate(ranked, start=1):
            scores[hit.id] = scores.get(hit.id, 0.0) + weight / (k + rank)
            hits.setdefault(hit.id, hit)

    best = sorted(scores.items(), key=lambda item: item[1], reverse=True)[:limit]
    return [(hits[pid], score * (k + 1)) for pid, score in best]
