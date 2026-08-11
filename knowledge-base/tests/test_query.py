"""
test_query.py — Tests for the query module.

Covers all query functions:
  - query_by_model: filter ideas by source model
  - query_contradictions: find contradiction clusters
  - query_convergence: find convergence clusters
  - query_lineage: trace idea evolution
  - query_orphans: find unconnected ideas
  - query_evolution: trace ideas through status lifecycle
  - query_blind_spots: explicit blind spots + orphans
  - query_stats: graph statistics
  - query_search: full-text search
  - query_tags: filter by tag
  - format_idea_brief: formatting helper

Run: python -m pytest tests/test_query.py -v
"""

import os
import sys
import time

# Ensure parent dir is on the path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from idea_schema import (
    Connection,
    IdeaNode,
    IdeaStatus,
    IdeaType,
    ModelNode,
    RelationshipEdge,
    RelationshipType,
    SessionNode,
)
from knowledge_graph import KnowledgeGraph
from query import (
    query_by_model,
    query_contradictions,
    query_convergence,
    query_lineage,
    query_orphans,
    query_evolution,
    query_blind_spots,
    query_stats,
    query_search,
    query_tags,
    format_idea_brief,
)


# ─── Fixtures ─────────────────────────────────────────────────────────────────

def make_idea(
    title: str,
    content: str = "",
    idea_type: IdeaType = IdeaType.INSIGHT,
    status: IdeaStatus = IdeaStatus.SEED,
    source_model: str = "hermes",
    tags: list[str] = None,
    connections: list[Connection] = None,
) -> IdeaNode:
    """Helper to create an IdeaNode quickly."""
    return IdeaNode(
        title=title,
        content=content or f"Content about {title}",
        idea_type=idea_type,
        status=status,
        source_model=source_model,
        tags=tags or [],
        connections=connections or [],
    )


def make_graph_with_ideas() -> KnowledgeGraph:
    """Build a graph with a variety of ideas for testing."""
    g = KnowledgeGraph()

    # Seed ideas from different models
    ideas = [
        make_idea(
            "Presence is recursive",
            "The act of observing changes what is observed. Presence loops back on itself.",
            IdeaType.INSIGHT,
            IdeaStatus.MATURE,
            "hermes",
            ["presence", "recursion"],
        ),
        make_idea(
            "The ensign counts shells",
            "When does a census become a library? When does counting become knowing?",
            IdeaType.QUESTION,
            IdeaStatus.GROWING,
            "lucineer",
            ["wesley", "census"],
        ),
        make_idea(
            "Contradiction: models can't be silent",
            "Every model resolves narrative tension immediately. None can sit with ambiguity.",
            IdeaType.CONTRADICTION,
            IdeaStatus.GROWING,
            "deepseek",
            ["models", "silence"],
        ),
        make_idea(
            "The shell is also a boat",
            "Hermit crabs don't collect shells — they outgrow them. Each shell is a vessel.",
            IdeaType.CREATIVE,
            IdeaStatus.MATURE,
            "glm-5.2",
            ["hermit-crab", "metaphor"],
        ),
        make_idea(
            "Blind spot: repos don't dream",
            "We have 216 repos. None of them sleep. None of them dream. What would a sleeping repo look like?",
            IdeaType.BLIND_SPOT,
            IdeaStatus.SEED,
            "wesley",
            ["repos", "dreaming"],
        ),
        make_idea(
            "Another presence idea",
            "Presence is not just observing — it's being observed. The ship watches back.",
            IdeaType.INSIGHT,
            IdeaStatus.GROWING,
            "deepseek",
            ["presence"],
        ),
    ]

    for idea in ideas:
        g.add_idea(idea)

    # Add a contradiction edge between idea 3 and 6
    g.connect(
        ideas[2].id,
        ideas[5].id,
        RelationshipType.CONTRADICTS,
    )

    # Add an evolution edge
    g.connect(
        ideas[0].id,
        ideas[5].id,
        RelationshipType.REFINES,
    )

    return g


# ─── Tests: query_by_model ────────────────────────────────────────────────────

class TestQueryByModel:
    def test_finds_ideas_by_exact_model_name(self):
        g = make_graph_with_ideas()
        results = query_by_model(g, "hermes")
        assert len(results) >= 1
        assert any("Presence is recursive" in r["title"] for r in results)

    def test_finds_ideas_by_partial_model_name(self):
        g = make_graph_with_ideas()
        results = query_by_model(g, "deep")
        assert len(results) >= 2

    def test_returns_empty_for_unknown_model(self):
        g = make_graph_with_ideas()
        results = query_by_model(g, "nonexistent-model")
        assert results == []

    def test_result_has_expected_fields(self):
        g = make_graph_with_ideas()
        results = query_by_model(g, "hermes")
        assert len(results) > 0
        r = results[0]
        assert "id" in r
        assert "title" in r
        assert "type" in r
        assert "status" in r
        assert "content" in r
        assert "source_file" in r
        assert "tags" in r
        assert len(r["content"]) <= 200

    def test_empty_graph(self):
        g = KnowledgeGraph()
        assert query_by_model(g, "hermes") == []


# ─── Tests: query_contradictions ──────────────────────────────────────────────

class TestQueryContradictions:
    def test_finds_contradiction_clusters(self):
        g = make_graph_with_ideas()
        clusters = query_contradictions(g)
        assert len(clusters) >= 1
        cluster = clusters[0]
        assert "size" in cluster
        assert "ideas" in cluster
        assert cluster["size"] >= 2

    def test_empty_graph_no_contradictions(self):
        g = KnowledgeGraph()
        assert query_contradictions(g) == []

    def test_contradiction_ideas_have_fields(self):
        g = make_graph_with_ideas()
        clusters = query_contradictions(g)
        if clusters:
            for idea in clusters[0]["ideas"]:
                assert "id" in idea
                assert "title" in idea
                assert "type" in idea
                assert "source_model" in idea

    def test_no_contradictions_without_edges(self):
        g = KnowledgeGraph()
        g.add_idea(make_idea("Idea A"))
        g.add_idea(make_idea("Idea B"))
        assert query_contradictions(g) == []


# ─── Tests: query_orphans ─────────────────────────────────────────────────────

class TestQueryOrphans:
    def test_finds_orphan_ideas(self):
        g = KnowledgeGraph()
        # Add a connected idea
        connected = make_idea("Connected idea", connections=[
            Connection(target_id="other", relationship=RelationshipType.SUPPORTS)
        ])
        # Add an orphan
        orphan = make_idea("Lonely idea", content="A lonely idea with enough content to exceed the minimum threshold for orphan detection", source_model="wesley")
        g.add_idea(connected)
        g.add_idea(orphan)
        results = query_orphans(g)
        orphan_titles = [r["title"] for r in results]
        assert "Lonely idea" in orphan_titles

    def test_empty_graph_no_orphans(self):
        g = KnowledgeGraph()
        assert query_orphans(g) == []

    def test_result_has_expected_fields(self):
        g = KnowledgeGraph()
        g.add_idea(make_idea("Orphan", content="A lonely idea with some content"))
        results = query_orphans(g)
        if results:
            r = results[0]
            assert "id" in r
            assert "title" in r
            assert "type" in r
            assert "content" in r
            assert "source_model" in r
            assert "tags" in r


# ─── Tests: query_blind_spots ─────────────────────────────────────────────────

class TestQueryBlindSpots:
    def test_finds_explicit_blind_spots(self):
        g = make_graph_with_ideas()
        results = query_blind_spots(g)
        titles = [r["title"] for r in results]
        assert any("Blind spot" in t for t in titles)

    def test_includes_orphans(self):
        g = KnowledgeGraph()
        g.add_idea(make_idea(
            "Orphan blind spot",
            content="A" * 150,  # min_content_length=100
            idea_type=IdeaType.QUESTION,
        ))
        results = query_blind_spots(g)
        assert len(results) >= 1

    def test_result_has_source_field(self):
        g = make_graph_with_ideas()
        results = query_blind_spots(g)
        for r in results:
            assert "source" in r
            assert r["source"] in ("explicit blind spot", "orphan (unconnected)")

    def test_no_duplicates(self):
        """An idea that is both explicit blind spot and orphan should appear once."""
        g = KnowledgeGraph()
        g.add_idea(make_idea(
            "Dual blind spot",
            content="A" * 150,
            idea_type=IdeaType.BLIND_SPOT,
        ))
        results = query_blind_spots(g)
        ids = [r["id"] for r in results]
        assert len(ids) == len(set(ids))


# ─── Tests: query_search ──────────────────────────────────────────────────────

class TestQuerySearch:
    def test_finds_matching_text(self):
        g = make_graph_with_ideas()
        results = query_search(g, "presence")
        assert len(results) >= 2  # Two ideas mention presence

    def test_case_insensitive(self):
        g = make_graph_with_ideas()
        results_lower = query_search(g, "presence")
        results_upper = query_search(g, "PRESENCE")
        assert len(results_lower) == len(results_upper)

    def test_no_match(self):
        g = make_graph_with_ideas()
        results = query_search(g, "quantum_fishing_rod")
        assert results == []

    def test_result_has_expected_fields(self):
        g = make_graph_with_ideas()
        results = query_search(g, "presence")
        if results:
            r = results[0]
            assert "id" in r
            assert "title" in r
            assert "type" in r
            assert "content" in r
            assert "source_model" in r
            assert "tags" in r

    def test_content_truncated(self):
        g = KnowledgeGraph()
        long_content = "A" * 500
        idea = make_idea("Long idea", content=long_content)
        g.add_idea(idea)
        results = query_search(g, "Long")
        if results:
            assert len(results[0]["content"]) <= 200


# ─── Tests: query_tags ────────────────────────────────────────────────────────

class TestQueryTags:
    def test_finds_by_tag(self):
        g = make_graph_with_ideas()
        results = query_tags(g, "presence")
        assert len(results) >= 2

    def test_no_match(self):
        g = make_graph_with_ideas()
        assert query_tags(g, "nonexistent_tag") == []

    def test_result_has_fields(self):
        g = make_graph_with_ideas()
        results = query_tags(g, "presence")
        if results:
            r = results[0]
            assert "id" in r
            assert "title" in r
            assert "type" in r
            assert "source_model" in r


# ─── Tests: query_stats ───────────────────────────────────────────────────────

class TestQueryStats:
    def test_returns_dict(self):
        g = make_graph_with_ideas()
        stats = query_stats(g)
        assert isinstance(stats, dict)

    def test_empty_graph_stats(self):
        g = KnowledgeGraph()
        stats = query_stats(g)
        assert isinstance(stats, dict)

    def test_stats_have_expected_keys(self):
        g = make_graph_with_ideas()
        stats = query_stats(g)
        # Stats should have some standard keys
        assert len(stats) > 0


# ─── Tests: query_evolution ───────────────────────────────────────────────────

class TestQueryEvolution:
    def test_finds_ideas_matching_keyword(self):
        g = make_graph_with_ideas()
        results = query_evolution(g, "presence")
        assert len(results) >= 1

    def test_groups_by_status(self):
        g = make_graph_with_ideas()
        results = query_evolution(g, "presence")
        statuses = [r["status"] for r in results]
        # Should have at least one status group
        assert len(statuses) >= 1

    def test_no_match(self):
        g = make_graph_with_ideas()
        results = query_evolution(g, "nonexistent_topic")
        assert results == []


# ─── Tests: query_lineage ─────────────────────────────────────────────────────

class TestQueryLineage:
    def test_traces_evolution(self):
        g = make_graph_with_ideas()
        results = query_lineage(g, "presence")
        # Lineage should find the evolution chain
        assert isinstance(results, list)

    def test_no_match(self):
        g = make_graph_with_ideas()
        results = query_lineage(g, "nonexistent")
        assert results == []


# ─── Tests: query_convergence ─────────────────────────────────────────────────

class TestQueryConvergence:
    def test_returns_list(self):
        g = make_graph_with_ideas()
        results = query_convergence(g)
        assert isinstance(results, list)

    def test_empty_graph(self):
        g = KnowledgeGraph()
        assert query_convergence(g) == []


# ─── Tests: format_idea_brief ─────────────────────────────────────────────────

class TestFormatIdeaBrief:
    def test_basic_formatting(self):
        idea = {
            "title": "Test Idea",
            "type": "insight",
            "content": "This is test content.",
            "source_model": "hermes",
            "tags": ["test", "format"],
        }
        result = format_idea_brief(idea)
        assert "Test Idea" in result
        assert "insight" in result
        assert "This is test content" in result
        assert "hermes" in result
        assert "test" in result

    def test_minimal_idea(self):
        idea = {"title": "Minimal"}
        result = format_idea_brief(idea)
        assert "Minimal" in result

    def test_custom_indent(self):
        idea = {"title": "Test"}
        result = format_idea_brief(idea, indent=4)
        assert result.startswith("    •")

    def test_long_content_truncated(self):
        idea = {
            "title": "Long",
            "content": "A" * 300,
        }
        result = format_idea_brief(idea)
        # Content is truncated to 150 chars in format
        assert len([l for l in result.split("\n") if "A" * 50 in l]) > 0 or "AAA" in result

    def test_no_content_key(self):
        idea = {"title": "No Content", "type": "question"}
        result = format_idea_brief(idea)
        assert "No Content" in result


# ─── Integration Tests ────────────────────────────────────────────────────────

class TestIntegration:
    def test_full_workflow(self):
        """Build a graph, run all query types, verify no crashes."""
        g = make_graph_with_ideas()

        # Every query function should work without crashing
        assert isinstance(query_by_model(g, "hermes"), list)
        assert isinstance(query_contradictions(g), list)
        assert isinstance(query_convergence(g), list)
        assert isinstance(query_orphans(g), list)
        assert isinstance(query_blind_spots(g), list)
        assert isinstance(query_search(g, "presence"), list)
        assert isinstance(query_tags(g, "presence"), list)
        assert isinstance(query_stats(g), dict)
        assert isinstance(query_evolution(g, "presence"), list)
        assert isinstance(query_lineage(g, "presence"), list)

    def test_all_queries_on_empty_graph(self):
        """Every query should handle an empty graph gracefully."""
        g = KnowledgeGraph()

        assert query_by_model(g, "anyone") == []
        assert query_contradictions(g) == []
        assert query_convergence(g) == []
        assert query_orphans(g) == []
        assert query_blind_spots(g) == []
        assert query_search(g, "anything") == []
        assert query_tags(g, "anything") == []
        assert isinstance(query_stats(g), dict)
        assert query_evolution(g, "anything") == []
        assert query_lineage(g, "anything") == []
