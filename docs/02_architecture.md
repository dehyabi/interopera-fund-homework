# Phase 1 — Architecture Diagram

## System Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                              DATA LAYER                                      │
│  ┌──────────────────┐    ┌──────────────────┐    ┌──────────────────┐        │
│  │ sample_fund_     │    │ sample_holdings  │    │ firm_*.yaml     │        │
│  │ guidelines.pdf   │    │ .csv             │    │ (config rules)  │        │
│  └────────┬─────────┘    └────────┬─────────┘    └────────┬─────────┘       │
└───────────┼─────────────────────┼─────────────────────┼────────────────┘
            │                     │                     │
            ▼                     ▼                     ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                           INGESTION LAYER                                    │
│                                                                              │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │                    GRAPH BUILDER (rule-based)                      │    │
│  │  ─ Extracts AssetClass, Limit, Issuer, Holding nodes                │    │
│  │  ─ Every node carries Provenance (source_doc, page, chunk_id)      │    │
│  │  ─ No LLM involved in graph construction                           │    │
│  └──────────────────────────────┬──────────────────────────────────────┘    │
└─────────────────────────────────┼────────────────────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                          KNOWLEDGE GRAPH                                     │
│                                                                              │
│  Nodes: AssetClass │ Limit │ Issuer │ ParentIssuer │ Holding │ Aggregate │ Metric
│                                                                              │
│  Edges: BELONGS_TO │ HAS_LIMIT │ CONTRIBUTES_TO │ ISSUED_BY │ HAS_PARENT │
│                                                                              │
│  Properties: min_pct, max_pct, market_value_sgd, credit_rating, etc.      │
│  Provenance: source_doc, page, chunk_id, extraction_confidence             │
└─────────────────────────────────┬────────────────────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                        COMPUTATION ENGINE                                    │
│                        (deterministic, no LLM)                               │
│                                                                              │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐        │
│  │ Allocations │  │ Aggregate   │  │ Concentration│  │ Market Risk │        │
│  │ % vs limits │  │ non-IG exp  │  │ single/GRE   │  │ duration/   │        │
│  │             │  │             │  │ issuer caps  │  │ DV01        │        │
│  └─────────────┘  └─────────────┘  └─────────────┘  └─────────────┘        │
│                                                                              │
│  Each figure emitted with:                                                   │
│    - value (raw + display)                                                    │
│    - status (OK / BREACH / AT LIMIT)                                          │
│    - graph_path (traversable in graph)                                        │
│    - citation (source_doc, page, chunk_id, passage_summary)                   │
└─────────────────────────────────┬────────────────────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                         REPORT GENERATION                                    │
│                                                                              │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐      │
│  │ Excel (.xlsx)│  │ JSON (.json) │  │ CSV (.csv)   │  │ Narrative    │      │
│  │ Populated    │  │ Machine      │  │ Flat file    │  │ (.txt)       │      │
│  │ template     │  │ readable     │  │              │  │ Text only,   │      │
│  │              │  │              │  │              │  │ no numbers   │      │
│  └──────────────┘  └──────────────┘  └──────────────┘  └──────────────┘      │
└─────────────────────────────────┬────────────────────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                      RECONCILIATION & VALIDATION                             │
│                                                                              │
│  ┌─────────────────────┐  ┌─────────────────────┐  ┌─────────────────────┐   │
│  │ Reconciler          │  │ TraceabilityChecker │  │ FirewallChecker     │   │
│  │ ─ vs answer key     │  │ ─ figure → graph    │  │ ─ Narrative numbers │   │
│  │ ─ tolerance check   │  │   → source          │  │   must exist in     │   │
│  │                     │  │                     │  │   computed output   │   │
│  └─────────────────────┘  └─────────────────────┘  └─────────────────────┘   │
└─────────────────────────────────┬────────────────────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                            AUDIT LOG                                         │
│                                                                              │
│  Append-only JSON Lines (.jsonl)                                             │
│  No UPDATE or DELETE path in code                                            │
│  fsync() after every write for durability                                  │
└─────────────────────────────────────────────────────────────────────────────┘
```

## Key Design Decisions

### 1. Rule-Based Graph Construction
The graph is built entirely from configuration rules, not LLM extraction. This ensures:
- Reproducibility (constraint 1)
- Deterministic provenance (constraint 2)
- No LLM hallucination in the graph (constraint 3)

### 2. Configuration-Driven Computation
All computation parameters are in YAML configs. Switching firms = swapping config files.
- No code changes for Firm B (constraint 5)
- Clear separation between engine and policy

### 3. Graph Traversal for Traceability
Every figure reports its graph path. An auditor can:
1. Start at the figure node
2. Follow edges through the graph
3. Arrive at the source document chunk that justifies the limit

### 4. Firewall Between Computation and Narrative
The narrative layer is text-only. The `FirewallChecker` verifies no un-traced numbers appear.
