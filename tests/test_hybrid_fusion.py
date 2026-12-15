"""Tests for docingest.services.hybrid_search.fuse_rrf."""

from __future__ import annotations

from dataclasses import dataclass

import pytest

from docingest.services.hybrid_search import fuse_rrf

K = 60


@dataclass(frozen=True)
class Hit:
    id: str


def _ids(fused) -> list[str]:
    return [h.id for h, _ in fused]


def test_top_of_both_lists_scores_one():
    a = Hit("a")
    fused = fuse_rrf([a, Hit("b")], [a, Hit("c")], alpha=0.5, k=K, limit=10)
    assert fused[0] == (a, pytest.approx(1.0))
    assert set(_ids(fused)) == {"a", "b", "c"}


def test_point_in_both_lists_beats_single_list_points():
    dense = [Hit("d1"), Hit("both")]
    sparse = [Hit("s1"), Hit("both")]
    fused = fuse_rrf(dense, sparse, alpha=0.5, k=K, limit=10)
    assert _ids(fused)[0] == "both"


def test_alpha_shifts_preference():
    dense, sparse = [Hit("d")], [Hit("s")]
    assert _ids(fuse_rrf(dense, sparse, alpha=0.7, k=K, limit=10)) == ["d", "s"]
    assert _ids(fuse_rrf(dense, sparse, alpha=0.3, k=K, limit=10)) == ["s", "d"]


@pytest.mark.parametrize(("alpha", "expected"), [(1.0, ["d1", "d2"]), (0.0, ["s1"])])
def test_alpha_extremes_drop_zero_weight_list(alpha, expected):
    fused = fuse_rrf([Hit("d1"), Hit("d2")], [Hit("s1")], alpha=alpha, k=K, limit=10)
    assert _ids(fused) == expected


def test_limit_and_empty_inputs():
    dense = [Hit(f"d{i}") for i in range(5)]
    assert len(fuse_rrf(dense, [], alpha=0.5, k=K, limit=3)) == 3
    assert fuse_rrf([], [], alpha=0.5, k=K, limit=3) == []


def test_rejects_out_of_range_alpha():
    with pytest.raises(ValueError):
        fuse_rrf([], [], alpha=1.5, k=K, limit=1)
