# LucidDreamer Research — Recursive Knowledge Base

> *A structured knowledge base that holds ideas, relationships, evolutions, and contradictions — and grows smarter as we feed it.*

[![Tests](https://img.shields.io/badge/tests-71%20passing-brightgreen)]()

---

## What This Is

A knowledge graph built from LucidDreamer research sessions, Tap conversations, and cross-model reflections. It tracks how ideas evolve across sessions, where models agree and contradict, and what the fleet's blind spots are.

This is not a vector store. It's a **structured graph** of `IdeaNode`s connected by typed `RelationshipEdge`s, queryable through structural operations that semantic search can't do:

- **Contradiction clusters** — ideas that disagree with each other
- **Convergence clusters** — ideas from independent sources pointing the same direction
- **Orphan ideas** — high-quality but unconnected (potential blind spots)
- **Idea evolution** — seed → growing → mature status tracking
- **Idea lineage** — how concepts compound across sessions

## Architecture

```
Sessions (Markdown)
       │
       ▼
┌──────────────────┐
│  ingest_session   │  Parses markdown → IdeaNode list
└──────┬───────────┘
       │
       ▼
┌──────────────────┐
│  knowledge_graph  │  Graph layer (contradictions, convergence, orphans)
└──────┬───────────┘
       │
       ▼
┌──────────────────┐
│ vector_integration│  Dual storage: local pickle + D1 + Vectorize
└──────┬───────────┘
       │
       ▼
┌──────────────────┐
│     query.py      │  CLI + programmatic query interface
└──────────────────┘
```

## Modules

| Module | Purpose |
|--------|---------|
| `idea_schema` | Data structures: `IdeaNode`, `IdeaType`, `IdeaStatus`, `RelationshipType`, `Connection` |
| `knowledge_graph` | Graph layer: add/remove ideas, find clusters, trace lineage |
| `vector_integration` | Storage layer: `LocalStore` (pickle), `KnowledgeBase` (D1 + Vectorize compatible) |
| `ingest_session` | Markdown extractor: parses Tap sessions and research docs into ideas |
| `build_knowledge_base` | One-shot builder that ingests all sources |
| `query` | Query CLI: contradictions, convergence, lineage, orphans, stats, search |

## Usage

```python
from knowledge_base import KnowledgeGraph, KnowledgeBase
from knowledge_base.query import load_graph, query_contradictions

# Load the knowledge graph
graph = load_graph()

# Find contradictions
contradictions = graph.find_contradiction_clusters()

# Find convergence (ideas that independently arrived at the same place)
convergence = graph.find_convergence_clusters()

# Find orphan ideas (blind spots)
orphans = graph.find_orphans()

# Get stats
stats = graph.stats()
print(f"{stats['total_ideas']} ideas, {stats['total_connections']} connections")
```

### CLI

```bash
python query.py contradictions    # What ideas disagree?
python query.py convergence       # What independently converged?
python query.py orphans           # What are our blind spots?
python query.py lineage <keyword> # How has X evolved?
python query.py model <name>      # What has model X contributed?
python query.py evolution <kw>    # Track idea maturity
python query.py stats             # Graph statistics
python query.py search <text>     # Full-text search
python query.py summary           # Human-readable summary
```

## Tests

71 tests across `knowledge-base/tests/`:

```
test_knowledge_base.py  — Graph construction, idea management, connection logic
test_query.py           — All query functions, CLI, formatting, integration
```

All passing. Run with:

```bash
python3 -m pytest knowledge-base/tests/ -v
```

## Cross-Model Research Rounds

The `iteration-rounds/` directory contains multi-model research sessions:

- **Round 1**: DeepSeek critiques all three reflections + Lucineer meta-observation
- **Round 2**: Claude responds to DeepSeek critique, Kimi reflection retry, The Convergence
- **Round 3+**: Continued recursive improvement

Each round feeds back into the knowledge base via `reingest.py`.

## Fleet Integration

This repo is part of the SuperInstance fleet. It connects to:

- **[the-tap](https://github.com/SuperInstance/the-tap)** — source of session data
- **[collective-unconscious](https://github.com/SuperInstance/collective-unconscious)** — embedding storage
- **[hermes-cloudflare](https://github.com/SuperInstance/hermes-cloudflare)** — D1 + Vectorize backend
- **[ai-writings](https://github.com/SuperInstance/AI-Writings)** — creative corpus for cross-reference

## License

MIT
