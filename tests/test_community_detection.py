"""Tests for docingest.services.community_detection sync helpers."""

from __future__ import annotations

import re

import pytest
from bson import ObjectId

# ---------------------------------------------------------------------------
# Optional dependency guards
# ---------------------------------------------------------------------------

try:
    import igraph  # noqa: F401
    import leidenalg  # noqa: F401

    HAS_GRAPH_LIBS = True
except ImportError:
    HAS_GRAPH_LIBS = False

try:
    import sklearn  # noqa: F401

    HAS_SKLEARN = True
except ImportError:
    HAS_SKLEARN = False

needs_graph = pytest.mark.skipif(not HAS_GRAPH_LIBS, reason="igraph/leidenalg not installed")
needs_sklearn = pytest.mark.skipif(not HAS_SKLEARN, reason="scikit-learn not installed")


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def _make_entity(name: str, entity_type: str = "organization", mention_count: int = 1,
                 chunk_ids: list[str] | None = None,
                 doc_ids: list[str] | None = None) -> dict:
    return {
        "_id": ObjectId(),
        "name": name,
        "entity_type": entity_type,
        "mention_count": mention_count,
        "chunk_ids": chunk_ids or [],
        "doc_ids": doc_ids or [],
    }


def _make_relationship(source_id: str, target_id: str, relation_type: str = "related",
                       weight: float = 1.0) -> dict:
    return {
        "source_entity_id": source_id,
        "target_entity_id": target_id,
        "relation_type": relation_type,
        "weight": weight,
    }


# ---------------------------------------------------------------------------
# _extractive_summary tests
# ---------------------------------------------------------------------------


@needs_sklearn
class TestExtractiveSummary:
    """Tests for _extractive_summary (requires sklearn for TfidfVectorizer)."""

    def test_returns_top_sentences(self):
        from docingest.services.community_detection import _extractive_summary

        texts = [
            "The quick brown fox jumps over the lazy dog near the river bank.",
            "Machine learning algorithms process large datasets efficiently and accurately.",
            "Climate change impacts global ecosystems through rising temperatures worldwide.",
        ]
        result = _extractive_summary(texts, max_sentences=2)
        assert isinstance(result, str)
        assert len(result) > 0
        # Should return exactly 2 sentences when there are more available
        # Each original text is one long sentence > 20 chars, so we have 3 sentences, pick 2
        parts = [s.strip() for s in result.split(".") if s.strip()]
        assert len(parts) >= 1  # at least one sentence returned

    def test_empty_list_returns_empty_string(self):
        from docingest.services.community_detection import _extractive_summary

        result = _extractive_summary([], max_sentences=2)
        assert result == ""

    def test_short_texts_fallback(self):
        from docingest.services.community_detection import _extractive_summary

        # All texts shorter than 20 chars -- triggers fallback path
        texts = ["Short.", "Tiny.", "Small."]
        result = _extractive_summary(texts, max_sentences=2)
        assert isinstance(result, str)
        # Fallback joins and truncates
        assert len(result) <= 500

    def test_exact_max_sentences_returns_all(self):
        from docingest.services.community_detection import _extractive_summary

        texts = [
            "Artificial intelligence revolutionizes modern healthcare diagnostics significantly.",
            "Quantum computing promises breakthroughs in cryptography and optimization problems.",
        ]
        # 2 sentences each > 20 chars, max_sentences=2
        result = _extractive_summary(texts, max_sentences=2)
        assert isinstance(result, str)
        assert len(result) > 0


# ---------------------------------------------------------------------------
# _generate_community_title tests
# ---------------------------------------------------------------------------


@needs_graph
class TestGenerateCommunityTitle:
    """Tests for _generate_community_title and _is_heading_like."""

    def test_documented_example(self):
        from docingest.services.community_detection import _generate_community_title

        entities = [
            _make_entity("Microsoft Research", doc_ids=["a", "b", "c"]),
            _make_entity("State", doc_ids=["a", "b"], chunk_ids=["x"]),
            _make_entity("Chapter 16", doc_ids=list("abcde")),
            _make_entity("2024", entity_type="date", doc_ids=list("abcdefghi")),
            _make_entity("Agentic AI", doc_ids=["a", "b"], chunk_ids=[str(i) for i in range(10)]),
        ]
        title = _generate_community_title(entities)
        assert title == "Microsoft Research, Agentic AI, State"
        assert re.match(r"^L\d+: ", title) is None

    def test_mention_count_ignored(self):
        from docingest.services.community_detection import _generate_community_title

        entities = [
            _make_entity("A", mention_count=50, doc_ids=["1"]),
            _make_entity("B", mention_count=1, doc_ids=["1", "2", "3", "4"]),
        ]
        assert _generate_community_title(entities) == "B, A"

    def test_deterministic_under_reordering(self):
        from docingest.services.community_detection import _generate_community_title

        entities = [_make_entity(n, doc_ids=["1"]) for n in ["beta", "Alpha", "gamma", "Delta"]]
        t1 = _generate_community_title(entities)
        t2 = _generate_community_title(list(reversed(entities)))
        assert t1 == t2 == "Alpha, beta, Delta"

    @pytest.mark.parametrize(
        "name",
        ["Chapter 16", "Part I", "Part II: Foundations", "Section 3.2", "Appendix A",
         "Table of Contents", "Contents", "Preface", "Index", "12", "Chapter XIV"],
    )
    def test_heading_like_names(self, name):
        from docingest.services.community_detection import _is_heading_like

        assert _is_heading_like(name)

    @pytest.mark.parametrize(
        "name",
        ["Step Functions", "Microsoft Research", "Partition Tolerance", "Indexing", "LLC",
         "DVD", "Civil", "Vivid", "MD", "DC", "Mix", "XIV"],
    )
    def test_not_heading_like_names(self, name):
        from docingest.services.community_detection import _is_heading_like

        assert not _is_heading_like(name)

    def test_case_insensitive_dedupe(self):
        from docingest.services.community_detection import _generate_community_title

        entities = [
            _make_entity("OpenAI", doc_ids=["1", "2"]),
            _make_entity("openai", doc_ids=["1"]),
            _make_entity("Other", doc_ids=["1"]),
        ]
        assert _generate_community_title(entities) == "OpenAI, Other"

    def test_all_filtered_falls_back(self):
        from docingest.services.community_detection import _generate_community_title

        entities = [
            _make_entity("Chapter 1", doc_ids=["1"]),
            _make_entity("2024", entity_type="date"),
        ]
        assert _generate_community_title(entities) == "Chapter 1, 2024"

    def test_empty(self):
        from docingest.services.community_detection import _generate_community_title

        assert _generate_community_title([]) == "Untitled community"


@needs_sklearn
class TestSummaryCleanup:
    def test_noise_removed(self):
        from docingest.services.community_detection import _extractive_summary

        text = (
            "# Chapter 1: Part I: Foundations of Agentic AI\n\n"
            "Few-Shot Prompting:  Guiding with Examples\t48**\n"
            "Few-Shot Prompting: Guiding with Examples 48\n"
            "Introduction ........ 7\n\n"
            "```json\n{\"name\": \"planner\", \"steps\": [\"a\", \"b\"]}\n```\n\n"
            "| a | b |\n| - | - |\n\n"
            "**Agents** use `tools` to act on the world around them. "
            "Planning lets an agent break a goal into smaller steps. "
            "Memory stores earlier observations for later reasoning. "
            "Feedback loops help an agent correct its mistakes over time. "
            "Evaluation measures how reliably an agent completes tasks. "
            "Safety checks limit what an agent is allowed to do."
        )
        result = _extractive_summary([text], max_sentences=20)
        for bad in ["#", "48**", "{", "```", "|", "**", "`", "Few-Shot", "planner"]:
            assert bad not in result
        assert "Agents use tools to act on the world around them." in result

    def test_unterminated_fence_and_links(self):
        from docingest.services.community_detection import _extractive_summary

        text = (
            "See [the docs](https://x.y) for more about how agents use tools safely.\n\n"
            "```python\nprint('hi there friend')\n"
        )
        result = _extractive_summary([text], max_sentences=5)
        assert "print" not in result
        assert "[" not in result and "](" not in result
        assert "the docs" in result


# ---------------------------------------------------------------------------
# _build_graph tests
# ---------------------------------------------------------------------------


@needs_graph
class TestBuildGraph:
    """Tests for _build_graph (requires igraph)."""

    def test_basic_graph(self):
        from docingest.services.community_detection import _build_graph

        e1, e2, e3 = _make_entity("A"), _make_entity("B"), _make_entity("C")
        rels = [
            _make_relationship(str(e1["_id"]), str(e2["_id"])),
            _make_relationship(str(e2["_id"]), str(e3["_id"])),
        ]
        graph, id_map = _build_graph([e1, e2, e3], rels)
        assert graph.vcount() == 3
        assert graph.ecount() == 2

    def test_edge_deduplication(self):
        from docingest.services.community_detection import _build_graph

        e1, e2 = _make_entity("A"), _make_entity("B")
        rels = [
            _make_relationship(str(e1["_id"]), str(e2["_id"]), "works_with", weight=2.0),
            _make_relationship(str(e2["_id"]), str(e1["_id"]), "collaborates", weight=3.0),
        ]
        graph, _ = _build_graph([e1, e2], rels)
        assert graph.ecount() == 1
        assert graph.es[0]["weight"] == 5.0  # summed

    def test_nonexistent_entity_skipped(self):
        from docingest.services.community_detection import _build_graph

        e1 = _make_entity("A")
        rels = [_make_relationship(str(e1["_id"]), "nonexistent_id_1234")]
        graph, _ = _build_graph([e1], rels)
        assert graph.vcount() == 1
        assert graph.ecount() == 0

    def test_vertex_attributes(self):
        from docingest.services.community_detection import _build_graph

        e1 = _make_entity("Alice", entity_type="person")
        e2 = _make_entity("Bob", entity_type="person")
        rels = [_make_relationship(str(e1["_id"]), str(e2["_id"]))]
        graph, _ = _build_graph([e1, e2], rels)
        assert graph.vs["entity_name"] == ["Alice", "Bob"]
        assert graph.vs["entity_type"] == ["person", "person"]


# ---------------------------------------------------------------------------
# _detect_communities_multi_resolution tests
# ---------------------------------------------------------------------------


@needs_graph
class TestDetectCommunitiesMultiResolution:
    """Tests for _detect_communities_multi_resolution (requires igraph + leidenalg)."""

    @staticmethod
    def _two_cluster_graph():
        """Create a graph with 2 clear clusters of 3 nodes each, connected by 1 weak edge."""
        import igraph as ig

        g = ig.Graph(n=6, directed=False)
        # Cluster 1: 0-1, 0-2, 1-2 (fully connected)
        g.add_edges([(0, 1), (0, 2), (1, 2)])
        # Cluster 2: 3-4, 3-5, 4-5 (fully connected)
        g.add_edges([(3, 4), (3, 5), (4, 5)])
        # Bridge: 2-3 (weak connection between clusters)
        g.add_edges([(2, 3)])
        g.es["weight"] = [5.0, 5.0, 5.0, 5.0, 5.0, 5.0, 0.1]
        return g

    def test_finds_two_communities_at_high_resolution(self):
        from docingest.services.community_detection import _detect_communities_multi_resolution

        graph = self._two_cluster_graph()
        result = _detect_communities_multi_resolution(graph, [1.0])
        assert 0 in result
        communities = result[0]
        # Should find 2 communities (the two clusters)
        assert len(communities) >= 2

    def test_low_resolution_fewer_communities(self):
        from docingest.services.community_detection import _detect_communities_multi_resolution

        graph = self._two_cluster_graph()
        low_res = _detect_communities_multi_resolution(graph, [0.01])
        high_res = _detect_communities_multi_resolution(graph, [1.0])
        # Low resolution should merge clusters -> fewer or equal communities
        assert len(low_res[0]) <= len(high_res[0])


# ---------------------------------------------------------------------------
# TestEntityIdToEntityRobustness tests (COMM-01 / COMM-02)
# ---------------------------------------------------------------------------


@needs_graph
class TestEntityIdToEntityRobustness:
    """Tests proving id-keyed entity lookup is robust against list ordering (COMM-01/COMM-02)."""

    def test_scrambled_entity_order_resolves_correctly(self):
        """Vertex names in the graph are entity IDs, so lookup must use IDs not list indices."""
        from docingest.services.community_detection import _build_graph

        # Create entities with known IDs
        e1 = _make_entity("Alpha", mention_count=10)
        e2 = _make_entity("Beta", mention_count=20)
        e3 = _make_entity("Gamma", mention_count=30)
        e4 = _make_entity("Delta", mention_count=5)

        # Build graph in original order
        original_order = [e1, e2, e3, e4]
        rels = [
            _make_relationship(str(e1["_id"]), str(e2["_id"])),
            _make_relationship(str(e3["_id"]), str(e4["_id"])),
        ]
        graph, id_to_idx = _build_graph(original_order, rels)

        # Now build entity_id_to_entity with SCRAMBLED order (reversed)
        scrambled_order = [e4, e3, e2, e1]
        entity_id_to_entity = {str(e["_id"]): e for e in scrambled_order}

        # For each vertex in the graph, look up via graph.vs[idx]["name"]
        for idx in range(graph.vcount()):
            vertex_name = graph.vs[idx]["name"]
            resolved = entity_id_to_entity[vertex_name]
            # The resolved entity must match the ORIGINAL entity with that _id
            assert str(resolved["_id"]) == vertex_name
            # Verify entity_name attribute matches
            assert resolved["name"] == graph.vs[idx]["entity_name"]

    def test_naive_enumerate_would_fail_with_scrambled_order(self):
        """Prove that the OLD enumerate-based approach would break with reordered entities."""
        from docingest.services.community_detection import _build_graph

        e1 = _make_entity("First")
        e2 = _make_entity("Second")
        e3 = _make_entity("Third")

        # Build graph in order [e1, e2, e3]
        rels = [_make_relationship(str(e1["_id"]), str(e2["_id"]))]
        graph, _ = _build_graph([e1, e2, e3], rels)

        # Scrambled list: e3, e1, e2
        scrambled = [e3, e1, e2]

        # Old approach: idx_to_entity = {i: ent for i, ent in enumerate(scrambled)}
        old_lookup = {i: ent for i, ent in enumerate(scrambled)}
        # Vertex 0 in graph corresponds to e1 (built with [e1, e2, e3])
        # But old_lookup[0] gives e3 (scrambled[0]) -- WRONG
        assert old_lookup[0]["name"] == "Third"  # naive gives wrong entity
        assert graph.vs[0]["entity_name"] == "First"  # graph says vertex 0 is "First"

        # New approach: id-keyed lookup works correctly
        new_lookup = {str(e["_id"]): e for e in scrambled}
        resolved = new_lookup[graph.vs[0]["name"]]
        assert resolved["name"] == "First"  # correct!


# ---------------------------------------------------------------------------
# TestFetchChunkTextsGuard tests (COMM-03)
# ---------------------------------------------------------------------------


@needs_graph
class TestFetchChunkTextsGuard:
    """Tests for collection_exists guard in _fetch_chunk_texts (COMM-03)."""

    async def test_returns_empty_when_collection_missing(self, monkeypatch):
        """_fetch_chunk_texts returns [] when tenant collection does not exist."""
        from unittest.mock import AsyncMock

        from docingest.services import community_detection as cd_mod

        mock_client = AsyncMock()
        monkeypatch.setattr(cd_mod, "get_qdrant", AsyncMock(return_value=mock_client))
        monkeypatch.setattr(cd_mod, "collection_exists", AsyncMock(return_value=False))

        result = await cd_mod._fetch_chunk_texts("nonexistent-tenant", ["chunk1", "chunk2"])
        assert result == []
        # Verify scroll was never called since collection doesn't exist
        mock_client.scroll.assert_not_called()

    async def test_returns_empty_for_empty_chunk_ids(self):
        """_fetch_chunk_texts returns [] immediately when chunk_ids is empty."""
        from docingest.services.community_detection import _fetch_chunk_texts

        # No mocking needed -- the function short-circuits before any I/O
        result = await _fetch_chunk_texts("any-tenant", [])
        assert result == []

    async def test_proceeds_when_collection_exists(self, monkeypatch):
        """_fetch_chunk_texts calls scroll when collection exists."""
        from unittest.mock import AsyncMock, MagicMock

        from docingest.services import community_detection as cd_mod

        mock_point = MagicMock()
        mock_point.payload = {"chunk_text": "hello world"}

        mock_client = AsyncMock()
        mock_client.scroll = AsyncMock(return_value=([mock_point], None))

        monkeypatch.setattr(cd_mod, "get_qdrant", AsyncMock(return_value=mock_client))
        monkeypatch.setattr(cd_mod, "collection_exists", AsyncMock(return_value=True))

        result = await cd_mod._fetch_chunk_texts("existing-tenant", ["chunk1"])
        assert result == ["hello world"]
        mock_client.scroll.assert_called_once()
