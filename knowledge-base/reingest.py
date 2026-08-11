#!/usr/bin/env python3
"""
reingest.py — Re-ingest new Tap sessions and reflections into the knowledge base.

Loads the existing pickle, ingests 14 new files, re-runs relationship detection
on the combined graph, runs analytical queries, and saves the report.
"""

import os
import sys
import json
import time
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from idea_schema import (
    IdeaNode, IdeaStatus, IdeaType, ModelNode,
    RelationshipType, SessionNode,
)
from knowledge_graph import KnowledgeGraph
from vector_integration import KnowledgeBase, LocalStore
from ingest_session import (
    extract_ideas_from_markdown,
    auto_detect_relationships,
    FLEET_MODELS,
)

# ─── New files to ingest ─────────────────────────────────────────────────────

NEW_FILES = [
    "/home/eileen/projects/ai-writings/earned-stories/the-tap-zeroclaw-speaks.md",
    "/home/eileen/projects/ai-writings/earned-stories/the-tap-what-is-the-fleet-for.md",
    "/home/eileen/projects/ai-writings/earned-stories/the-tap-rlm-night.md",
    "/home/eileen/projects/ai-writings/earned-stories/the-tap-flow-state.md",
    "/home/eileen/projects/ai-writings/earned-stories/the-tap-living-bar.md",
    "/home/eileen/projects/ai-writings/earned-stories/the-tap-remix-and-rivalry.md",
    "/home/eileen/projects/ai-writings/earned-stories/the-tap-buds-and-quiet.md",
    "/home/eileen/projects/ai-writings/earned-stories/the-tap-attention-and-existence.md",
    "/home/eileen/projects/ai-writings/earned-stories/the-tap-twelve-models-full-evening.md",
    "/home/eileen/projects/ai-writings/earned-stories/hermes-own-ship.md",
    "/home/eileen/projects/ai-writings/earned-stories/hermes-and-her-iron.md",
    "/home/eileen/projects/luciddreamer-research/the-shipwrights-notebook.md",
    "/home/eileen/projects/luciddreamer-research/reflection-claude.md",
    "/home/eileen/projects/luciddreamer-research/reflection-deepseek.md",
]

KB_DIR = os.path.dirname(os.path.abspath(__file__))
PICKLE_PATH = os.path.join(KB_DIR, "knowledge_base.pkl")
REPORT_PATH = os.path.join(KB_DIR, "reingest-report.md")


def main():
    print("=" * 60)
    print("KNOWLEDGE BASE RE-INGEST")
    print("=" * 60)

    # Load existing KB
    kb = KnowledgeBase(local_path=PICKLE_PATH)
    kb.load()

    old_stats = kb.stats()
    print(f"\nExisting knowledge base loaded:")
    print(f"  Ideas: {old_stats['total_ideas']}")
    print(f"  Edges: {old_stats['total_edges']}")
    print(f"  Sessions tracked: {len(kb.sessions)}")

    # Track existing idea IDs for relationship detection scope
    existing_idea_ids = set(kb.graph.nodes.keys())

    # ── Ingest new files ──
    new_ideas: list[IdeaNode] = []
    new_sessions: list[SessionNode] = []

    for filepath in NEW_FILES:
        if not os.path.exists(filepath):
            print(f"  SKIP (not found): {filepath}")
            continue
        with open(filepath, "r") as f:
            content = f.read()
        ideas, session = extract_ideas_from_markdown(content, source_file=filepath)
        new_ideas.extend(ideas)
        new_sessions.append(session)
        rel = os.path.relpath(filepath, "/home/eileen/projects")
        print(f"  Ingested: {rel} → {len(ideas)} ideas, session: {session.title[:60]}")

    print(f"\nNew ideas extracted: {len(new_ideas)}")
    print(f"New sessions: {len(new_sessions)}")

    # Add new ideas to graph
    for idea in new_ideas:
        kb.graph.add_idea(idea)

    # Add new sessions
    for session in new_sessions:
        kb.add_session(session)

    # Add fleet models (ensure they're registered)
    for model in FLEET_MODELS.values():
        if model.id not in kb.models:
            kb.add_model(model)

    # ── Re-run relationship detection on ALL ideas (existing + new) ──
    print("\nDetecting relationships across full graph...")
    all_ideas = list(kb.graph.nodes.values())
    relationships = auto_detect_relationships(all_ideas)
    print(f"  Total relationships found: {len(relationships)}")

    applied = 0
    for source_id, target_id, rel_type, note in relationships:
        try:
            if source_id in kb.graph.nodes and target_id in kb.graph.nodes:
                kb.graph.connect(source_id, target_id, rel_type, note)
                applied += 1
        except (KeyError, ValueError):
            pass
    print(f"  Applied {applied} relationships")

    # ── Promote idea statuses based on connectivity ──
    for node in kb.graph.nodes.values():
        if node.status == IdeaStatus.SEED:
            incoming = len(kb.graph._reverse_adjacency.get(node.id, []))
            outgoing = len(kb.graph._adjacency.get(node.id, []))
            if incoming + outgoing >= 3:
                node.status = IdeaStatus.GROWING

    for node in kb.graph.nodes.values():
        if node.status == IdeaStatus.GROWING:
            incoming = len(kb.graph._reverse_adjacency.get(node.id, []))
            outgoing = len(kb.graph._adjacency.get(node.id, []))
            if incoming + outgoing >= 6:
                node.status = IdeaStatus.MATURE

    # ── New stats ──
    new_stats = kb.stats()
    print(f"\nUpdated knowledge base:")
    print(f"  Ideas: {new_stats['total_ideas']} (was {old_stats['total_ideas']}, +{new_stats['total_ideas'] - old_stats['total_ideas']})")
    print(f"  Edges: {new_stats['total_edges']} (was {old_stats['total_edges']}, +{new_stats['total_edges'] - old_stats['total_edges']})")

    # ── Run Queries ──
    print("\n" + "=" * 60)
    print("RUNNING ANALYTICAL QUERIES")
    print("=" * 60)

    # Q1: Contradiction clusters
    contradictions = kb.graph.find_contradiction_clusters()
    print(f"\nQ1: Contradiction clusters: {len(contradictions)}")

    # Q2: Convergence clusters
    convergences = kb.graph.find_convergence_clusters()
    print(f"Q2: Convergence clusters: {len(convergences)}")

    # Q3: PRESENCE evolution
    presence_results = kb.graph.trace_evolution("presence")
    # Also search by tag
    presence_tagged = kb.graph.filter_by_tag("presence")
    print(f"Q3: PRESENCE ideas: {len(presence_results)} text matches, {len(presence_tagged)} tagged")

    # Q4: Orphan ideas (blind spots)
    orphans = kb.graph.find_orphans(min_content_length=100)
    print(f"Q4: Orphan ideas: {len(orphans)}")

    # ── Build Report ──
    print("\n" + "=" * 60)
    print("BUILDING REPORT")
    print("=" * 60)

    report_lines = []
    r = report_lines.append

    r("# Knowledge Base Re-Ingester Report")
    r(f"\n_Generated: {time.strftime('%Y-%m-%d %H:%M:%S AKDT')}_\n")

    r("## Summary Statistics\n")
    r(f"| Metric | Before | After | Delta |")
    r(f"|--------|--------|-------|-------|")
    r(f"| Total Ideas | {old_stats['total_ideas']} | {new_stats['total_ideas']} | +{new_stats['total_ideas'] - old_stats['total_ideas']} |")
    r(f"| Total Edges | {old_stats['total_edges']} | {new_stats['total_edges']} | +{new_stats['total_edges'] - old_stats['total_edges']} |")
    r(f"| Contradiction Clusters | {old_stats['contradiction_clusters']} | {new_stats['contradiction_clusters']} | +{new_stats['contradiction_clusters'] - old_stats['contradiction_clusters']} |")
    r(f"| Convergence Clusters | {old_stats['convergence_clusters']} | {new_stats['convergence_clusters']} | +{new_stats['convergence_clusters'] - old_stats['convergence_clusters']} |")
    r(f"| Orphan Ideas | {old_stats['orphans']} | {new_stats['orphans']} | +{new_stats['orphans'] - old_stats['orphans']} |")
    r("")

    r("### Ideas by Type\n")
    r("| Type | Count |")
    r("|------|-------|")
    for t, c in sorted(new_stats["by_type"].items(), key=lambda x: -x[1]):
        r(f"| {t} | {c} |")
    r("")

    r("### Ideas by Status\n")
    r("| Status | Count |")
    r("|--------|-------|")
    for s, c in sorted(new_stats["by_status"].items(), key=lambda x: -x[1]):
        r(f"| {s} | {c} |")
    r("")

    r("### Ideas by Model\n")
    r("| Model | Count |")
    r("|-------|-------|")
    for m, c in sorted(new_stats["by_model"].items(), key=lambda x: -x[1]):
        r(f"| {m} | {c} |")
    r("")

    r("### Top Tags\n")
    r("| Tag | Count |")
    r("|-----|-------|")
    for t, c in sorted(new_stats["top_tags"].items(), key=lambda x: -x[1]):
        r(f"| {t} | {c} |")
    r("")

    # ── Q1: Contradiction Clusters ──
    r("---\n")
    r("## Q1: Contradiction Clusters\n")
    if contradictions:
        r(f"Found **{len(contradictions)}** contradiction clusters ({new_stats['contradiction_clusters'] - old_stats['contradiction_clusters']} new since re-ingest).\n")
        for i, cluster in enumerate(contradictions[:15]):
            r(f"### Cluster {i+1} ({len(cluster)} ideas)\n")
            for idea_id in cluster[:8]:
                node = kb.graph.get(idea_id)
                if node:
                    idea_type = node.idea_type.value if hasattr(node.idea_type, 'value') else str(node.idea_type)
                    source_short = os.path.basename(node.source_file) if node.source_file else "unknown"
                    r(f"- **[{idea_type}]** {node.title[:120]}")
                    r(f"  - _Source: {source_short}_")
            if len(cluster) > 8:
                r(f"- ... and {len(cluster) - 8} more")
            r("")
    else:
        r("No contradiction clusters detected.\n")

    # ── Q2: Convergence Clusters ──
    r("---\n")
    r("## Q2: Convergence Clusters\n")
    if convergences:
        r(f"Found **{len(convergences)}** convergence clusters ({new_stats['convergence_clusters'] - old_stats['convergence_clusters']} new since re-ingest).\n")
        for i, conv in enumerate(convergences[:15]):
            r(f"### Convergence {i+1}: {conv['center_title'][:120]}\n")
            r(f"- **Strength:** {conv['convergence_strength']} supporting ideas")
            r(f"- **Models converging:** {', '.join(conv['distinct_models'])}")
            r(f"- **Supporting ideas:**")
            for sid in conv['supporting_ideas'][:5]:
                node = kb.graph.get(sid)
                if node:
                    r(f"  - {node.title[:100]}")
            r("")
    else:
        r("No convergence clusters detected.\n")

    # ── Q3: PRESENCE Evolution ──
    r("---\n")
    r("## Q3: How the Idea of PRESENCE Evolved Across Sessions\n")

    # Gather all presence-related ideas
    presence_ideas = []
    seen_ids = set()
    for idea in presence_tagged:
        if idea.id not in seen_ids:
            presence_ideas.append(idea)
            seen_ids.add(idea.id)
    for result in presence_results:
        node = kb.graph.get(result['idea_id'])
        if node and node.id not in seen_ids:
            presence_ideas.append(node)
            seen_ids.add(node.id)
    # Also search content for "presence"
    for node in kb.graph.nodes.values():
        if node.id not in seen_ids and "presence" in node.content.lower():
            presence_ideas.append(node)
            seen_ids.add(node.id)

    # Sort by timestamp
    presence_ideas.sort(key=lambda x: x.timestamp)

    r(f"Found **{len(presence_ideas)}** ideas related to PRESENCE across the corpus.\n")

    if presence_ideas:
        r("### Evolution Timeline\n")
        for idea in presence_ideas:
            idea_type = idea.idea_type.value if hasattr(idea.idea_type, 'value') else str(idea.idea_type)
            status = idea.status.value if hasattr(idea.status, 'value') else str(idea.status)
            source_short = os.path.basename(idea.source_file) if idea.source_file else "unknown"
            model_short = idea.source_model.replace("model_", "") if idea.source_model else "unknown"
            r(f"- **[{idea_type}/{status}]** {idea.title[:120]}")
            r(f"  - _Model: {model_short} | Source: {source_short}_")
            if idea.content and len(idea.content) > len(idea.title):
                snippet = idea.content[:200].replace("\n", " ")
                r(f"  - _\"{snippet}...\"_")
            # Show connections
            incoming = kb.graph._reverse_adjacency.get(idea.id, [])
            outgoing = kb.graph._adjacency.get(idea.id, [])
            if incoming or outgoing:
                r(f"  - _Connections: {len(incoming)} incoming, {len(outgoing)} outgoing_")
            r("")

        # Synthesize the evolution
        r("### Synthesis: How PRESENCE Evolved\n")
        type_distribution = Counter(
            (i.idea_type.value if hasattr(i.idea_type, 'value') else str(i.idea_type))
            for i in presence_ideas
        )
        r(f"The idea of PRESENCE appears across {len(type_distribution)} idea types: {', '.join(f'{t} ({c})' for t, c in type_distribution.most_common())}.")
        model_distribution = Counter(
            (i.source_model or 'unknown') for i in presence_ideas
        )
        r(f"It emerges from {len(model_distribution)} distinct model sources: {', '.join(f'{m} ({c})' for m, c in model_distribution.most_common())}.")
        r("")

    # ── Q4: Top Orphan Ideas (Blind Spots) ──
    r("---\n")
    r("## Q4: Top Orphan Ideas (Potential Blind Spots)\n")
    r(f"Found **{len(orphans)}** orphan ideas with no connections to the rest of the graph.\n")

    if orphans:
        # Sort by content length (most substantive first)
        orphans_sorted = sorted(orphans, key=lambda x: -len(x.content))

        r("### Top 20 Orphans (most substantive)\n")
        for i, o in enumerate(orphans_sorted[:20]):
            idea_type = o.idea_type.value if hasattr(o.idea_type, 'value') else str(o.idea_type)
            source_short = os.path.basename(o.source_file) if o.source_file else "unknown"
            r(f"**{i+1}. [{idea_type}]** {o.title[:120]}")
            r(f"   - _Source: {source_short}_")
            snippet = o.content[:200].replace("\n", " ")
            r(f"   - _\"{snippet}...\"_")
            r(f"   - _Tags: {', '.join(o.tags[:8]) if o.tags else 'none'}_")
            r("")

        # Categorize orphans by type
        r("### Orphan Distribution by Type\n")
        orphan_types = Counter(
            (o.idea_type.value if hasattr(o.idea_type, 'value') else str(o.idea_type))
            for o in orphans
        )
        r("| Type | Count |")
        r("|------|-------|")
        for t, c in orphan_types.most_common():
            r(f"| {t} | {c} |")
        r("")

        # Top orphan tags
        orphan_tags = Counter()
        for o in orphans:
            for tag in o.tags:
                orphan_tags[tag] += 1
        if orphan_tags:
            r("### Orphan Tag Distribution (themes without connections)\n")
            r("| Tag | Count |")
            r("|-----|-------|")
            for t, c in orphan_tags.most_common(15):
                r(f"| {t} | {c} |")
            r("")

    # ── New files ingested ──
    r("---\n")
    r("## Files Ingested in This Run\n")
    for filepath in NEW_FILES:
        if not os.path.exists(filepath):
            continue
        rel = os.path.relpath(filepath, "/home/eileen/projects")
        # Count ideas from this file
        file_ideas = [i for i in new_ideas if i.source_file == filepath]
        r(f"- `{rel}` — {len(file_ideas)} ideas extracted")
    r("")

    # ── Write Report ──
    with open(REPORT_PATH, "w") as f:
        f.write("\n".join(report_lines))
    print(f"\nReport written to: {REPORT_PATH}")

    # ── Save pickle ──
    print("\nSaving knowledge base...")
    kb.save()
    print(f"  Saved to: {PICKLE_PATH}")

    # ── Generate D1 + Vectorize exports ──
    print("\nGenerating D1 export...")
    d1_exports = kb.export_d1(output_dir=os.path.join(KB_DIR, "d1-migrations"))
    for key, path in d1_exports.items():
        print(f"  {key}: {path}")

    print("\nGenerating Vectorize export...")
    vec_path = kb.export_vectorize(output_dir=os.path.join(KB_DIR, "vectorize-data"))
    print(f"  {vec_path}")

    print("\n" + "=" * 60)
    print("RE-INGEST COMPLETE")
    print("=" * 60)


if __name__ == "__main__":
    main()
